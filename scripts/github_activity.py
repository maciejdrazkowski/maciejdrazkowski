#!/usr/bin/env python3
"""Render a 30-day GitHub contributions line chart as SVG (stdlib only)."""
import datetime
import json
import os
import sys
import urllib.request

USER = "maciejdrazkowski"
DAYS = 30
WIDTH, HEIGHT = 900, 255
LEFT, RIGHT, TOP, BOTTOM = 48, 24, 24, 40
FONT = "Figtree, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
QUERY = (
    "query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){"
    "contributionsCollection(from:$from,to:$to){contributionCalendar{"
    "weeks{contributionDays{date contributionCount}}}}}}"
)


def window(today):
    start = today - datetime.timedelta(days=DAYS - 1)
    return start, today


def fetch(today, token):
    start, end = window(today)
    variables = {
        "login": USER,
        "from": start.isoformat() + "T00:00:00Z",
        "to": end.isoformat() + "T23:59:59Z",
    }
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": "bearer " + token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def extract_days(payload, today):
    start, end = window(today)
    weeks = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    counts = {}
    for week in weeks:
        for day in week["contributionDays"]:
            counts[datetime.date.fromisoformat(day["date"])] = day["contributionCount"]
    series = []
    for i in range(DAYS):
        d = start + datetime.timedelta(days=i)
        series.append((d, counts.get(d, 0)))
    return series


def y_ticks(maximum):
    """Integer ticks from 0, about 4 intervals."""
    step = max(1, -(-maximum // 4))
    magnitude = 10 ** (len(str(step)) - 1)
    for mult in (1, 2, 5, 10):
        if step <= mult * magnitude:
            step = mult * magnitude
            break
    top = -(-max(maximum, 1) // step) * step
    return list(range(0, top + 1, step))


def render(payload, today):
    series = extract_days(payload, today)
    ticks = y_ticks(max(c for _, c in series))
    ymax = ticks[-1]
    pw, ph = WIDTH - LEFT - RIGHT, HEIGHT - TOP - BOTTOM

    def x(i):
        return LEFT + pw * i / (DAYS - 1)

    def y(v):
        return TOP + ph * (1 - v / ymax)

    pts = [(x(i), y(c)) for i, (_, c) in enumerate(series)]
    line = " ".join("%.2f,%.2f" % p for p in pts)
    base = TOP + ph
    area = "%.2f,%.2f %s %.2f,%.2f" % (pts[0][0], base, line, pts[-1][0], base)
    total = sum(c for _, c in series)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg width="%d" height="%d" viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg" '
        'role="img" aria-label="GitHub contributions over the last %d days: %d in total">'
        % (WIDTH, HEIGHT, WIDTH, HEIGHT, DAYS, total),
        '  <rect width="%d" height="%d" rx="12" fill="#102b2c"/>' % (WIDTH, HEIGHT),
    ]
    for t in ticks:
        out.append('  <line x1="%d" y1="%.2f" x2="%d" y2="%.2f" stroke="#e8e5d8" stroke-opacity="0.15"/>'
                   % (LEFT, y(t), WIDTH - RIGHT, y(t)))
        out.append('  <text x="%d" y="%.2f" fill="#e8e5d8" font-size="11" text-anchor="end" font-family="%s">%d</text>'
                   % (LEFT - 8, y(t) + 4, FONT, t))
    out.append('  <line x1="%d" y1="%.2f" x2="%d" y2="%.2f" stroke="#e8e5d8"/>' % (LEFT, TOP, LEFT, base))
    out.append('  <line x1="%d" y1="%.2f" x2="%d" y2="%.2f" stroke="#e8e5d8"/>' % (LEFT, base, WIDTH - RIGHT, base))
    out.append('  <polygon points="%s" fill="#5c9790" fill-opacity="0.5"/>' % area)
    out.append('  <polyline points="%s" fill="none" stroke="#e7a36f" stroke-width="2"/>' % line)
    for px, py in pts:
        out.append('  <circle cx="%.2f" cy="%.2f" r="3" fill="#f8eee0"/>' % (px, py))
    for i in range(DAYS - 1, -1, -4):
        d = series[i][0]
        out.append('  <text x="%.2f" y="%d" fill="#e8e5d8" font-size="11" text-anchor="middle" font-family="%s">%s</text>'
                   % (x(i), HEIGHT - 16, FONT, d.strftime("%b ") + str(d.day)))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv):
    out_path = argv[1] if len(argv) > 1 else "assets/github-activity.svg"
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN is not set", file=sys.stderr)
        return 1
    today = datetime.datetime.now(datetime.timezone.utc).date()
    payload = fetch(today, token)
    svg = render(payload, today)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
