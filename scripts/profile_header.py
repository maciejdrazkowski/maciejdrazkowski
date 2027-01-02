#!/usr/bin/env python3
"""Render the profile banner as SVG (stdlib only), one for wide screens and one for phones.

A tower grows with every GitHub contribution and concrete trucks stand for the AI tokens. The tower counts all contributions so far, so it
does not get lower on quiet days, they only stop it growing. The dates beside it show how fast it went up, with what came in between, and
the floors of the last seven days are orange. On the roof a robot fights with two road signs, see signs(). In a quiet week it first washes
the windows of the newest floors, see washed()."""
import datetime
import json
import math
import os
import random
import re
import sys
import urllib.request
from typing import NamedTuple

USER, FIRST_YEAR = "maciekod", 2024
# Tokscale keeps the login the account had when it last signed in there.
TOKSCALE_USER = "maciejdrazkowski"
FRONT, SIDE, SLOPE = 132, 52, -0.36  # the tower: width of the front and of the side wall, rise of the side wall per unit to the right
ROOF_DOOR = 80                       # the door of the lift shaft on the roof
MAST = FRONT + SIDE + 26             # the crane, measured from the left edge of the tower
ROOM = 40                            # between two dates beside the tower, for the number of contributions between them
FLOOR, MAX_FLOORS = 8, 40            # height of a floor; floors of the highest tower
MAX_TRUCKS, TRUCK = 6, 100           # trucks at most; distance between two of them
WEEK = 7
CYCLE, WAVE, LARGER = 12, 0.085, 36 / 28  # the caption in motion: seconds of a cycle, delay of a letter per em to the right, size
JIB = 82                             # height of the jib above the top floor
GROW = (1.1, 2.8)                    # the tower goes up: the second it starts, because GitHub keeps the browser busy until then, and how many it takes
START = 4.5                          # the scene on the roof, see signs(): the second it starts
SOFT = "cubic-bezier(.37,0,.63,1)"   # every move starts and stops softly, as a swing does
RISE, DROP = "cubic-bezier(.33,.67,.67,1)", "cubic-bezier(.33,0,.67,.33)"  # thrown up, and falling down
TUMBLE = "cubic-bezier(.35,.1,.7,.8)"  # turning over on the way down
ROUNDS, BEATS = (20, 15, 12, 10), 30  # seconds of the rounds after which the signs fall again: he hurries more and more; beats in a round
LAST, LAST_BEATS = 29, 48            # the same for the last round, in which he takes his time with the sandbags
QUIET = 0.4                          # a quiet week: less than this share of an average week of the four before it
WASH = 20                            # seconds of the washing in a quiet week; the signs fall after it
GLOW = 430                           # radius of the light around the tower
CREAM, ORANGE, SAGE, LIGHT, DARK, YELLOW = "#f6f2df", "#f0b080", "#b7d3c4", "#ffd9a8", "#0f2f2d", "#f2c14e"
# A concrete truck 92 wide with its wheels on y = 0, facing right: its drum, the stripes on it, and the other parts with their colors.
BARREL = "M5 -29L15 -42Q38 -56 51 -43L59 -30 54 -19 13 -19z"
STRIPES = "".join("M%d -16l16 -42h7l-16 42z" % x for x in (-14, 6, 26, 46))
PARTS = [("M2 -17h78v6h-78z", "#5d7f76"), ("M0 -20l7 -3 5 8h-8z", "#c8d3c6"), ("M61 -12v-31q0 -3 3 -3h13q3 0 5 3l7 13q1 2 1 4v14z", "url(#cab)"),
         ("M69 -41h8q2 0 3 2l5 10h-16z", "#12302e"), ("M71 -39h4l-3 8h-1z", "#4d6462"), ("M65 -26.8h4v1.6h-4z", "#7d4f33"), ("M58 -11h33v4h-33z", "#33524c"),
         ("M87 -22h4v5h-4z", "#fff3cf")] + [
    ("".join("M%g -7a%g %g 0 1 0 %g 0a%g %g 0 1 0 -%g 0" % (x - r, r, r, 2 * r, r, r, 2 * r) for x in (14, 31, 76)), color) for r, color in ((7, "#0b2220"), (3.2, "#c8d3c6"))]
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "glyphs.json"), encoding="utf-8") as _f:
    GLYPHS = json.load(_f)


# Data

class Facts(NamedTuple):
    days: list                # (date, count, contributions before that day), oldest first
    last_day: datetime.date
    total: int
    week: int                 # contributions of the last seven days
    peak_day: datetime.date
    peak: int
    size: int                 # contributions per floor
    tokens: int
    load: int                 # tokens per truck
    rank: int
    users: int                # users in the Tokscale ranking

    def floors(self, day):
        """Floors standing at the end of `day`."""
        return sum(count for date, count, _ in self.days if date <= day) // self.size


def facts(contributions, tokens, rank, users, last_day):
    days, total = [], 0
    for iso in sorted(contributions):
        day = datetime.date.fromisoformat(iso)
        if day <= last_day:
            days.append((day, contributions[iso], total))
            total += contributions[iso]
    peak_day, peak = max(((day, count) for day, count, _ in days), key=lambda pair: pair[1], default=(last_day, 0))
    week = sum(count for day, count, _ in days if (last_day - day).days < WEEK)
    return Facts(days, last_day, total, week, peak_day, peak, floor_size(total), tokens, truck_load(tokens), rank, users)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "profile-banner"}), timeout=30) as resp:
        return resp.read().decode("utf-8")


def parse_calendar(page):
    """{date: count} from the contribution calendar of one year."""
    cells = re.findall(r'data-date="([\d-]+)" id="([^"]+)"', page)
    tips = dict(re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)<', page))
    counts = {}
    for day, cell in cells:
        number = re.match(r"([\d,]+) contribution", tips[cell])
        counts[day] = int(number.group(1).replace(",", "")) if number else 0
    heading = re.search(r"<h2[^>]*>\s*([\d,]+)\s+contributions?\b", page)
    if not counts or not heading or sum(counts.values()) != int(heading.group(1).replace(",", "")):
        raise ValueError("the days of the contribution calendar do not add up to its heading")
    return counts


def fetch_contributions(last_year):
    """Read from the calendar everybody sees on the profile, so the banner agrees with it. The API counts slightly less."""
    counts = {}
    for year in range(FIRST_YEAR, last_year + 1):
        counts.update(parse_calendar(get("https://github.com/users/%s/contributions?from=%d-01-01&to=%d-12-31" % (USER, year, year))))
    return counts


def fetch_tokscale():
    """(tokens, rank, users in the ranking) as shown on tokscale.ai."""
    user = json.loads(get("https://tokscale.ai/api/users/" + TOKSCALE_USER))
    ranking = json.loads(get("https://tokscale.ai/api/leaderboard?period=all&limit=1"))
    return user["stats"]["totalTokens"], user["user"]["rank"], ranking["pagination"]["totalUsers"]


# Scales and numbers

def floor_size(total):
    """Contributions per floor, rounded up to two digits: the tower stays close to its full height, and a change of scale costs it a floor or
    two, at most a tenth."""
    size = max(1, -(-total // MAX_FLOORS))
    unit = 10 ** max(0, len(str(size)) - 2)
    return -(-size // unit) * unit


def truck_load(tokens):
    """Tokens per truck: a round load, in steps so close that the convoy never shrinks to half when the scale changes."""
    unit = 1
    while True:
        for load in (10, 12, 15, 20, 25, 30, 40, 50, 60):
            if load * unit * MAX_TRUCKS >= tokens:
                return load * unit
        unit *= 10


def decimal(number):
    return ("%.1f" % number).removesuffix(".0")


def big(number):
    """Rounded, so a banner a few hours old still agrees with the numbers on the page around it."""
    for limit, letter in ((10 ** 12, "T"), (10 ** 9, "B"), (10 ** 6, "M"), (10 ** 3, "K")):
        if number >= limit * 0.99995:
            return decimal(number / limit) + letter
    return str(number)


def several(number, word):
    return "%s %s%s" % (number, word, "" if str(number) == "1" else "s")


def tower_legend(f):
    return "%s × %s" % (several(f.total // f.size, "floor"), several(format(f.size, ","), "contribution"))


def truck_legend(f):
    return "%s × %s" % (several(decimal(f.tokens / f.load), "truck"), several(big(f.load), "token"))


def short(day):
    return day.strftime("%b ") + str(day.day)


def updated(f):
    return "updated " + short(f.last_day)


def at_work(f):
    """The crane works after a contribution in the last three days."""
    return any(count for day, count, _ in f.days if (f.last_day - day).days < 3)


def quiet_week(f):
    """Whether the last seven days stayed below QUIET of an average week of the four before them. Without that much history no week is quiet."""
    first = f.last_day - datetime.timedelta(days=5 * WEEK - 1)
    if not f.days or f.days[0][0] > first:
        return False
    before = sum(count for day, count, _ in f.days if day >= first) - f.week
    return f.week < QUIET * before / 4


def washed(f):
    """How many floors the robot washes: in a quiet week those of the last seven days, or the top one when none was finished. A quiet
    week is less than a tenth of the four before it, so they are four at most and the platform stays well above the door."""
    return max(1, f.total // f.size - (f.total - f.week) // f.size) if at_work(f) and quiet_week(f) else 0


# Drawing

def text_width(font, value, size, spacing=0.0):
    return sum(GLYPHS[font][c][0] * size / 1000 + spacing for c in value) - spacing


def moved(outline, right):
    """An outline of M, L, Q and H commands, as letters have, or of relative ones after every M, moved to the right."""
    def move(command):
        name, numbers = command[0][0], command[0][1:].split()
        return name + " ".join("%g" % (float(n) + right) if name == "H" or name in "MLQ" and i % 2 == 0 else n for i, n in enumerate(numbers))
    return re.sub("[A-Za-z][^A-Za-z]*", move, outline)


def text(font, value, x, y, size, color, spacing=0.0, anchor="start", wave=0.0):
    """All letters are one outline, because a browser draws the whole banner again for every frame. With a `wave` there is one for every two
    letters, and its animation starts that many seconds later for every em to the right."""
    width = text_width(font, value, size, spacing)
    x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
    place = 'fill="%s" transform="translate(%.1f %.1f) scale(%.4f)"' % (color, x, y, size / 1000)
    letters, at = [], 0.0
    for char in value:
        advance, outline = GLYPHS[font][char]
        if outline:
            letters.append((at, outline))
        at += advance + spacing * 1000 / size
    if wave:
        return "<g %s>%s</g>" % (place, "".join(
            '<path style="animation-delay:%.2fs" d="%s"/>' % (wave * pair[0][0] / 1000, "".join(moved(outline, round(at)) for at, outline in pair))
            for pair in (letters[i:i + 2] for i in range(0, len(letters), 2))))
    return '<path %s d="%s"/>' % (place, "".join(moved(outline, round(at)) for at, outline in letters))


def line(d, color, width, extra=""):
    return '<path d="%s" fill="none" stroke="%s" stroke-width="%s"%s/>' % (d, color, width, extra)


def fill(items, color, extra=""):
    """Rectangles (x, y, width, height) of one color."""
    d = "".join("M%.1f %.1fh%.1fv%.1fh-%.1fz" % (x, y, w, h, w) for x, y, w, h in items)
    return '<path d="%s" fill="%s"%s/>' % (d, color, extra) if items else ""


def sky(width, ground, glow, free, dates):
    """Down to the line of the ground, with the light of the site around `glow`. `free` are the areas (left, top, right, bottom) without texts,
    where stars may be; the houses behind the `dates` have no light on and no mast, which would look like a piece of the rope of the crane."""
    rng = random.Random(7)
    stars = [(rng.uniform(x0, x1), rng.uniform(y0, y1), rng.choice((1.2, 1.6, 2)))
             for x0, y0, x1, y1 in free for _ in range((x1 - x0) * (y1 - y0) // 2000)]
    out = ['<rect width="%d" height="%d" fill="url(#sky)"/><rect x="%d" y="%d" width="%d" height="%d" fill="url(#glow)"/>' % (
        width, ground + 3, glow - GLOW, ground - GLOW, 2 * GLOW, GLOW + 3)]
    for part, name in ((stars[::2], "t1"), (stars[1::2], "t2")):
        out.append('<g class="%s">%s</g>' % (name, fill([(x, y, r, r) for x, y, r in part], CREAM, ' fill-opacity=".55"')))
    # Two rows of houses behind the site, the farther one paler.
    for seed, low, high, color, windows in ((3, 34, 92, "#1f4a46", 0), (11, 18, 62, "#173c39", 1)):
        rng, x, blocks, lit = random.Random(seed), -10, [], []
        while x < width:
            w, h = rng.randrange(26, 58), rng.randrange(low, high)
            blocks.append((x, ground - h, w, h))
            if rng.random() < 0.3 and int(x + w / 2) not in dates:
                blocks.append((x + w / 2 - 1, ground - h - 12, 2, 12))
            if windows:
                lit += [(x + 6 + 9 * i, ground - h + 8 + 11 * j, 3, 4) for i in range((w - 8) // 9) for j in range((h - 12) // 11)
                        if rng.random() < 0.22 and x + 6 + 9 * i not in dates]
            x += w + rng.choice((0, 0, 4, 9))
        out.append(fill(blocks, color) + fill(lit, LIGHT, ' fill-opacity=".5"'))
    return "".join(out)


def tower(f, rows=0):
    """The tower with its lower left corner at 0,0, and the height of its top. A floor belongs to the day that finished it: the busier the
    day, the more of its windows are lit. The top `rows` floors are dusty until they are washed. At first the roof goes up with the edge of a
    clip, and below it the floors come into view: they go back as much as the clip goes up, because so many windows would flicker on the move."""
    built = {}
    for day, count, before in f.days:
        for floor in range(before // f.size, (before + count) // f.size):
            built[floor] = (day, count)
    high = len(built)
    top = -high * FLOOR
    fresh = sum((f.last_day - day).days < WEEK for day, _ in built.values())
    front, side = {"on": [], "dim": [], "off": []}, {"on": [], "off": []}
    for floor, (day, count) in built.items():
        y = 2 - (floor + 1) * FLOOR
        rng = random.Random(floor)
        share = 0.1 + 0.8 * (count / f.peak) ** 0.5
        for col in range(14):
            front[rng.choice(("on", "on", "dim")) if rng.random() < share else "off"].append((4.5 + col * 9, y, 6.5, 4.4))
        for col in range(5):
            side["on" if rng.random() < share else "off"].append((4 + col * 9.5, y, 6, 4.4))
    walls, sides = [], []
    old = high - fresh
    for low, count, wall, edge in ((0, old, "url(#wall)", "#23504b"), (old, fresh, "url(#new)", "#7d4f33")):
        if count:
            walls.append('<rect y="%d" width="%d" height="%d" fill="%s"/>' % (-(low + count) * FLOOR, FRONT, count * FLOOR, wall))
            sides.append('<rect y="%d" width="%d" height="%d" fill="%s"/>' % (-(low + count) * FLOOR, SIDE, count * FLOOR + (0 if low else SIDE), edge))
    fifths = range(5, high, 5)  # a wider slab every fifth floor, so the floors can be counted
    rising, far = '<g class="grow"><g clip-path="url(#built)"><g class="stay">', 60 - top  # from below the ground, roof and all
    out = ['<style>@keyframes grow{from{transform:translateY(%dpx)}}@keyframes stay{from{transform:translateY(-%dpx)}}</style>' % (far, far),
           '<clipPath id="built"><rect x="-20" y="%d" width="%d" height="%d"/></clipPath>' % (top - 2, FRONT + 40, SIDE + 2 - top),
           '<g transform="matrix(1 %.2f 0 1 %d 0)">%s' % (SLOPE, FRONT, rising)] + sides
    out.append(fill(side["off"], "#0c2624", ' fill-opacity=".55"') + fill(side["on"], "#e0a468", ' fill-opacity=".85"'))
    out.append(line("".join("M0 %dh%d" % (-floor * FLOOR, SIDE) for floor in fifths), "#000", 1.4, ' stroke-opacity=".3"') + "</g></g></g></g>" + rising + "".join(walls))
    out.append(fill(front["off"], DARK, ' fill-opacity=".7"') + fill(front["dim"], "#d99a63"))
    for wider, light in ((2.4, .13), (1.1, .24)):  # what a lit window throws on the wall
        out.append(fill([(x - wider, y - wider, w + 2 * wider, h + 2 * wider) for x, y, w, h in front["on"]], ORANGE, ' fill-opacity="%s"' % light))
    out.append(fill(front["on"], LIGHT))
    out.append(line("".join("M0 %dh%d" % (-floor * FLOOR, FRONT) for floor in fifths), CREAM, 1.4, ' stroke-opacity=".4"'))
    out.append(line("M%d %dV0" % (FRONT, top), "#000", 1, ' stroke-opacity=".25"'))
    if high > 3:
        out.append('<path d="M50 0h32v-23h-32z" fill="%s"/><path d="M61 0v-23M71 0v-23" stroke="%s" stroke-width="2"/><path d="M44 -27h44v4h-44z" fill="%s"/>' % (
            LIGHT, DARK, CREAM))
    out.append(grime(top, rows) + "</g></g>%s</g>" % deck(top - 4, (f.total % f.size) / f.size))
    return "".join(out), top


def grime(top, rows):
    """Dust on the top `rows` floors, in strips two windows wide. A strip goes when the water covers all its windows, so what is left is the
    wall as it was, and when all are clean a light runs over them. Without animations everything is clean."""
    out = []
    for strip, start in STROKES if rows else ():
        left, right = 3 + 18 * strip if strip else 0, 21 + 18 * strip if strip < 6 else FRONT
        out.append('<g class="grime" opacity="0" style="animation-duration:%.2fs">%s%s</g>' % (
            START + start + STROKE / 2, fill([(left, top, right - left, rows * FLOOR)], "#8a8378", ' fill-opacity=".25"'),
            fill([(4.5 + col * 9, top + 2 + row * FLOOR, 6.5, 4.4) for col in (2 * strip, 2 * strip + 1) for row in range(rows)], "#a59c8c", ' fill-opacity=".92"')))
    if rows:
        high = rows * FLOOR
        out.append('<clipPath id="newest"><rect y="%d" width="%d" height="%d"/></clipPath><g clip-path="url(#newest)"><path class="glint" '
                   'd="M-40 %dl%d %dh16l%d %dzM-18 %dl%d %dh5l%d %dz" fill="#fff" fill-opacity=".55"/></g>' % (
                       top, FRONT, high, top + high, high // 2, -high, -high // 2, high, top + high, high // 2, -high, -high // 2, high))
    return "".join(out)


def deck(y, progress):
    """The roof with the columns of the next floor: they go up one by one as its contributions come in."""
    rise = SIDE * SLOPE
    out = ['<path d="M-3 %dh%dl%d %.1fh-%dz" fill="#cfc8b0"/>' % (y, FRONT + 6, SIDE, rise, FRONT + 6),
           '<path d="M-3 %dh%dv4h-%dz" fill="%s"/><path d="M%d %dl%d %.1fv4l-%d %.1fz" fill="#a39c86"/>' % (
               y, FRONT + 6, FRONT + 6, CREAM, FRONT + 3, y, SIDE, rise, SIDE, -rise)]
    back = [(49 + i * 38, y + rise * .8) for i in range(4)]
    front = [(6 + i * 29, y + rise * .12) for i in range(5)]
    ready = round(progress * len(back + front))
    for row, left in ((back, ready), (front, ready - len(back))):
        if row is front:
            out.append('<path d="M70 %.1fh28v-25h-28z" fill="#b9b29b"/><path d="M98 %.1fl9 -4v-25l-9 4z" fill="#8f8973"/><path d="M70 %.1fl9 -4h28l-9 4z" fill="%s"/>' % (
                y - 5, y - 5, y - 30, CREAM) + '<path d="M%d %dh13v-22h-13z" fill="%s"/>' % (ROOF_DOOR - 6, y - 5, DARK))
        out.append(fill([(cx, cy - 15, 5, 15) for cx, cy in row[:max(0, left)]], CREAM))
        out.append(line("".join("M%.1f %.1fv-6m3 6v-6" % (cx + 1, cy - (15 if i < left else 0)) for i, (cx, cy) in enumerate(row)), "#d08a55", 1.1))
    return "".join(out)


def vest(low):
    return ('<path d="M-3.6 %.1fV-10.8h7.2V%.1fz" fill="#ff7a3c" stroke="#12302e" stroke-width="1.4" paint-order="stroke"/><path d="M-3.6 -8.2h7.2v1.4h-7.2z" fill="%s"/>'
            % (low, low, CREAM))


def head(eyes, mouth=""):
    """The head of a robot in a helmet: a box of light steel with a bolt on each side, one lens and the slots of a loudspeaker. `eyes` is the
    class that moves the lens."""
    return "".join([
        '<path d="M-5.9 -15h1.8v3h-1.8zM4.1 -15h1.8v3h-1.8z" fill="#8fa3a8" stroke="#12302e" stroke-width=".6"/>',
        '<rect x="-4.5" y="-16.4" width="9" height="5.8" rx="1" fill="#dfe7e2" stroke="#12302e" stroke-width="1.4" paint-order="stroke"/>',
        '<circle cy="-13.9" r="2" fill="#12302e"/><g class="%s"><circle class="lids" cy="-13.9" r="1" fill="#ffb02e" style="transform-origin:0 -13.9px"/></g>' % eyes,
        line("M-2 -11.4h4", "#12302e", .9, ' stroke-dasharray=".8"'), mouth,
        '<path d="M-4.9 -16q0 -3.8 4.9 -3.8t4.9 3.8z" fill="%s" stroke="#12302e" stroke-width=".7"/>' % YELLOW,
    ])


def crane(top):
    jib, tip = top - JIB, -66
    out = ['<g class="n">%s</g>' % line("".join("M%d %dL%d %d" % (FRONT + SIDE - 4, y - 14, MAST, y - 20) for y in range(-80, top, -96)), "#b87b4c", 2.4)]
    out.append(line("M%d 0V%dM%d 0V%d" % (MAST - 7, jib, MAST + 7, jib), ORANGE, 2.6))
    out.append(line("M" + "L".join("%d %d" % (MAST + (7 if i % 2 else -7), y) for i, y in enumerate(range(0, jib, -14))), "#d08a55", 1.5))
    out.append(line("M%d %dH%dM%d %dH%dM%d %dL%d %d" % (tip, jib, MAST + 42, tip + 12, jib - 9, MAST - 7, tip, jib, tip + 12, jib - 9), ORANGE, 2.4))
    out.append(line("M" + "L".join("%d %d" % (x, jib - 9 if i % 2 == 0 else jib) for i, x in enumerate(range(tip + 12, MAST - 8, 9))), "#d08a55", 1.2))
    out.append(line("M%d %dL%d %dL%d %dM%d %dL%d %dL%d %d" % (
        MAST - 7, jib, MAST, jib - 34, MAST + 7, jib, tip + 62, jib - 9, MAST, jib - 34, MAST + 40, jib), ORANGE, 1.8))
    out.append('<path d="M%d %dh10v17h-10zM%d %dh10v17h-10z" fill="#c9b48f"/>' % (MAST + 20, jib, MAST + 32, jib))
    out.append('<path d="M%d %dh34v32h-27l-7 -9z" fill="%s"/><path d="M%d %dh28v24h-22l-6 -8z" fill="%s"/>' % (MAST - 42, jib + 2, CREAM, MAST - 39, jib + 5, "#3a7d74"))
    out.append('<g transform="translate(%d %d) scale(1.5)"><g class="yell">%s%s</g></g>' % (MAST - 23, jib + 36, vest(-3.8), head(
        "watch", '<g class="mouth" opacity="0"><path d="M-3 -12.1h6v2.2h-6z" fill="#12302e"/><path d="M-2.2 -11.6v1.2M0 -11.6v1.2M2.2 -11.6v1.2" stroke="#ffb02e"/></g>')))
    out.append('<circle class="beacon" cx="%d" cy="%d" r="3" fill="#ff6b4a"/>' % (MAST, jib - 35))
    return "".join(out)


class Part(NamedTuple):
    """A part of the scene on the roof: the rounds after which the signs fall again, the last round, or the washing before them."""
    suffix: str               # of the names of its animations
    beats: int
    runs: tuple               # (start, seconds), one after another


def programme(rows):
    """(the rounds, the last round, the washing). The signs wait until the washing is done."""
    start = START + (WASH if rows else 0)
    return (Part("", BEATS, tuple((start + sum(ROUNDS[:i]), seconds) for i, seconds in enumerate(ROUNDS))),
            Part("-last", LAST_BEATS, ((start + sum(ROUNDS), LAST),)), Part("-wash", WASH, ((START, WASH),)))


def track(name, keys, part, timing=SOFT):
    """The animation of one element from (beat, declarations): the same in all runs of a part, only faster and faster. After the last round the
    element is as drawn."""
    name += part.suffix
    frames = "".join("%s%%{%s}" % (("%.2f" % (100 * beat / part.beats)).rstrip("0").rstrip("."), what) for beat, what in keys)
    use = ["%s %ds %s %.1fs%s" % (name, seconds, timing, start, "" if i or part.suffix == "-last" else " backwards")
           for i, (start, seconds) in enumerate(part.runs)]
    return "@keyframes %s{%s}" % (name, frames), ",".join(use)


def path(name, keys, part):
    """A way through the scene, from (beat, x, y), or (beat, x, y, timing) for a move that is not soft."""
    return track(name, [(key[0], "transform:translate(%.1fpx,%.1fpx)%s" % (key[1], key[2], ";animation-timing-function:" + key[3] if len(key) > 3 else ""))
                        for key in keys], part)


def shown(name, spans, part, fade=0):
    """Seen only in the `spans` of beats, from one moment to the next or with a `fade` of some beats at both ends."""
    beats = part.beats
    if fade:
        ends = [(beat, "opacity:%d" % seen) for start, stop in spans for beat, seen in ((start, 0), (start + fade, 1), (stop - fade, 1), (stop, 0))]
        return track(name, [(0, "opacity:0"), *ends, (beats, "opacity:0")], part)
    keys = [(0, "opacity:%d" % (spans[0][0] == 0))]
    for start, stop in spans:
        keys += [(start, "opacity:1")] * (start > 0) + [(stop, "opacity:0")] * (stop < beats)
    return track(name, keys + [(beats, "opacity:%d" % (spans[-1][1] == beats))], part, "step-end")


def glance(name, keys, part):
    """Eyes that look from one place to another, from (beat, place): they get there in a moment, but on the way."""
    frames = [(0, keys[0][1])]
    for (_, before), (beat, after) in zip(keys, keys[1:]):
        if after != before:
            frames += [(beat, before), (beat + .25, after)]
    return track(name, [(beat, "transform:translate(%.1fpx,%.1fpx)" % place) for beat, place in frames + [(part.beats, keys[-1][1])]], part)


def doorways(passes, part):
    """The robot going through a door, from (start, stop, his size at the end): he gets smaller on his way in, and larger on his way out."""
    keys = [(0, 1)] + [key for start, stop, size in passes for key in ((start, 1 if size == INSIDE else INSIDE), (stop, size))] + [(part.beats, 1)]
    return track("body", [(beat, "transform:scale(%s)" % size) for beat, size in keys], part)


def leaves(name, width, keys, part):
    """The two halves of a sliding door, `width` each, from (beat, 0 when it is open or 1 when it is closed)."""
    return track(name, [(beat, "transform:translate(-%spx,0) scaleX(%d)" % (width, closed)) for beat, closed in keys], part)


def second(part, beat):
    """The second of the banner in which a beat of a part comes, the first time."""
    start, seconds = part.runs[0]
    return start + seconds * beat / part.beats


# The scene, measured from the lower left corner of the tower.
HOOK, ASIDE = 35, -49                       # the hook: above the roof, and beside the tower, where the rope hangs between month and day
AIR = 24                                    # how far above the top floor the platform hangs: with a sign on it there is still room below the jib
DOOR, OVERHEAD = 66, -17                    # the door of the tower; what the robot carries over his head
ON1, ON2, ON3 = -14, 24, 12                 # the places of the signs and of the sandbags on the platform, from the hook
HANGING, RAISED = "transform:rotate(-18deg) scale(1,1)", "transform:rotate(-155deg) scale(1,2.1)"  # the arms of the robot
INSIDE = .62                                # the size of the robot in a doorway: he is farther away there, and fits in
WAIT1, WAIT2, END1, END2 = 20, 104, 111, 152  # where the signs lie on the ground and where they stand on the roof
BAGS = ((END1 - 17, 34.4), (END1 + 16, 35.2), (END2, 36))  # where the sandbags end, and at which beat, from the top of the pile


def moves(top, part):
    """{element: its animations} for one round. The last one is longer: the robot also fetches the sandbags (`more` beats on the ground) and
    lays them down (`lay` beats on the roof)."""
    last = part.suffix == "-last"
    rail, deck = top - JIB + 4, top - 7         # the trolley, and the feet of the robot on the roof
    high, landed, low = top - AIR, top - 11, -5  # the platform: in the air, on the roof, on the ground
    more, lay, end = (4.4, 4.7, LAST_BEATS) if last else (0, 0, BEATS)
    lift, back, free, glad = (15.8 + more, 19 + more), (20.4 + more, 21.1 + more), 27.8 + more + lay, 39.6 if last else end - 1.4
    # The platform; the trolley and the rope take the same beats.
    ways = [(0, HOOK, high), (3, HOOK, high), (4.4, ASIDE, high), (7.8, ASIDE, low), (lift[0], ASIDE, low), (lift[1], ASIDE, high),
            (back[0], HOOK, high), (back[1], HOOK, landed), (free, HOOK, landed), (free + .8, HOOK, high), (end, HOOK, high)]

    def ride(on, above=0):
        return [(beat, x + on, y + above) for beat, x, y in ways if lift[0] <= beat <= back[1]]

    def sign(name, fall, wait, take, put, on, unload, drop, to, lying):
        """It falls, jumps once, is lifted, carried, put on the platform, moved by the crane, lifted, carried and put down."""
        air = [(fall + 1.4 * u, to + (wait - to) * u * u * (3 - 2 * u), deck - deck * u * u, "linear") for u in (i / 14 for i in range(14))]
        unload, drop = unload + more, drop + more
        way = [(0, to, deck), *air, (fall + 1.4, wait, 0, RISE), (fall + 1.6, wait, -9, DROP), (fall + 1.8, wait, 0),
               (take - .4, wait, 0), (take, wait, OVERHEAD), (put - .3, ASIDE + on, OVERHEAD), (put, ASIDE + on, low),
               *ride(on), (unload - .3, HOOK + on, landed), (unload, HOOK + on, deck + OVERHEAD), (drop - .3, to, deck + OVERHEAD), (drop, to, deck),
               (end, to, deck)]
        turns = [(0, 0), (fall - 1.5, 0), (fall - 1.2, -4), (fall - .9, 5), (fall - .6, -7), (fall - .3, 8), (fall, -14, TUMBLE),
                 (fall + 1.4, lying, RISE), (fall + 1.6, lying + 14, DROP), (fall + 1.8, lying), (take - .4, lying), (take, -360)]
        if last:  # they shake once more, but the sandbags hold them
            turns += [(38, -360), (38.2, -366), (38.5, -355), (38.8, -363), (39.1, -360)]
        turns = [(beat, "transform:rotate(%ddeg)%s" % (angle, "".join(";animation-timing-function:" + how for how in timing)))
                 for beat, angle, *timing in turns + [(end, -360)]]
        return {name: [path(name, way, part)], "turn" + name[-1]: [track("turn" + name[-1], turns, part)]}

    robot = [(0, ROOF_DOOR, deck), (2.45, ROOF_DOOR, deck), (2.75, ROOF_DOOR, deck - 2), (3.2, ROOF_DOOR, deck - 2), (3.3, DOOR, 0), (7.05, DOOR, 0),
             (7.6, WAIT1, 0), (8, WAIT1, 0), (9.2, ASIDE + ON1, 0), (9.5, ASIDE + ON1, 0),
             (11.8, WAIT2, 0), (12.2, WAIT2, 0), (14, ASIDE + ON2, 0), (14.3, ASIDE + ON2, 0), (15.6, DOOR, 0)]
    if last:
        robot += [(17.1, DOOR, 0), (18.6, ASIDE + ON3, 0), (18.9, ASIDE + ON3, 0), (20, DOOR, 0)]
    robot += [(17 + more, DOOR, 0), (17.1 + more, ROOF_DOOR, deck - 2), (20.85 + more, ROOF_DOOR, deck - 2), (21.15 + more, ROOF_DOOR, deck),
              (21.6 + more, HOOK + ON2, deck), (21.9 + more, HOOK + ON2, deck),
              (23.2 + more, END2, deck), (23.5 + more, END2, deck), (25.3 + more, HOOK + ON1, deck), (25.6 + more, HOOK + ON1, deck), (27 + more, END1, deck), (27.3 + more, END1, deck)]
    if last:
        robot += [(32.8, HOOK + ON3, deck), (33.1, HOOK + ON3, deck)] + [(beat - wait, x, deck) for x, beat in BAGS for wait in (.3, 0)]
    robot.append((free, ROOF_DOOR, deck))
    for jump in range(6 if last else 1):  # for joy
        robot += [(glad + jump + .1, ROOF_DOOR, deck, RISE), (glad + jump + .35, ROOF_DOOR, deck - 5, DROP), (glad + jump + .6, ROOF_DOOR, deck)]
    robot.append((end, ROOF_DOOR, deck))
    walks = [(a[0], b[0], b[1] - a[1]) for a, b in zip(robot, robot[1:]) if a[1] != b[1] and a[2] == b[2]]
    # He is seen and unseen only behind a closed door: the lift on the roof and the door of the tower.
    passes = [(2.45, 2.75, INSIDE), (6.7, 7.05, 1), (15.6, 15.9, INSIDE), *[(16.75, 17.05, 1), (20, 20.25, INSIDE)] * last, (20.85 + more, 21.15 + more, 1)]
    opened = [(6.4, 7.9), (14.9, 16.2), *[(16.5, 17.8), (19.3, 20.5)] * last]
    on_foot = sorted([walk[:2] for walk in walks] + [way[:2] for way in passes])
    # Where he looks: ahead when he walks, at the platform while he waits for it, at the signs on the roof.
    eyes = [(0, 1), (7.6, -1), (free, 1), (end, 1)] + [(start, 1 if way > 0 else -1) for start, _, way in walks]
    hands = [(7.6, 9.5), (11.8, 14.3), *[(16.8, 18.9)] * last, (21.6 + more, 23.5 + more), (25.3 + more, 27.3 + more), *[(32.8, BAGS[-1][1])] * last, (glad, end)]
    stairs = -top - 3 * FLOOR
    out = {
        "trolley": [track("trolley", [(beat, "transform:translate(%dpx,%dpx)" % (x, rail)) for beat, x, _ in ways], part)],
        "rope": [track("rope", [(beat, "transform:translate(%dpx,%dpx) scaleY(%.1f)" % (x, rail, y - 40 - rail)) for beat, x, y in ways], part)],
        "load": [path("load", ways, part)],
        **sign("sign1", 3.2, WAIT1, 8, 9.5, ON1, 25.6, 27.3, END1, -450),
        **sign("sign2", 3.5, WAIT2, 12.2, 14.3, ON2, 21.9, 23.5, END2, -270),
        "robot": [path("robot", robot, part), shown("outside", [(0, 3.1), (6.4, 16.2), *[(16.5, 20.5)] * last, (20.6 + more, end)], part)],
        "body": [doorways(passes, part)],
        "shut": [leaves("shut", 6.5, [(0, 0), (2.75, 0), (3, 1), (20.6 + more, 1), (20.85 + more, 0), (end, 0)], part)],
        "glass": [leaves("glass", 14, [(0, 1), *[key for start, stop in opened for key in ((start, 1), (start + .3, 0), (stop - .3, 0), (stop, 1))], (end, 1)], part)],
        "walk": [shown("walk", on_foot, part)],
        "stand": [shown("stand", list(zip([0] + [stop for _, stop in on_foot], [start for start, _ in on_foot] + [end])), part)],
        "up": [track("hands", [(0, HANGING), *[key for start, stop in hands for key in (
            (start, HANGING), (start + .35, RAISED), (stop - .35, RAISED), (stop, HANGING))], (end, HANGING)], part)],
        "alarm": [shown("alarm", [(2.3, 3)] + [(38, 39.1)] * last, part, .12)],
        "eyes": [glance("eyes", [(beat, (.9 * to, 0)) for beat, to in sorted(eyes)], part)],
        "watch": [glance("watch", [(0, (-.7, 0)), (4.4, (-.7, .7)), (lift[1], (-.7, 0))], part)],  # the operator looks at what hangs on the crane
        # He shouts from the first wobble until the signs have landed.
        "yell": [track("yell", [(0, "transform:none"), (2.2, "transform:none")] + [
            (2.2 + .4 * i, "transform:translate(%.1fpx,%.1fpx)" % ((-.8, -.5) if i % 2 else (.5, 0))) for i in range(1, 10)] + [(6.2, "transform:none"), (end, "transform:none")], part)],
        "mouth": [shown("mouth", [(start + .8 * i, start + .55 + .8 * i) for start in (2.2, 39.8)[:1 + last] for i in range(5)], part)],
        "shout": [shown("shout", [(2.2, 6.3)], part, .2)],
        "open": [shown("open", opened, part)],
        # The light in the windows, where the lift with him is on its way down and up again.
        "stairs": [track("stairs", [(beat, "transform:translateY(%dpx)" % -y) for beat, y in (
            (0, stairs), (3.1, stairs), (6.4, 0), (opened[-1][1], 0), (20.5 + more, stairs), (end, stairs))], part),
                   shown("light", [(3.1, 6.7), (opened[-1][1], 20.6 + more)], part, .3)],
    }
    for i, beat in enumerate((4.6, 4.9), 1):
        out["dust%d" % i] = [track("dust%d" % i, [(0, "opacity:0"), (beat - .01, "opacity:0;transform:scale(.3)"), (beat, "opacity:1;transform:scale(.3)"),
                                                (beat + 1.2, "opacity:0;transform:scale(1)"), (end, "opacity:0")], part, "ease-out")]
    if last:
        out["praise"] = [shown("praise", [(glad, 47)], part, .3)]
        # The sandbags: a pile that he carries out of the tower, puts between the signs, takes off the platform and lays down one by one.
        for i, (to, drop) in enumerate(BAGS):
            above = -7.5 * (len(BAGS) - 1 - i)
            carried = [(beat - wait, x, deck + OVERHEAD - 4 + above) for x, beat in BAGS[:i + 1] for wait in (.3, 0)][:-1]
            out["bag%d" % (i + 1)] = [path("bag%d" % (i + 1), [
                (0, DOOR, above), (16.7, DOOR, above), (17.1, DOOR, OVERHEAD - 4 + above), (18.6, ASIDE + ON3, OVERHEAD - 4 + above), (18.9, ASIDE + ON3, low + above), *ride(ON3, above),
                (32.8, HOOK + ON3, landed + above), (33.1, HOOK + ON3, deck + OVERHEAD - 4 + above), *carried, (drop, to, deck), (end, to, deck)], part)]
    return out


# The washing. The robot takes the platform down to the newest floors and does two columns of windows at a time: up with the water, down with
# the squeegee. He walks on only when the strip is clean and dry. Seconds from the start of the scene.
NEAR, FAR = HOOK, 89                        # the two places of the hook: the platform stays in front of the tower, the rope beside the signs
STROKE, POLE, REACH = .9, 5, 36             # seconds up and down; the pole to the right of the robot; the squeegee above his feet
STROKES = ((3, 4.7), (2, 5.9), (1, 7.1), (0, 8.3), (4, 10.9), (5, 12.1), (6, 13.3))  # strip of two columns, when he starts on it
FETCH, TURN1, TURN2, SHINE, STORE = .9, 4.55, 14.4, 14.5, 19.2  # he has his tools, faces the windows, faces us, the windows shine, the tools are back


def wash_moves(top, rows, part):
    """{element: its animations} for the washing, like moves(). He takes the lift for his tools, and again to put them back."""
    rail, deck, landed, high = top - JIB + 4, top - 7, top - 11, top - AIR
    low, rise = top + rows * FLOOR + REACH, rows * FLOOR - 1  # the platform at work, and the way of the squeegee
    ways = [(0, NEAR, high), (.3, NEAR, high), (1.3, NEAR, landed), (2.6, NEAR, landed), (3.1, NEAR, high), (4.4, NEAR, low), (9.3, NEAR, low),
            (10.5, FAR, low), (14.6, FAR, low), (15.7, NEAR, low), (17.1, NEAR, high), (17.6, NEAR, landed), (18.7, NEAR, landed),
            (19.3, NEAR, high), (WASH, NEAR, high)]

    def ride(start, stop, on):
        return [(beat, x + on, y) for beat, x, y in ways if start <= beat <= stop]

    robot = [(0, ROOF_DOOR, deck), (.2, ROOF_DOOR, deck), (.5, ROOF_DOOR, deck - 2), (1.35, ROOF_DOOR, deck - 2), (1.65, ROOF_DOOR, deck, "linear"),
             (2, 72, deck, "linear"), (2.1, 70, landed, "linear"), (2.5, 61, landed), *ride(2.6, 4.4, 26)]
    for strip, start in STROKES:
        if strip == 4:  # the first one the platform has to move for
            robot += ride(9.3, 10.5, robot[-1][1] - NEAR)
        x = 12 + 18 * strip - POLE
        robot += [(start - .3, robot[-1][1], low)] * (robot[-1][1] != x) + [(start, x, low), (start + STROKE, x, low)]
    robot += [*ride(14.6, 17.6, robot[-1][1] - FAR), (17.7, 61, landed, "linear"), (18.1, 70, landed, "linear"), (18.2, 72, deck, "linear"), (18.5, ROOF_DOOR, deck),
              (18.8, ROOF_DOOR, deck - 2), (19.6, ROOF_DOOR, deck - 2), (19.9, ROOF_DOOR, deck), (WASH, ROOF_DOOR, deck)]
    platform = {key[0]: key[1] for key in ways}
    walks = sorted([(a[0], b[0]) for a, b in zip(robot, robot[1:]) if a[1] != b[1] and not (a[0] in platform and b[0] in platform and platform[a[0]] != platform[b[0]])]
                   + [(.2, .5), (1.35, 1.65), (18.5, 18.8), (19.6, 19.9)])
    strokes = [(0, 0)] + [(start + STROKE * half / 2, half % 2) for _, start in STROKES for half in range(3)] + [(WASH, 0)]
    return {
        "trolley": [track("trolley", [(beat, "transform:translate(%dpx,%dpx)" % (x, rail)) for beat, x, _ in ways], part)],
        "rope": [track("rope", [(beat, "transform:translate(%dpx,%dpx) scaleY(%.1f)" % (x, rail, y - 40 - rail)) for beat, x, y in ways], part)],
        "load": [path("load", ways, part)],
        "robot": [path("robot", robot, part)],
        # Through the door of the lift, and round on his heel: to the windows, and back to us.
        "body": [track("body", [(beat, "transform:scale(%s,%s)" % size) for beat, size in (
            (0, (1, 1)), (.2, (1, 1)), (.5, (INSIDE, INSIDE)), (1.35, (INSIDE, INSIDE)), (1.65, (1, 1)), (TURN1 - .15, (1, 1)), (TURN1, (.1, 1)), (TURN1 + .15, (1, 1)),
            (TURN2 - .15, (1, 1)), (TURN2, (.1, 1)), (TURN2 + .15, (1, 1)), (18.5, (1, 1)), (18.8, (INSIDE, INSIDE)), (19.6, (INSIDE, INSIDE)), (19.9, (1, 1)), (WASH, (1, 1)))], part)],
        "shut": [leaves("shut", 6.5, [(0, 0), (.5, 0), (.75, 1), (1.1, 1), (1.35, 0), (18.8, 0), (19.05, 1), (19.35, 1), (19.6, 0), (WASH, 0)], part)],
        "walk": [shown("walk", walks, part)],
        "stand": [shown("stand", list(zip([0] + [stop for _, stop in walks], [start for start, _ in walks] + [WASH])), part)],
        "down": [shown("rest", [(0, FETCH), (STORE, WASH)], part)],
        "carry": [shown("carry", [(FETCH, TURN1), (TURN2, STORE)], part)],
        "wipe": [shown("wipe", [(TURN1, TURN2)], part)],
        "film": [track("film", [(beat, "transform:translate(%dpx,%dpx) scaleY(%d)" % (POLE, -REACH, up)) for beat, up in strokes], part)],
        "blade": [track("blade", [(beat, "transform:translate(%dpx,%dpx)" % (POLE, -REACH - rise * up)) for beat, up in strokes], part)],
        "arm": [track("arm", [(beat, "transform:translateY(%dpx)" % (-4 * up)) for beat, up in strokes], part)],
        "eyes": [glance("eyes", [(0, (.9, 0)), (1.65, (-.9, 0)), (17.7, (.9, 0))], part)],
        "watch": [glance("watch", [(0, (-.7, 0)), (3.1, (-.7, .7)), (17.1, (-.7, 0))], part)],
    }


def limb(d, width=1.9):
    """An arm of the robot, with an outline so that it stands out from what is behind it."""
    return line(d, "#12302e", width + 1.3, ' stroke-linecap="round"') + line(d, "#a9bcc4", width, ' stroke-linecap="round"')


def squeegee(rows):
    """What he washes with, from his feet: a pole that gets longer, a squeegee, and the water, which is only ever under it."""
    rise = rows * FLOOR - 1
    return "".join([
        '<g class="film" transform="translate(%d %d) scale(1 0)">%s%s</g>' % (POLE, -REACH, fill([(-9, -rise, 18, rise)], "#6fd0ea", ' fill-opacity=".75"'), fill([(-.8, -rise, 1.6, rise)], CREAM)),
        line("M%d -18V%d" % (POLE, -REACH), CREAM, 1.6),
        '<g class="blade" transform="translate(%d %d)">%s%s</g>' % (POLE, -REACH, '<path d="M-8 1q0 3.4 3 2.4q2 2.6 4.4 .4q2.6 2.2 4.6 -.4q3.6 1 4 -2.4z" fill="#fff"/>',
                                                                   fill([(-9, -1.5, 18, 3)], YELLOW)),
        '<g class="arm">%s</g>' % limb("M4.4 -12.5L10.5 -18L%d -27" % POLE, 2.4),
    ])


def bucket():
    return ('<path d="M-3.2 -6L0 -8L3.2 -6" stroke="#dfe7e2" stroke-width=".7" fill="none"/><path d="M-3.4 -6h6.8l-.8 4.8h-5.2z" fill="#4fb3d0" stroke="#12302e" stroke-width=".7"/>'
            '<path d="M-3.3 -6q.1 -1.7 1.7 -1.3q1.4 -1.4 2.7 0q1.8 -.4 2.2 1.3z" fill="#fff"/>')


def signs(top, busy, rows=0, gaps=()):
    """Two road signs fall off the roof. A robot walks down through the tower, puts them on the platform of the crane, walks up and sets them
    up again, faster every time. The fifth time he brings sandbags along, and the signs stay. A round starts and ends with the signs on the
    roof, which is also what is drawn without animations and on a quiet site. Nobody is ever under the load or under the falling signs: the
    robot is inside the tower then, waits until the platform has landed, and it leaves the ground only after he has. When there are `rows` floors
    to wash, he does that first. The rope has `gaps`, (left, top, width, height), at the texts beside the tower."""
    rail, deck, high = top - JIB + 4, top - 7, top - AIR
    stairs = -top - 3 * FLOOR
    css = ""
    if busy:
        first, final, before = programme(rows)
        rounds, last = moves(top, first), moves(top, final)
        wash = wash_moves(top, rows, before) if rows else {}
        css = ("<style>%s%s.leg{animation:step .3s ease-in-out infinite alternate}.leg+.leg{animation-direction:alternate-reverse}"
               "@keyframes step{from{transform:rotate(-28deg)}to{transform:rotate(28deg)}}"
               ".lids{animation:blink-eyes 3.7s infinite}@keyframes blink-eyes{0%%,95%%,to{transform:none}97%%{transform:scaleY(.1)}}"
               # Once: the sandbags are unseen until he brings them, and at the end the red lamp gives way to the tick.
               ".bags{animation:unseen %.1fs step-end}@keyframes unseen{from,to{opacity:0}}"
               ".busy{animation:lamp %.1fs step-end}@keyframes lamp{from,to{opacity:1}}.done{animation:tick .4s %.1fs ease-out backwards}@keyframes tick{from{opacity:0;transform:translateY(8px)}}"
               "</style>") % (
            "".join(frames for tracks in (*rounds.values(), *last.values(), *wash.values()) for frames, _ in tracks),
            "".join(".%s{animation:%s}" % (name, ",".join(
                use for parts in (rounds, last, wash) for _, use in parts.get(name, []))) for name in {**last, **wash}),
            second(final, 16.5), second(final, 39.4), second(final, 39.4))
        if rows:
            css += ("<style>.grime{animation:grime 1s step-end}@keyframes grime{from,to{opacity:1}}"
                    ".glint{animation:glint 1.1s %.1fs linear}@keyframes glint{to{transform:translateX(%dpx)}}</style>") % (second(before, SHINE), FRONT + 40)

    def part(name, x, y, body, extra=""):
        return '<g%s transform="translate(%d %d)%s">%s</g>' % (' class="%s"' % name if busy else "", x, y, extra, body)

    def layer(name, body, seen=True, extra=""):
        return '<g%s%s%s>%s</g>' % (' class="%s"' % name if busy else "", "" if seen else ' opacity="0"', extra, body)

    def sliding(x, y, half):
        return '<g transform="translate(%s %d)">%s<g transform="scale(-1 1)">%s</g></g>' % (x, y, half, half)

    limbs, steel = ' stroke-linecap="round"', "#a9bcc4"
    arm = layer("up", line("M3.5 -9.7v4.5", "#12302e", 3.2, limbs) + line("M3.5 -9.7v4.5", steel, 1.9, limbs), True, ' style="transform-origin:3.5px -9.7px;%s"' % HANGING)
    out = [css, '<g class="n">']
    if stairs > 0:
        out.append(layer("stairs", fill([(58.5, 2 - 3 * FLOOR, 6.5, 4.4)], YELLOW) + '<circle cx="61.7" cy="%d" r="15" fill="%s" fill-opacity=".45"/>' % (4 - 3 * FLOOR, YELLOW), False))
    if -top > 3 * FLOOR:
        out.append(layer("open", '<path d="M52 0h28v-21h-28z" fill="%s"/>' % DARK, False))
    out += ['<g transform="translate(%d 0)">%s</g>' % (x, layer("dust%d" % i, '<path d="M-26 0q-2 -6 5 -6q2 -6 9 -4q5 -6 11 -1q7 -4 10 2q8 -1 7 5q8 0 6 4z" fill="#d9cfb0"/>', False))
            for i, x in enumerate((WAIT1, WAIT2), 1)]
    out += [
        part("trolley", HOOK, rail, fill([(-8, -6, 16, 6)], CREAM)),
        '<clipPath id="behind"><path clip-rule="evenodd" d="M-300 %dh800V0h-800z%s"/></clipPath><g clip-path="url(#behind)">%s</g>' % (
            top - JIB, "".join("M%.1f %.1fh%.1fv%.1fh-%.1fz" % (left, y, width, height, width) for left, y, width, height in gaps),
            part("rope", HOOK, rail, fill([(-.8, 0, 1.6, 1)], CREAM), " scale(1 %d)" % (high - 40 - rail))),
        part("load", HOOK, high, line("M-35 0L0 -40L35 0", CREAM, 1.4) + fill([(-38, 0, 76, 5)], CREAM)),
        part("sign1", END1, deck, layer("turn1", works_sign(), True, ' style="transform-origin:0 -26px"')),
        part("sign2", END2, deck, layer("turn2", speed_sign(), True, ' style="transform-origin:0 -15.6px"')),
        '<g class="bags">%s</g>' % "".join(part("bag%d" % i, x, deck, bag()) for i, (x, _) in reversed(list(enumerate(BAGS, 1)))),
        part("robot", ROOF_DOOR, deck, layer("body", (layer("wipe", squeegee(rows), False) if rows else "") + '<g transform="scale(1.3)">%s</g>' % "".join([
            layer("wipe", limb("M-3.6 -9.8L-5.4 -6.4") + '<g transform="translate(-4.4 .2)">%s</g>' % bucket(), False) if rows else "",
            layer("walk", '<path class="leg" d="M0 -5.5V-.8" stroke="%s" stroke-width="2.4"%s style="transform-origin:0 -5.5px"/>' % (steel, limbs) * 2, False),
            layer("stand", line("M-1.9 -5V-.8M1.9 -5V-.8", steel, 2.4, limbs)),
            layer("down", arm + '<g transform="scale(-1 1)">%s</g>' % arm),
            vest(-5), head("eyes"),
            layer("wipe", '<rect x="-4.5" y="-15.8" width="9" height="5.2" rx=".8" fill="#c3cfcc"/>' + line("M-2.4 -14h4.8M-2.4 -12.4h4.8", "#5f757a", .8), False) + layer(
                "carry", line("M-6.7 -1V-18", CREAM, 1.3) + line("M-6.7 -17.4v-3.2", YELLOW, 2.6) + limb("M-3.7 -9.6L-6.6 -7.4M3.7 -9.6L4.7 -7")
                + '<g transform="translate(4.6 .2)">%s</g>' % bucket(), False) if rows else "",
            line("M0 -19.8v-2.6", steel, 1), '<circle cy="-23" r="1.6" fill="#58d68d"/>', layer("busy", '<circle cy="-23" r="1.6" fill="#ff6b4a"/>', False),
            layer("alarm", '<path d="M-1.5 -37h3l-.6 7h-1.8zM-1.3 -28.6h2.6v2.6h-2.6z" fill="#ff6b4a"/>', False),
            layer("done", '<circle cy="-30.4" r="4.6" fill="#2fae6b"/>' + line("M-2.2 -30.3l1.6 1.7l2.9 -3.4", "#fff", 1.4, limbs)),
        ]))),
        # The doors close in front of him: steel on the roof, glass below. The glass is only there while the door is in use.
        sliding(ROOF_DOOR + .5, top - 9, layer("shut", fill([(0, -22, 6.5, 22)], "#9db0b4") + fill([(5.8, -22, .7, 22)], DARK), True,
                                               ' transform="translate(-6.5 0) scale(0 1)"')),
        layer("open", sliding(DOOR, 0, layer("glass", fill([(0, -21, 14, 21)], LIGHT) + fill([(8, -21, 2, 21)], DARK), True, ' transform="translate(-14 0)"')), False)
        if -top > 3 * FLOOR else "",
        # What the operator says, between the jib and the signs.
        '<g transform="translate(%d %d)">%s</g>' % (MAST - 42, top - JIB - 3, layer("shout", bubble("HEADS UP", "#d6382d"), False) + layer("praise", bubble("NICE WORK", "#1f7f4d"), False)),
        "</g>",
    ]
    return "".join(out)


def bubble(words, color):
    """A speech bubble with an exclamation mark, its tip at the left edge of the cabin."""
    size = 17
    left = -(text_width("sans", words, size, .5) + 27)
    return "".join([
        '<path d="M%.1f -7H-10q4 0 4 4v9l9 7l-9 1.5q0 3.5 -4 3.5H%.1fq-4 0 -4 -4v-17q0 -4 4 -4z" fill="%s" stroke="%s" stroke-width="1.8" stroke-linejoin="round"/>' % (
            left, left, CREAM, color),
        text("sans", words, left + 5, 11.4, size, color, .5), '<path d="M-17.5 -1h3.2l-.6 8.2h-2zM-17.2 8.8h2.6v2.6h-2.6z" fill="%s"/>' % color,
    ])


def bag():
    """A sandbag for the foot of a road sign."""
    return ('<path d="M-7.5 1.5q-2.5 -6.5 2 -7h11q4.5 .5 2 7z" fill="#d8b26a" stroke="#5f4a26" stroke-width="1"/>'
            '<path d="M-5.5 -3h11" stroke="#8a6a35" stroke-width="1" stroke-dasharray="2 1.4"/>')


def works_sign():
    """The sign for road works, standing on y = 0, with what the works are about. The words are bold and fill the plate: GitHub shows the banner
    at 70% of its size, which leaves a letter seven pixels on a common screen, and thinner ones blur."""
    words = "".join(text("bold", word, 0, y, 13.2, "#1d2b22", .3, "middle") for word, y in (("TOKEN", -21.1), ("WORKS", -9.3)))
    return "".join([
        line("M-15 0V-7M15 0V-7", "#c8d3c6", 2.4),
        '<path d="M0 -53.8L12 -34.2H-12z" fill="%s" stroke="#d6382d" stroke-width="2.6" stroke-linejoin="round"/>' % YELLOW,
        # A robot with a shovel and his heap.
        '<g transform="translate(0 -12.7) scale(.96)"><path d="M-3.4 -36.4h3.4v3.2h-3.4zM2.4 -24.4q2.4 -4 5.2 0z" fill="#1d2b22"/>%s</g>' % line(
            "M-2 -32.6L-3.4 -28.6L-5 -24.8M-3.4 -28.6L-1.4 -24.8M-2 -32L1.4 -29.6M-1.6 -31L4 -26.4", "#1d2b22", 1.5),
        '<rect x="-25" y="-33" width="50" height="26" rx="1.8" fill="%s" stroke="#1d2b22" stroke-width="1.2"/><g transform="scale(.88 1)">%s</g>' % (YELLOW, words),
    ])


def speed_sign():
    return "".join([line("M0 0V-18", "#c8d3c6", 2.4), '<circle cy="-31.4" r="13" fill="#fffbea" stroke="#d6382d" stroke-width="3.8"/>',
                    text("bold", "30", 0, -26.5, 13.5, "#1d2b22", -.4, "middle")])


def weeks(f):
    """The dates beside the tower, newest first: [day, height of the tower then, middle of the text]. The last seven days have both their dates,
    which move apart when they would touch. After that a date comes only when there is room for a number above it, so short weeks go together."""
    out, day, week = [], f.last_day, datetime.timedelta(days=WEEK)
    while f.floors(day) > 1:
        y = -f.floors(day) * FLOOR
        if not out or y - out[-1][2] >= ROOM:
            out.append([day, y, y])
        elif day == f.last_day - week and y > out[0][1]:
            apart = max(0, 20 - (y - out[0][1])) / 2
            out[0][2] -= apart
            out.append([day, y, y + apart])
        day -= week
    return out


def site(f, x, ground, dates, number, label, highest):
    """The tower with its crane, and what the last seven days added to it. `dates` marks how high it was week by week and what came in between,
    `number` and `label` are the sizes of the texts, and `highest` is as far up as they may go."""
    rows, gaps = washed(f), []
    drawing, top = tower(f, rows)
    out = ['<g transform="translate(%d %d)">%s%s<g class="n">' % (x, ground, crane(top), drawing)]

    def beside(right, *lines):
        """Lines of text beside the tower, (font, value, y, size, color, spacing), with one gap for all of them in the rope of the crane."""
        width = max(text_width(font, value, size, spacing) for font, value, _, size, _, spacing in lines) + 6
        above, under = lines[0][2] - lines[0][3], lines[-1][2] + .3 * lines[-1][3]
        gaps.append((right + 3 - width, above, width, under - above))
        out.extend(text(font, value, right, y, size, color, spacing, "end") for font, value, y, size, color, spacing in lines)

    edge = -16
    if dates:
        edge, marks, week = -98, weeks(f), datetime.timedelta(days=WEEK)
        for (day, y, at), (earlier, _, below) in zip(marks, marks[1:] + [(datetime.date.min, 0, 0)]):
            # The rope hangs between the month and the day.
            out.append(line("M-7 %dh-9" % y, CREAM, 1.8) + text("mono", "%s %2d" % (day.strftime("%b"), day.day), -21, at + 6.5, 19, CREAM, -.4, "end"))
            # The last seven days have their number at the bracket, unless they finished no floor.
            if below - at >= ROOM and (day < f.last_day or f.floors(day) == f.floors(day - week)):
                beside(-21, ("bold", "+" + big(sum(count for date, count, _ in f.days if earlier < date <= day)), (at + below) / 2 + 6.5, 18, SAGE, -.2))
    if f.week:
        low = -((f.total - f.week) // f.size) * FLOOR
        middle = max(highest, min((top + low) / 2 + 6, -136))  # above the board
        out.append(line("M%d %dh-7V%dh7" % (edge + 7, top, max(low, top + 2)), ORANGE, 2.6))
        beside(edge - 14, ("bold", "+" + big(f.week), middle, number, CREAM, -.6), ("sans", "last 7 days", middle + label + 5, label, ORANGE, 0))
    out.append("</g>%s</g>" % signs(top, at_work(f), rows, gaps))
    return "".join(out)


def convoy(f, x, y, scale):
    """The tokens as a row of trucks with the wheels at `y`. The last one is still being loaded: the part of its drum that is not filled yet is
    in the dark. The number of trucks is rounded as in the legend."""
    trucks = round(f.tokens / f.load, 1)
    count = math.ceil(trucks)
    if not count:
        return ""

    def row(outline, color, extra=""):
        return '<path%s d="%s" fill="%s"/>' % (extra, "".join(moved(outline, i * TRUCK) for i in range(count)), color)

    out = ['<clipPath id="drums">%s</clipPath><g transform="translate(%d %d) scale(%s)"><g class="convoy">' % (row(BARREL, "#000"), x, y, scale)]
    out += [row(*part) for part in PARTS]
    out.append(row(BARREL, "url(#mixer)") + '<g clip-path="url(#drums)">' + row(STRIPES, "#d9824a", ' class="drum"'))
    if count > trucks:
        out.append('<path id="empty" d="M0 -60h64V%.1fH0z" fill="%s" fill-opacity=".72"/>' % (-19 - 31 * (trucks - count + 1), DARK))
    out.append('</g><path d="M%d -22l62 -6v26l-62 -12z" fill="url(#beam)"/></g></g>' % ((count - 1) * TRUCK + 90))
    return "".join(out)


def board(f, x, ground, scale):
    """The yellow board every Polish building site has, here with the best day."""
    if not f.peak:
        return ""
    return "".join([
        '<g transform="translate(%d %d) scale(%s)">' % (x, ground, scale),
        line("M26 -26V0M138 -26V0", "#8a7a55", 4.5),
        '<rect y="-100" width="164" height="78" rx="5" fill="%s"/><rect x="5" y="-95" width="154" height="68" rx="2" fill="none" stroke="#1d2b22" stroke-width="1.6"/>' % YELLOW,
        text("bold", format(f.peak, ","), 82, -59, 36, "#1d2b22", 0, "middle"),
        text("sans", "best day, " + short(f.peak_day), 82, -37, 17.5, "#1d2b22", 0, "middle"),
        "</g>",
    ])


def heading(x, y, size):
    return "".join([
        '<circle cx="%d" cy="%d" r="5" fill="%s"/>' % (x + 4, y - 7, ORANGE),
        text("mono", "MACIEKOD · POLAND", x + 18, y, 20, SAGE, 3),
        text("bold", "Maciej Drążkowski", x - 2, y + 4 + size, size, CREAM, -1.6),
    ])


def caption(x, top, middle):
    """What the owner does. A picture without motion has two lines, the first at `top`; with motion both texts share one larger line at
    `middle`, and letter by letter the first turns into the second and back."""
    out = []
    for name, value, y, color in (("job", "Construction entrepreneur", top, ORANGE), ("work", "Open-source design and build", top + 37, CREAM)):
        out.append('<g class="%s" style="--line:translate(%.1fpx,%.1fpx) scale(%.4f)">%s</g>' % (
            name, x - x * LARGER, middle - y * LARGER, LARGER, text("sans", value, x, y, 28, color, wave=WAVE)))
    return "".join(out)


def wide(f):
    width, height, ground = 1200, 520, 444
    body = [
        sky(width, ground, 936 + FRONT // 2, ((20, 8, 1180, 30), (740, 30, 1180, 118), (930, 118, 1180, 230)), range(830, 936)),
        site(f, 936, ground, True, 46, 20, -ground),
        '<rect y="%d" width="%d" height="%d" fill="#0c2422"/><rect y="%d" width="%d" height="3" fill="%s"/>' % (ground, width, height - ground, ground, width, CREAM),
        line("M-10 %dH%d" % (ground + 17, width), SAGE, 2, ' stroke-opacity=".45" stroke-dasharray="26 18"'),
        convoy(f, 56, ground + 3, 1),
        board(f, 664, ground, 1),
        text("sans", truck_legend(f), 56, ground + 53, 20, SAGE),
        text("sans", tower_legend(f), width - 40, ground + 53, 20, SAGE, 0, "end"),
        text("sans", updated(f), width / 2, ground + 53, 17, SAGE, 0, "middle"),
        heading(56, 56, 66),
        caption(56, 170, 186),
    ]
    x = 56
    for value, label in ((big(f.total), "all-time contributions"), (big(f.tokens), "AI tokens used"), ("#%d" % f.rank, "of %s on Tokscale" % format(f.users, ","))):
        if x > 56:
            body.append(line("M%.0f 256V322" % (x - 21), SAGE, 1.2, ' stroke-opacity=".4"'))
        body.append(text("bold", value, x, 293, 50, CREAM, -0.9) + text("sans", label, x, 321, 20, SAGE))
        x += max(text_width("bold", value, 50, -0.9), text_width("sans", label, 20)) + 42
    return svg(f, width, height, 936 + FRONT // 2, ground, body)


def phone(f):
    """The same scene with fewer and larger texts: a phone shows it at about half its size."""
    width, height, ground, road = 600, 800, 640, 76
    body = [
        sky(width, ground, 340 + FRONT // 2, ((16, 8, 584, 26), (250, 206, 584, 330)), ()),
        site(f, 340, ground, False, 40, 22, 404 - ground),  # below the number of tokens
        '<rect y="%d" width="%d" height="%d" fill="#234641"/><rect y="%d" width="%d" height="%d" fill="#0c2422"/><rect y="%d" width="%d" height="3" fill="%s"/>' % (
            ground, width, road, ground + road, width, height - ground - road, ground, width, CREAM),
        board(f, 32, ground, 1.12),
        convoy(f, 32, ground + road - 9, .9),
        text("sans", truck_legend(f), 36, ground + road + 34, 22, SAGE),
        text("sans", tower_legend(f), 36, ground + road + 64, 22, SAGE),
        text("sans", updated(f), width - 36, ground + road + 64, 19, SAGE, 0, "end"),
        heading(36, 50, 62),
        caption(36, 160, 178),
    ]
    for i, (value, label) in enumerate(((big(f.total), "contributions"), (big(f.tokens), "AI tokens"), ("#%d" % f.rank, "on Tokscale"))):
        body.append(text("bold", value, 36, 268 + i * 86, 50, CREAM, -0.9) + text("sans", label, 36, 296 + i * 86, 22, SAGE))
    return svg(f, width, height, 340 + FRONT // 2, ground, body)


def svg(f, width, height, glow, ground, body):
    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-labelledby="title desc">' % (width, height, width, height),
        '<title id="title">Maciej Drążkowski (Maciekod), construction entrepreneur, open-source design and build</title>',
        '<desc id="desc">A tower under construction, %s: %s GitHub contributions in total, %s in the last 7 days, best day %s with %s. '
        'Concrete trucks, %s: %s AI tokens, rank %d of %s on Tokscale, %s. '
        '%sTwo road signs, token works and a speed limit of 30, fall off the roof five times. A robot sets them up again, the last time with sandbags, and they stay.</desc>' % (
            tower_legend(f), format(f.total, ","), format(f.week, ","), short(f.peak_day), format(f.peak, ","),
            truck_legend(f), big(f.tokens), f.rank, format(f.users, ","), updated(f),
            "After a quiet week a robot washes the windows of the newest floors. " if washed(f) else ""),
        style(),
        defs(width, height, glow, ground),
        '<g clip-path="url(#c)">',
        *body,
        "</g></svg>",
    ]) + "\n"


def defs(width, height, glow, ground):
    def gradient(name, stops, direction='x2="0" y2="1"'):
        return '<linearGradient id="%s" x1="0" y1="0" %s>%s</linearGradient>' % (
            name, direction, "".join('<stop offset="%s" stop-color="%s" stop-opacity="%s"/>' % stop for stop in stops))
    return "".join([
        "<defs>",
        gradient("sky", (("0", "#0a1f22", 1), (".55", "#123634", 1), (".85", "#2a5a50", 1), ("1", "#2a5a50", 1)),
                 'gradientUnits="userSpaceOnUse" x2="0" y2="%d"' % height),
        '<radialGradient id="glow" gradientUnits="userSpaceOnUse" cx="%d" cy="%d" r="%d"><stop offset="0" stop-color="%s" stop-opacity=".3"/><stop offset="1" stop-color="%s" stop-opacity="0"/></radialGradient>' % (
            glow, ground, GLOW, ORANGE, ORANGE),
        gradient("wall", (("0", "#4a7d74", 1), ("1", "#35635b", 1)), 'x2="1" y2="0"'),
        gradient("new", (("0", "#c98a5b", 1), ("1", "#a56b43", 1)), 'x2="1" y2="0"'),
        gradient("cab", (("0", "#f3b683", 1), ("1", "#d9824a", 1))),
        gradient("mixer", (("0", "#fffbea", 1), ("1", "#b9b29b", 1))),
        gradient("beam", (("0", LIGHT, .55), ("1", LIGHT, 0)), 'x2="1" y2="0"'),
        '<clipPath id="c"><rect width="%d" height="%d" rx="24"/></clipPath>' % (width, height),
        "</defs>",
    ])


def style():
    change = ".job path{animation:leave %ds linear infinite backwards}.work path{animation:enter %ds linear infinite backwards}" % (CYCLE, CYCLE)
    return (
        "<style>"
        ".grow,.stay{animation:grow " + "%ss %ss " % GROW[::-1] + SOFT + " backwards}.stay{animation-name:stay}"
        ".n{animation:show 1s " + "%ss" % (START - 1) + " ease-in-out backwards}"
        ".convoy{animation:arrive 3.6s .4s cubic-bezier(.35,.1,.25,1) backwards}"
        ".drum{animation:turn 2.6s linear infinite}"
        ".beacon{animation:blink 2.4s ease-in-out infinite}"
        ".t1{animation:blink 7s ease-in-out infinite}.t2{animation:blink 9s 3s ease-in-out infinite}"
        "@keyframes show{from{opacity:0}}@keyframes arrive{from{transform:translateX(-800px)}}"
        "@keyframes turn{to{transform:translateX(20px)}}@keyframes blink{50%{opacity:.25}}"
        "@keyframes leave{0%,33.3%{opacity:1}35.8%,85%{opacity:0}87.5%,to{opacity:1}}"
        "@keyframes enter{0%,35%{opacity:0}37.5%,83.3%{opacity:1}85.8%,to{opacity:0}}"
        "@media(prefers-reduced-motion:no-preference){.job,.work{transform:var(--line)}" + change + "}"
        "@media(prefers-reduced-motion:reduce){*{animation:none!important}}"
        "</style>"
    )


def main(argv):
    folder = argv[1]
    today = datetime.datetime.now(datetime.timezone.utc).date()
    # Everything is read before a file is opened: when a source fails, the last good banner stays.
    f = facts(fetch_contributions(today.year), *fetch_tokscale(), today)
    for name, draw in (("profile-header.svg", wide), ("profile-header-phone.svg", phone)):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as out:
            out.write(draw(f))


if __name__ == "__main__":
    main(sys.argv)
