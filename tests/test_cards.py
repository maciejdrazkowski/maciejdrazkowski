import datetime
import json
import os
import re
import sys
import unittest
import xml.dom.minidom

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import profile_header as header  # noqa: E402

DAY = datetime.date(2026, 12, 23)
TOKENS, RANK, USERS = 419452785543, 100, 2732
LAYOUTS = (header.wide, header.phone)


def read(*path):
    with open(os.path.join(ROOT, "tests", *path), encoding="utf-8") as f:
        return f.read()


def history():
    return json.loads(read("fixtures", "contributions-2026-12-23.json"))


def facts(contributions=None, tokens=TOKENS, day=DAY):
    return header.facts(history() if contributions is None else contributions, tokens, RANK, USERS, day)


def tower_top(svg):
    """The height the crane stands at follows the top of the tower."""
    return int(re.search(r'M168 (-?\d+)h34v32', svg).group(1))


ROUNDS = (("", header.BEATS), ("-last", header.LAST_BEATS))  # the rounds after which the signs fall again, and the last one


def easing(timing):
    """The share of a move that is done after a share of its time."""
    if timing == "linear":
        return lambda share: share
    x1, y1, x2, y2 = map(float, re.fullmatch(r"cubic-bezier\((.*)\)", timing).group(1).split(","))

    def at(share):
        if share in (0, 1):
            return share
        low, high = 0, 1
        for _ in range(30):
            middle = (low + high) / 2
            if 3 * (1 - middle) ** 2 * middle * x1 + 3 * (1 - middle) * middle ** 2 * x2 + middle ** 3 < share:
                low = middle
            else:
                high = middle
        return 3 * (1 - low) ** 2 * low * y1 + 3 * (1 - low) * low ** 2 * y2 + low ** 3
    return at


def way(svg, name, beats):
    """Where an element of the scene with the road signs is at a given beat."""
    frames = re.search(r"@keyframes %s\{((?:[\d.]+%%\{[^}]*\})+)\}" % name, svg).group(1)
    usual = re.search(r"[:,]%s \d+s (\S+) " % name, svg).group(1)
    keys = [(float(share), float(x), float(y), easing(timing or usual)) for share, x, y, timing in re.findall(
        r"([\d.]+)%\{transform:translate\(([-\d.]+)px,([-\d.]+)px\)(?:;animation-timing-function:([^}]+))?\}", frames)]

    def at(beat):
        share = 100 * beat / beats
        for (start, x0, y0, done), (stop, x1, y1, _) in zip(keys, keys[1:]):
            if share <= stop:
                part = done((share - start) / (stop - start))
                return x0 + (x1 - x0) * part, y0 + (y1 - y0) * part
    return at


def door(svg, name, beats):
    """How far a door is closed at a given beat: 0 is open, 1 is closed."""
    keys = re.findall(r"([\d.]+)%\{transform:translate\(-[\d.]+px,0\) scaleX\((\d)\)", re.search(r"@keyframes %s\{((?:[\d.]+%%\{[^}]*\})+)\}" % name, svg).group(1))
    keys = [(float(share) * beats / 100, int(closed)) for share, closed in keys]

    def at(beat):
        for (start, before), (stop, after) in zip(keys, keys[1:]):
            if beat <= stop:
                return before + (after - before) * (beat - start) / (stop - start)
    return at


def switches(svg, name, beats):
    """The beats at which something that is only seen or unseen changes."""
    keys = re.findall(r"([\d.]+)%\{opacity:(\d)\}", re.search(r"@keyframes %s\{(.*?\})\}" % name, svg).group(1))
    return [float(share) * beats / 100 for (_, before), (share, after) in zip(keys, keys[1:]) if before != after]


def quiet(week, total=18800):
    """A last week of `week` contributions, after four busy ones."""
    return facts({(DAY - datetime.timedelta(days=34)).isoformat(): total - week, DAY.isoformat(): week})


def cabs(svg):
    """The number of trucks."""
    return len(re.findall(r"M\d+ -12v-31", svg))


def weekly(counts):
    """What came week by week, the newest first."""
    return facts({(DAY - datetime.timedelta(days=7 * i)).isoformat(): count for i, count in enumerate(counts)})


def outside(svg, last, beat, beats):
    """Whether the robot is seen, or inside the tower."""
    keys = re.findall(r"([\d.]+)%\{opacity:(\d)\}", re.search(r"@keyframes outside%s\{(.*?\})\}" % last, svg).group(1))
    return [seen for share, seen in keys if float(share) <= 100 * beat / beats][-1] == "1"


class NumberTest(unittest.TestCase):
    def test_floor_size(self):
        self.assertEqual([header.floor_size(n) for n in (0, 40, 41, 6738, 13897, 16000, 16001, 40001)], [1, 1, 2, 170, 350, 400, 410, 1100])
        for n in range(1, 60000, 97):
            self.assertLessEqual(n // header.floor_size(n), header.MAX_FLOORS)

    def test_a_change_of_scale_costs_a_tenth_of_the_height_at_most(self):
        for n in range(4000, 60000, 50):
            before, after = n // header.floor_size(n), (n + 50) // header.floor_size(n + 50)
            self.assertGreaterEqual(after, before * 0.9 - 1, n)

    def test_the_convoy_stays_long_when_the_load_changes(self):
        billion = 10 ** 9
        for tokens, legend in ((600, "6 trucks × 100B tokens"), (601, "5 trucks × 120B tokens"), (1000, "5 trucks × 200B tokens"),
                               (1201, "4.8 trucks × 250B tokens")):
            self.assertEqual(header.truck_legend(facts(tokens=tokens * billion)), legend)
        for tokens in range(400 * billion, 3600 * billion, 7 * billion):
            trucks = tokens / header.truck_load(tokens)
            self.assertTrue(4 <= trucks <= header.MAX_TRUCKS, tokens)

    def test_big_numbers(self):
        numbers = (0, 950, 1000, 6740, 13879, 999949, 999950, 100 * 10 ** 9, TOKENS, 1.25 * 10 ** 12)
        self.assertEqual([header.big(n) for n in numbers], ["0", "950", "1K", "6.7K", "13.9K", "999.9K", "1M", "100B", "419.5B", "1.2T"])

    def test_legends_multiply_to_the_totals(self):
        f = facts()
        self.assertEqual(header.tower_legend(f), "%d floors × 170 contributions" % (sum(history().values()) // 170))
        self.assertEqual(header.truck_legend(f), "4.2 trucks × 100B tokens")
        self.assertEqual(header.tower_legend(facts({"2026-12-23": 1})), "1 floor × 1 contribution")


class CalendarTest(unittest.TestCase):
    PAGE = read("fixtures", "calendar-2024.html")

    def test_days(self):
        days = {"2024-11-%d" % day: 0 for day in range(16, 21)}
        self.assertEqual(header.parse_calendar(self.PAGE), {**days, "2024-11-18": 1})

    def test_a_changed_page_is_an_error_and_not_an_empty_tower(self):
        for page in ("", self.PAGE.replace("1 contribution on", "one contribution on"), re.sub("<h2.*?</h2>", "", self.PAGE, flags=re.S)):
            with self.assertRaises(ValueError):
                header.parse_calendar(page)


class BannerTest(unittest.TestCase):
    def test_golden(self):
        for draw in LAYOUTS:
            self.assertEqual(draw(facts()), read("golden", "profile-header-%s.svg" % draw.__name__))

    def test_description(self):
        total, week = sum(history().values()), sum(count for day, count in history().items() if day > "2026-12-16")
        for draw in LAYOUTS:
            svg = draw(facts())
            self.assertIn("%s GitHub contributions in total, %s in the last 7 days, best day Dec 22 with 1,334." % (format(total, ","), format(week, ",")), svg)
            self.assertIn("rank 100 of 2,732 on Tokscale, updated Dec 23.", svg)

    def test_the_caption_changes_from_left_to_right_within_one_cycle(self):
        for draw in LAYOUTS:
            svg = draw(facts())
            for name, letters in (("job", 12), ("work", 13)):
                late = [float(s) for s in re.findall(r"animation-delay:([\d.]+)s", re.search(r'<g class="%s".*?</g></g>' % name, svg).group())]
                self.assertEqual(len(late), letters)
                self.assertEqual(late, sorted(late))
                self.assertLess(late[-1], header.CYCLE * 0.125)  # the last change ends at 87.5% of the cycle

    def test_the_tower_has_as_many_floors_as_the_legend_says(self):
        for counts in (history(), {"2026-12-23": 1}, {"2026-12-01": 4000, "2026-12-22": 3999}):
            f = facts(counts)
            windows = set(re.findall(r"M[\d.]+ (-[\d.]+)h6\.5v4\.4", header.wide(f)))
            self.assertEqual(len(windows), f.total // f.size)

    def test_quiet_days_leave_the_tower_as_high_as_it_was(self):
        for draw in LAYOUTS:
            busy = draw(facts())
            for pause in (1, 7, 60):
                quiet = {**history(), **{(DAY + datetime.timedelta(days=i + 1)).isoformat(): 0 for i in range(pause)}}
                svg = draw(facts(quiet, day=DAY + datetime.timedelta(days=pause)))
                self.assertEqual(tower_top(svg), tower_top(busy))
                self.assertIn("updated " + header.short(DAY + datetime.timedelta(days=pause)), svg)
                self.assertEqual('fill="url(#new)"' in svg, pause < 7)  # orange floors: built in the last 7 days
                self.assertEqual('class="load"' in svg, pause < 3)      # the crane works after a contribution in the last 3 days

    def test_nobody_is_under_the_platform_or_under_a_falling_sign(self):
        for draw in LAYOUTS:
            svg = draw(facts())
            for last, beats in ROUNDS:
                load, robot, falling = (way(svg, "load" + last, beats), way(svg, "robot" + last, beats),
                                        [way(svg, sign + last, beats) for sign in ("sign1", "sign2")])
                roof, under, fell = max(load(0)[1], load(26)[1]), 0, 0  # the platform lies on the roof while the signs are taken off
                for tenth in range(beats * 10):
                    beat = tenth / 10
                    (hook, platform), (x, feet) = load(beat), robot(beat)
                    if platform not in (-5, roof) and platform < feet and outside(svg, last, beat, beats):
                        under += 1
                        self.assertGreater(abs(x - hook), 38 + 4, beat)  # half of the platform and half of the robot
                    for sign in falling:
                        if beat < 6 and sign(beat + .1)[1] > sign(beat)[1]:
                            fell += 1
                            self.assertFalse(outside(svg, last, beat, beats), beat)
                self.assertGreater(under, 10)
                self.assertGreater(fell, 20)

    def test_the_signs_fall_five_times_and_then_stay(self):
        for draw in LAYOUTS:
            svg = draw(facts())
            rounds = [(int(length), float(start)) for length, start in re.findall(r"sign1(?:-last)? (\d+)s \S+ ([\d.]+)s", svg)]
            self.assertEqual(len(rounds), 5)
            for (length, start), (_, following) in zip(rounds, rounds[1:]):
                self.assertAlmostEqual(start + length, following)
            *pace, last = [length / beats for (length, _), beats in zip(rounds, [header.BEATS] * 4 + [header.LAST_BEATS])]  # seconds of a beat
            self.assertEqual(pace, sorted(set(pace), reverse=True))  # he is faster every time, in the fourth round twice as fast as in the first
            self.assertLessEqual(pace[3], pace[0] / 2)
            self.assertTrue(1.5 * pace[3] < last < pace[0])  # with the sandbags he takes his time again
            for last, beats in ROUNDS:
                for name in ("load", "sign1", "sign2", "robot"):  # a round ends with everything where it is drawn, so nothing jumps after it
                    drawn = tuple(map(float, re.search(r'<g class="%s" transform="translate\((\S+) (\S+)\)' % name, svg).groups()))
                    at = way(svg, name + last, beats)
                    self.assertEqual((at(0), at(beats)), (drawn, drawn), name)

    def test_the_robot_comes_and_goes_only_behind_a_closed_door(self):
        for draw in LAYOUTS:
            for f in (facts(), quiet(560)):
                svg = draw(f)
                for last, beats in ROUNDS:
                    roof, below = door(svg, "shut" + last, beats), door(svg, "glass" + last, beats)
                    robot, changes = way(svg, "robot" + last, beats), switches(svg, "outside" + last, beats)
                    self.assertEqual(len(changes), 6 if last else 4)
                    for beat in changes:
                        self.assertAlmostEqual((roof if robot(beat)[1] < 0 else below)(beat), 1, places=1, msg=beat)
                    self.assertEqual((roof(0), roof(beats)), (0, 0))  # the lift is drawn open

    def test_the_dates_stand_at_the_height_of_that_day_with_the_sums_in_between(self):
        brought = (1128, 5477, 4100, 2688, 673, 1174, 1691, 1458)
        svg = header.wide(weekly(brought))  # a floor is 460 contributions
        for date, height, y in (("Dec 23", -312, -314), ("Dec 16", -296, -294), ("Dec  9", -200, -200), ("Dec  2", -128, -128), ("Nov 25", -80, -80), ("Nov  4", -24, -24)):
            self.assertIn('d="M-7 %dh-9"' % height, svg)
            self.assertIn(header.text("mono", date, -21, y + 6.5, 19, header.CREAM, -.4, "end"), svg)
        for amount, y in (("+5.5K", -247), ("+4.1K", -164), ("+2.7K", -104), ("+3.5K", -52)):  # the last one is three short weeks together
            self.assertIn(header.text("bold", amount, -21, y + 6.5, 18, header.SAGE, -.2, "end"), svg)
        self.assertEqual((svg.count("scale(0.0190)"), svg.count("scale(0.0180)")), (6, 4))

        for counts in (brought, (420, 420, 420, *brought), (6300, *brought), (420,) * 14 + brought, (0, *brought), (12000, 30, 30, 30), (0, 0, 9000), (5,)):
            f = weekly(counts)
            column = sorted(float(y) for y in re.findall(r"translate\(-[\d.]+ (-[\d.]+)\) scale\(0\.01[89]0\)", header.wide(f)))
            for above, below in zip(column, column[1:]):
                self.assertGreaterEqual(below - above, 20, counts)  # no text touches another
            self.assertLess(column[-1], -2)  # nor the ground
            week_ago = DAY - datetime.timedelta(days=7)
            if f.floors(DAY) > f.floors(week_ago) > 1:  # the bracket of the last seven days has a date at both ends
                self.assertEqual([day for day, _, _ in header.weeks(f)[:2]], [DAY, week_ago])

    def test_the_rope_has_a_gap_at_every_text_in_its_way(self):
        for draw, sizes in ((header.wide, ("18",)), (header.phone, ("40", "22"))):
            svg = draw(facts())
            gaps = [tuple(map(float, gap)) for gap in re.findall(r"M(-[\d.]+) (-[\d.]+)h([\d.]+)v([\d.]+)h", re.search(r'<clipPath id="behind">.*?</clipPath>', svg).group())]
            gaps = sorted((top, top + height) for left, top, width, height in gaps if left < header.ASIDE < left + width)
            texts = [(float(y), int(size)) for x, y, size in re.findall(r"translate\((-[\d.]+) (-[\d.]+)\) scale\(0\.0(\d\d)0\)", svg) if size in sizes and float(x) < header.ASIDE]
            self.assertEqual(len(texts), 2)
            for y, size in texts:  # from the top of the digits to the tail of a y
                self.assertEqual(len([1 for top, bottom in gaps if top < y - .73 * size and y + .21 * size < bottom]), 1)
            for (_, bottom), (top, _) in zip(gaps, gaps[1:]):  # where two gaps met, the rope would be seen
                self.assertLess(bottom, top)

    def test_the_trucks_end_before_the_board_and_their_light_goes_behind_it(self):
        for tokens in range(4 * 10 ** 11, 24 * 10 ** 11, 10 ** 10):
            svg = header.wide(facts(tokens=tokens))
            self.assertLess(56 + cabs(svg) * header.TRUCK - 8, 664, tokens)
            self.assertLess(svg.index('fill="url(#beam)"'), svg.index('<rect y="-100" width="164"'))

    def test_the_words_on_the_sign_fit_and_can_be_read_at_the_size_github_shows(self):
        sign = header.works_sign()
        left, top, width, height = (float(n) for n in re.search(r'<rect x="(\S+)" y="(\S+)" width="(\S+)" height="(\S+)"', sign).groups())
        narrower = float(re.search(r'<g transform="scale\((\S+) 1\)">', sign).group(1))
        words = [(float(x), float(y), 1000 * float(scale)) for x, y, scale in re.findall(r"translate\((-\S+) (-\S+)\) scale\((\S+)\)", sign)]
        self.assertEqual(len(words), 2)
        for x, y, size in words:
            self.assertGreater(.728 * size * 846 / 1200, 6.5)  # the height of a capital letter in pixels: the banner is 846 wide there
            self.assertGreater(x * narrower, left + 2)
            self.assertTrue(top + 1.5 < y - .728 * size and y < top + height - 1.5)

    def test_letters_and_trucks_are_moved_inside_their_outlines(self):
        self.assertEqual(header.moved("M1 2 3 4L5 6H7V8Q9 10 11 12Z", 100), "M101 2 103 4L105 6H107V8Q109 10 111 12Z")
        self.assertEqual(header.moved("M61 -12v-31q0 -3 3 -3h13z", 100), "M161 -12v-31q0 -3 3 -3h13z")

    def test_the_tower_comes_out_of_the_ground_with_its_windows_standing_still(self):
        for draw in LAYOUTS:
            for f in (facts(), quiet(560), facts({"2026-12-23": 1})):
                svg = draw(f)
                up, back = (int(re.search(r"@keyframes %s\{from\{transform:translateY\((-?\d+)px\)\}\}" % name, svg).group(1)) for name in ("grow", "stay"))
                self.assertEqual(back, -up)  # as far as the edge of the clip goes up with the roof, the floors go back
                self.assertRegex(svg, r"\.grow,\.stay\{animation:grow [^}]*\}\.stay\{animation-name:stay\}")
                self.assertEqual(svg.count('<g class="grow"><g clip-path="url(#built)"><g class="stay">'), 2)  # the side and the front
                self.assertGreater(up, f.total // f.size * header.FLOOR + 45)  # the lift shaft is 45 above the top floor
                self.assertLessEqual(sum(header.GROW), header.START)

    def test_nothing_that_moves_jumps(self):
        for draw in LAYOUTS:
            for f in (facts(), quiet(560)):
                svg = draw(f)
                frames = dict(re.findall(r"@keyframes ([\w-]+)\{((?:[^{}]*\{[^}]*\})+)\}", svg))
                used = re.findall(r"[:,]([a-z][\w-]*) [\d.]+m?s ([^;},]*(?:\([^)]*\))?[^;},]*)", ";".join(re.findall(r"animation:[^}]*", svg)))
                self.assertGreater(len(used), 30)
                for name, how in used:
                    if "step" in how:
                        self.assertNotIn("transform", frames[name], name)
        svg = header.wide(quiet(560))
        for last, beats, seconds in (("", header.BEATS, min(header.ROUNDS)), ("-last", header.LAST_BEATS, header.LAST), ("-wash", header.WASH, header.WASH)):
            for name in ("load", "robot", *(("sign1", "sign2") if last != "-wash" else ()), *(("bag1", "bag2", "bag3") if last == "-last" else ())):
                at, frame = way(svg, name + last, beats), beats / seconds / 60
                for i in range(int(beats / frame) - 1):
                    if name == "robot" and last != "-wash" and not (outside(svg, last, i * frame, beats) and outside(svg, last, (i + 1) * frame, beats)):
                        continue  # he is in the tower
                    (x0, y0), (x1, y1) = at(i * frame), at((i + 1) * frame)
                    falling = name.startswith("sign") and i * frame < 6
                    self.assertLess(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5, 24 if falling else 9, (name + last, i * frame))

    def test_the_sandbags_come_out_of_the_tower_and_go_up_on_the_platform(self):
        for draw in LAYOUTS:
            svg = draw(facts())
            beats = header.LAST_BEATS
            load = way(svg, "load-last", beats)
            hidden = float(re.search(r"unseen ([\d.]+)s", svg).group(1))
            appear = (hidden - header.START - sum(header.ROUNDS)) / header.LAST * beats
            self.assertTrue(outside(svg, "-last", appear, beats))
            for name in ("bag1", "bag2", "bag3"):
                at = way(svg, name + "-last", beats)
                self.assertEqual(at(appear)[0], header.DOOR)
                offsets = {(round(at(beat)[0] - load(beat)[0], 1), round(at(beat)[1] - load(beat)[1], 1)) for beat in (20, 21, 22, 23, 24, 25, 27, 31)}
                self.assertEqual(len(offsets), 1, name)  # it lies still on the platform
                drawn = tuple(map(float, re.search(r'<g class="%s" transform="translate\((\S+) (\S+)\)' % name, svg).groups()))
                self.assertEqual(at(beats), drawn)

    def test_a_week_is_quiet_below_two_fifths_of_the_four_before_it(self):
        for week, expected in ((399, True), (400, False), (401, False)):
            self.assertEqual(header.quiet_week(quiet(week, 4000 + week)), expected, week)
        self.assertFalse(header.quiet_week(facts()))
        self.assertFalse(header.quiet_week(facts({})))
        self.assertFalse(header.quiet_week(facts({"2026-12-10": 4000, "2026-12-23": 1})))  # too little history
        self.assertFalse(header.quiet_week(facts({"2026-10-01": 4000, "2026-12-23": 1})))  # nothing in the four weeks before

    def test_only_the_floors_of_a_quiet_week_are_washed(self):
        self.assertEqual([header.washed(quiet(week)) for week in (90, 560, 1030, 1500)], [1, 2, 3, 4])
        self.assertEqual(header.washed(facts()), 0)
        still = {(DAY - datetime.timedelta(days=34)).isoformat(): 18000, "2026-12-20": 500}
        self.assertEqual(header.washed(facts(still)), 0)  # no contribution in the last three days: the crane stands still
        for total in range(12, 60000, 37):
            f = quiet((total - 1) // 11, total)
            self.assertTrue(1 <= header.washed(f) <= 4 and f.total // f.size >= header.washed(f) + 9, total)  # the platform stays above the door
        for draw in LAYOUTS:
            self.assertEqual(draw(quiet(560)).count('class="grime" opacity="0"'), 7)
            for word in ("grime", "glint", "-wash", "washes", 'class="wipe"', 'class="carry"'):
                self.assertNotIn(word, draw(facts()))

    def test_no_window_is_left_wet_or_dusty_behind_the_robot(self):
        for draw in LAYOUTS:
            for rows, week in enumerate((90, 560, 1030, 1500), 1):
                svg, seconds = draw(quiet(week)), header.WASH
                load, robot, seen = way(svg, "load-wash", seconds), way(svg, "robot-wash", seconds), set()
                frames = re.search(r"@keyframes film-wash\{(.*?\})\}", svg).group(1)
                water = [(float(share) * seconds / 100, int(up)) for share, up in re.findall(r"([\d.]+)%\{[^}]*scaleY\((\d)\)", frames)]
                self.assertEqual((water[0][1], water[-1][1]), (0, 0))
                for (start, before), (stop, after) in zip(water, water[1:]):
                    if before or after:  # he stands still while there is water
                        for at in (load, robot):
                            self.assertEqual(at(start + .01), at(stop - .01))
                for strip, clean in re.findall(r'class="grime" opacity="0" style="animation-duration:([\d.]+)s"><path d="M([\d.]+)', svg) or self.fail("no dust"):
                    moment = float(strip) - header.START
                    self.assertIn(1, [up for second, up in water if abs(second - moment) < .01])  # the water covers the strip when the dust goes
                    x, feet = robot(moment)
                    column = (x + header.POLE - 12) / 18
                    self.assertAlmostEqual(column, round(column), places=3)
                    self.assertEqual(float(clean), 3 + 18 * round(column) if round(column) else 0)
                    self.assertEqual(feet - header.REACH, tower_top(svg) + header.JIB - 2 + rows * header.FLOOR)
                    seen.add(round(column))
                self.assertEqual(seen, set(range(7)))
                self.assertEqual(svg.count("#6fd0ea"), 1)  # the only water is on his squeegee
                self.assertIn('<g class="wipe" opacity="0"><g class="film"', svg)

    def test_the_robot_comes_out_of_the_door_and_rides_on_the_platform(self):
        for draw in LAYOUTS:
            for week in (90, 560, 1030, 1500):
                svg, seconds = draw(quiet(week)), header.WASH
                load, robot = way(svg, "load-wash", seconds), way(svg, "robot-wash", seconds)
                xml.dom.minidom.parseString(svg.encode())
                self.assertEqual(svg.count('<g class="robot"'), 1)
                self.assertEqual(svg.count('class="lids"'), 2)  # he and the operator, with one lens each
                for name, at in (("load", load), ("robot", robot)):  # nothing jumps before or after the washing
                    drawn = tuple(map(float, re.search(r'<g class="%s" transform="translate\((\S+) (\S+)\)' % name, svg).groups()))
                    self.assertEqual((at(0), at(seconds)), (drawn, drawn), name)
                for step in range(1, seconds * 20):
                    second = step / 20
                    (hook, platform), (x, feet) = load(second), robot(second)
                    if 2.15 <= second <= 18.05:
                        self.assertAlmostEqual(feet, platform, delta=.3, msg=second)
                        self.assertLessEqual(abs(x - hook), 35.1, second)
                lift, turns = door(svg, "shut-wash", seconds), (header.TURN1, header.TURN2)
                changes = switches(svg, "carry-wash", seconds)
                self.assertEqual(len(changes), 4)
                for second in changes:  # his tools change hands behind the door of the lift, or while he turns round
                    if min(abs(second - turn) for turn in turns) > .01:
                        self.assertAlmostEqual(lift(second), 1, msg=second)
                        self.assertEqual(robot(second)[0], header.ROOF_DOOR)
                first = re.search(r"sign1 \d+s \S+ ([\d.]+)s", svg).group(1)
                self.assertEqual(float(first), header.START + header.WASH)  # the signs wait until he is done

    def test_days_after_the_last_day_are_left_out(self):
        self.assertEqual(facts({**history(), "2026-12-24": 5000}), facts())

    def test_only_a_part_of_a_load_is_drawn_as_a_partly_filled_drum(self):
        for tokens, trucks, partial in ((4 * 10 ** 11, 4, False), (TOKENS, 5, True), (0, 0, False), (6 * 10 ** 11, 6, False), (601 * 10 ** 9, 5, False)):
            for draw in LAYOUTS:
                svg = draw(facts(tokens=tokens))
                self.assertEqual(cabs(svg), trucks)
                self.assertEqual('id="empty"' in svg, partial)

    def test_on_a_phone_the_last_seven_days_stay_below_the_number_of_tokens(self):
        for total in range(14000, 60000, 900):
            for week in (100, 4000, 12000):
                svg = header.phone(facts({"2026-11-01": total - week, "2026-12-20": week}))
                tokens = float(re.findall(r'translate\(36\.0 ([\d.]+)\) scale\(0\.0500\)', svg)[1])  # the second of the three numbers
                label = 640 + float(re.search(r'translate\(\S+ (-[\d.]+)\) scale\(0\.0400\)', svg).group(1))
                self.assertGreater(label - 0.73 * 40, tokens + 10, (total, week))  # 0.73: the height of a digit

    def test_edge_values_give_valid_svg_inside_the_banner(self):
        for counts, tokens in (({}, 0), ({"2026-12-23": 1}, 1), ({"2026-12-23": 10 ** 6}, 10 ** 13), ({"2024-11-18": 7, "2026-12-01": 39}, 10 ** 11)):
            for draw in LAYOUTS:
                svg = draw(facts(counts, tokens))
                xml.dom.minidom.parseString(svg.encode())
                width, ground = (1200, 444) if draw is header.wide else (600, 640)
                for x in re.findall(r'\n<(?:g|path) fill="[^"]+" transform="translate\(([-0-9.]+) ', svg):
                    self.assertTrue(20 <= float(x) < width, x)
                self.assertGreater(ground + tower_top(svg), 35)  # the top of the crane is 35 above its cabin


if __name__ == "__main__":
    unittest.main()
