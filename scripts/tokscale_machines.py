#!/usr/bin/env python3
"""Render a per-machine tokscale card as SVG (stdlib only)."""
import datetime
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape, quoteattr

USER = "maciejdrazkowski"
API = "https://tokscale.ai/api/users/%s/devices" % USER
WIDTH = 600
FONT = "Figtree, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
HERE = os.path.dirname(os.path.abspath(__file__))


def load_labels(path=None):
    with open(path or os.path.join(HERE, "devices.json"), encoding="utf-8") as f:
        return json.load(f)


def fetch():
    req = urllib.request.Request(API, headers={"User-Agent": "profile-cards"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fmt_tokens(n):
    for div, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            return "%.1f%s" % (n / div, suffix)
    return str(int(n))


def fmt_cost(c):
    for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if c >= div:
            return "$%.1f%s" % (c / div, suffix)
    return "$%.2f" % c


def fmt_date(iso):
    d = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(datetime.timezone.utc)
    return d.strftime("%b ") + str(d.day) + d.strftime(", %Y")


def ordered(devices, labels):
    keys = list(labels)
    known = sorted((d for d in devices if d["deviceKey"] in labels), key=lambda d: keys.index(d["deviceKey"]))
    rest = [d for d in devices if d["deviceKey"] not in labels]
    return [(labels[d["deviceKey"]], d) for d in known] + [
        (d.get("customName") or d.get("displayName") or d["deviceKey"], d) for d in rest
    ]


def render(payload, labels):
    rows = ordered(payload["devices"], labels)
    head, row_h = 60, 62
    height = head + row_h * len(rows) + 14
    t = lambda x, y, fill, size, text, extra="": (
        '  <text x="%d" y="%d" fill="%s" font-size="%s"%s font-family="%s">%s</text>'
        % (x, y, fill, size, extra, FONT, escape(text))
    )
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg width="%d" height="%d" viewBox="0 0 %d %d" fill="none" xmlns="http://www.w3.org/2000/svg" '
        'role="img" aria-label=%s>' % (WIDTH, height, WIDTH, height,
                                       quoteattr("Tokscale usage per machine for @" + USER)),
        "  <defs><style>text{font-variant-numeric:tabular-nums}</style></defs>",
        '  <rect width="%d" height="%d" rx="12" fill="#131822"/>' % (WIDTH, height),
        '  <rect x="0.5" y="0.5" width="%d" height="%d" rx="11.5" fill="none" stroke="rgba(255,255,255,0.16)"/>'
        % (WIDTH - 1, height - 1),
        t(26, 28, "#F4F7FB", 16, "Usage per machine", ' font-weight="600"'),
        t(26, 45, "#A8B3C5", 11, "@" + USER),
        t(574, 28, "#A8B3C5", 11, "Tokscale", ' font-weight="600" text-anchor="end"'),
    ]
    for i, (label, d) in enumerate(rows):
        y0 = head + row_h * i
        out.append('  <line x1="26" y1="%d" x2="574" y2="%d" stroke="rgba(255,255,255,0.09)"/>' % (y0, y0))
        out.append(t(26, y0 + 24, "#F4F7FB", 14, label, ' font-weight="600"'))
        out.append(t(26, y0 + 46, "#A8B3C5", 10, "Last sync " + fmt_date(d["lastSubmittedAt"]) + " (UTC)"))
        out.append(t(350, y0 + 22, "#A8B3C5", 10, "Tokens", ' font-weight="600"'))
        out.append(t(350, y0 + 46, "#2dc5c5", 22, fmt_tokens(d["totalTokens"]), ' font-weight="600"'))
        out.append(t(474, y0 + 22, "#A8B3C5", 10, "Cost", ' font-weight="600"'))
        out.append(t(474, y0 + 46, "#3FB950", 17, fmt_cost(d["totalCost"]), ' font-weight="600"'))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv):
    out_path = argv[1] if len(argv) > 1 else "assets/tokscale-machines.svg"
    svg = render(fetch(), load_labels())
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
