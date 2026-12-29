"""Render the visitor-visible GitHub contribution calendar. Python 3.10+, standard library only."""

import json
import sys
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

HANDLE = "chengjl111"
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "public.svg"
GITHUB = f"https://github.com/users/{HANDLE}/contributions"
MIRROR = f"https://github-contributions-api.jogruber.de/v4/{HANDLE}?y=last"
PALETTE = ("#223143", "#555993", "#7d8cdb", "#56b6e5", "#67ead0")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "td" and "data-date" in a and "data-level" in a:
            day = date.fromisoformat(a["data-date"])
            if day in self.days:
                raise ValueError("Duplicate date")
            self.days[day] = int(a["data-level"])


def fetch(url):
    # No tokens, cookies or private APIs. Both requests use a public username.
    request = Request(url, headers={"User-Agent": "chengjl111-profile-calendar/1.0"})
    with urlopen(request, timeout=22) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("Expected HTTPS")
        return response.read(2_000_000).decode("utf-8")


def validate(days, today):
    if not 365 <= len(days) <= 373:
        raise ValueError("Incomplete calendar")
    first, last = min(days), max(days)
    if (last - first).days + 1 != len(days) or abs((today - last).days) > 1:
        raise ValueError("Unexpected date range")
    if any(type(v) is not int or v not in range(5) for v in days.values()):
        raise ValueError("Invalid activity level")


def public_days():
    # The GitHub page is authoritative. Never allow mirror-only data to add cells.
    parser = Calendar()
    parser.feed(fetch(GITHUB))
    parser.close()
    days = parser.days
    today = datetime.now(timezone.utc).date()
    validate(days, today)
    try:
        rows = json.loads(fetch(MIRROR))["contributions"]
        comparison = {date.fromisoformat(r["date"]): r["level"] for r in rows}
        validate(comparison, today)
        if comparison == days:
            print("The public contributions API matches GitHub.")
            return comparison
        print("Mirror differs. Keeping GitHub's public levels.", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Optional mirror unavailable ({type(error).__name__}). Using GitHub.", file=sys.stderr)
    return days


def render(days, *, snapshot=False):
    first, last = min(days), max(days)
    origin = first - timedelta(days=(first.weekday() + 1) % 7)
    columns = (last - origin).days // 7 + 1
    step = 1058 / columns
    has_data = any(days.values())
    height = 312 if has_data else 86
    title = "Activity snapshot" if snapshot else "Public contributions"
    dates = f"{first.isoformat()}  /  {last.isoformat()}"
    font = "ui-monospace, SFMono-Regular, Consolas, Liberation Mono, monospace"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}" viewBox="0 0 1200 {height}" role="img">',
        f'<title>{title} · {dates}</title>',
        '<style>@media(prefers-color-scheme:light){[fill="#101924"]{fill:#f6f8fb}'
        '[stroke="#29384b"]{stroke:#d9e1eb}text{fill:#42526a}.title{fill:#192330}'
        '[fill="#223143"]{fill:#e1e7ef}[fill="#555993"]{fill:#b4b9ed}'
        '[fill="#56b6e5"]{fill:#318bc3}[fill="#67ead0"]{fill:#008c78}'
        'path{stroke:#087b71}}</style>',
        '<style>@media(max-width:560px){.title{font-size:34px}.range{font-size:29px}'
        '.month{font-size:27px}.caption{font-size:27px}.weekday{font-size:25px}}</style>' if has_data else '',
        f'<rect x="1" y="1" width="1198" height="{height-2}" rx="19" fill="#101924" stroke="#29384b" stroke-width="2"/>',
        f'<g font-family="{font}" font-size="21" fill="#AAB4D1">',
    ]

    def text(x, y, value, color="#AAB4D1", size=19, more=""):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" {more}>{value}</text>')

    accent = "#b9a5fc" if snapshot else "#71e3cf"
    out.append(f'<path d="M32 44h9l5-13 8 24 6-15 4 4h10" fill="none" stroke="{accent}" stroke-width="3"/>')
    text(91, 51, title, "#EDF3FB", 24, 'class="title" font-weight="bold"')
    text(1164, 50, dates, "#ACB6D4", 20, 'class="range" text-anchor="end"')
    if not has_data:
        text(460, 50, "No public activity in this period", "#AEB9D6", 19)
    else:
        for i, name in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
            text(32, 126 + i * 20, name, more='class="weekday"')
        prev = -4
        for day in sorted(days):
            col, row = divmod((day - origin).days, 7)
            x = 104 + col * step
            if day.day == 1 and col >= prev + 3 and col < columns - 1:
                text(round(x), 92, MONTHS[day.month-1], more='class="month"')
                prev = col
            color = PALETTE[days[day]]
            out.append(f'<rect x="{x:.2f}" y="{111+row*20}" width="{step-4:.2f}" height="16" rx="3" fill="{color}"/>')
        text(32, 284, "Static snapshot  /  Daily intensity" if snapshot else "GitHub  /  Public calendar",
             more='class="caption"')
        text(938, 284, "Less")
        for i, color in enumerate(PALETTE):
            out.append(f'<rect x="{1001+21*i}" y="269" width="16" height="16" rx="3" fill="{color}"/>')
        text(1115, 284, "More")
    out.append("</g></svg>")
    result = "\n".join(out) + "\n"
    ET.fromstring(result)
    return result


def main():
    result = render(public_days())
    if OUTPUT.exists() and OUTPUT.read_text(encoding="utf-8") == result:
        print("No change.")
        return
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(result, encoding="utf-8", newline="\n")
    temp.replace(OUTPUT)
    print("Updated assets/public.svg")


if __name__ == "__main__":
    main()

