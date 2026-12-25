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


def way(svg, name, beats):
    """Where an element of the scene with the road signs is at a given beat."""
    frames = re.search(r"@keyframes %s\{((?:[\d.]+%%\{[^}]*\})+)\}" % name, svg).group(1)
    keys = [tuple(map(float, key)) for key in re.findall(r"([\d.]+)%\{transform:translate\(([-\d.]+)px,([-\d.]+)px\)", frames)]

    def at(beat):
        share = 100 * beat / beats
        for (start, x0, y0), (stop, x1, y1) in zip(keys, keys[1:]):
            if share <= stop:
                part = (share - start) / (stop - start)
                return x0 + (x1 - x0) * part, y0 + (y1 - y0) * part
    return at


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
            for name, letters in (("job", 24), ("work", 25)):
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
            rounds = [(int(length), float(start)) for length, start in re.findall(r"sign1(?:-last)? (\d+)s linear ([\d.]+)s", svg)]
            self.assertEqual(len(rounds), 5)
            for (length, start), (_, following) in zip(rounds, rounds[1:]):
                self.assertAlmostEqual(start + length, following)
            for last, beats in ROUNDS:
                for name in ("load", "sign1", "sign2", "robot"):  # a round ends with everything where it is drawn, so nothing jumps after it
                    drawn = tuple(map(float, re.search(r'<g class="%s" transform="translate\((\S+) (\S+)\)' % name, svg).groups()))
                    at = way(svg, name + last, beats)
                    self.assertEqual((at(0), at(beats)), (drawn, drawn), name)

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

    def test_days_after_the_last_day_are_left_out(self):
        self.assertEqual(facts({**history(), "2026-12-24": 5000}), facts())

    def test_only_a_part_of_a_load_is_drawn_as_a_partly_filled_drum(self):
        for tokens, trucks, partial in ((4 * 10 ** 11, 4, False), (TOKENS, 5, True), (0, 0, False), (6 * 10 ** 11, 6, False), (601 * 10 ** 9, 5, False)):
            for draw in LAYOUTS:
                svg = draw(facts(tokens=tokens))
                self.assertEqual(svg.count('href="#truck"'), trucks)
                self.assertEqual('id="level"' in svg, partial)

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
                for x in re.findall(r'\n<g fill="[^"]+" transform="translate\(([-0-9.]+) ', svg):
                    self.assertTrue(20 <= float(x) < width, x)
                self.assertGreater(ground + tower_top(svg), 35)  # the top of the crane is 35 above its cabin


if __name__ == "__main__":
    unittest.main()
