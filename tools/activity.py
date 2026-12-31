"""Render the rolling profile calendar and its public-only counterpart."""

import json
import sys
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

HANDLE = "chengjl111"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
ARCHIVE_START = date(2025, 12, 28)
ARCHIVE_END = date(2026, 12, 29)
GITHUB = f"https://github.com/users/{HANDLE}/contributions"
MIRROR = f"https://github-contributions-api.jogruber.de/v4/{HANDLE}?y=last"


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
    if (last - first).days + 1 != len(days) or last != today:
        raise ValueError("Unexpected date range")
    if any(type(v) is not int or v not in range(5) for v in days.values()):
        raise ValueError("Invalid activity level")


def archived_days(path):
    """The published snapshot stores one intensity per day in chronological order."""
    root = ET.parse(path).getroot()
    expected = f"Activity snapshot · {ARCHIVE_START}  /  {ARCHIVE_END}"
    if root.findtext("{*}title") != expected:
        raise ValueError("Unrecognized snapshot dates")
    levels = [int(node.attrib["data-level"]) for node in root.findall(".//{*}rect[@data-level]")]
    if len(levels) != (ARCHIVE_END - ARCHIVE_START).days + 1 or any(n not in range(5) for n in levels):
        raise ValueError("Invalid snapshot levels")
    return {ARCHIVE_START + timedelta(days=i): n for i, n in enumerate(levels)}


def rolling_days(public, archive):
    # GitHub defines the visible date range. Historical levels age out naturally.
    return {day: archive.get(day, level) if day <= ARCHIVE_END else level
            for day, level in public.items()}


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


def route(cells, weeks):
    """Optimize entry rows at column boundaries so the snake never backtracks."""
    sparse = sum(bool(level) for level in cells.values()) < weeks
    states = {y: (0, []) for y in range(7)}
    for x in range(weeks):
        rows = [y for y in range(7) if cells.get((x, y), 0)]
        # Sparse weeks add bends to the route, never extra contributions.
        if sparse and not rows and x % 5 == 3:
            rows = [(1, 5, 2, 4, 0, 3, 6, 2)[(x // 5) % 8]]
        nxt = {}
        for start, (score, steps) in states.items():
            for end in range(7):
                top, bottom = sorted((start, end))
                if any(y < top or y > bottom for y in rows):
                    continue
                cost = score + abs(start - end)
                if end not in nxt or cost < nxt[end][0]:
                    step = 1 if start <= end else -1
                    nxt[end] = cost, steps + [(x, y) for y in range(start, end + step, step)]
        states = nxt
    return min(states.values())[1]


def render(days, *, with_archive=False):
    """Draw a script-free animation. With motion disabled the exact heatmap remains."""
    first, last = min(days), max(days)
    origin = first - timedelta(days=(first.weekday() + 1) % 7)
    cells = {divmod((d - origin).days, 7): days[d] for d in sorted(days)}
    weeks = max(cells)[0] + 1
    title = "Activity" if with_archive else "Public contributions"
    note = "Snapshot through Dec 29, 2026 · Public since Dec 30" if with_archive else ""
    desc = "Daily contribution levels. The moving snake collects active days."
    if note:
        desc = note + ". " + desc
    dates = f"{first.isoformat()}  /  {last.isoformat()}"
    width = weeks * 20 + 44
    height = 226
    left, top = 24, 59
    trail = route(cells, weeks)
    if len(set(trail)) != len(trail) or any(p not in trail for p, v in cells.items() if v):
        raise ValueError("Invalid route")
    start, finish = trail[0][1], trail[-1][1]
    trail = [(-1, start)] + trail + [(weeks, finish)]
    hit = {p: i for i, p in enumerate(trail) if cells.get(p)}
    seconds = max(9.0, len(trail) * .096 + 3.1)
    # Keep a small window at the end of each loop for the grid to reappear.
    gap = 85 / (len(trail) + 8)
    duration = f"{seconds:.3f}s"
    initial = min(len(trail) // 4, 14)
    css = [
        '.panel{fill:#101924;stroke:#29384b}.title{fill:#eef6ff}.date{fill:#aebcd1}',
        '.base{fill:#25354a}.l1{fill:#565caa}.l2{fill:#898cec}.l3{fill:#52bdf3}.l4{fill:#62edd0}',
        '.snake,.progress{display:none}.pulse{stroke:#67ead0}',
        '@media(prefers-color-scheme:light){.panel{fill:#f7f9fc;stroke:#d9e1eb}',
        '.title{fill:#192330}.date{fill:#526078}.pulse{stroke:#087b71}',
        '.base{fill:#e3eaf2}.l1{fill:#acaeed}.l2{fill:#7d81e2}.l3{fill:#258cca}.l4{fill:#008c78}}',
        '.note{fill:#aebcd1}@media(prefers-color-scheme:light){.note{fill:#526078}}',
        '@media(max-width:520px){.title{font-size:33px}.date{font-size:27px}.note{font-size:18px}}',
    ]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">',
        f'<title>{title} · {dates}</title>',
        f'<desc>{desc}</desc>',
        f'<defs><clipPath id="grid"><rect x="{left-2}" y="{top-2}" width="{weeks*20}" height="140"/></clipPath></defs>',
        f'<rect class="panel" x="1" y="1" width="{width-2}" height="{height-2}" rx="16" stroke-width="1.7"/>',
        '<path d="M24 33h8l6-12 8 23 6-12h9" stroke-width="3" fill="none" class="pulse" stroke-linejoin="round"/>',
        f'<text x="74" y="41" class="title" font-family="Segoe UI,Arial,sans-serif" font-size="24" font-weight="600">{title}</text>',
        f'<text x="{width-24}" y="40" class="date" text-anchor="end" font-family="Consolas,monospace" font-size="19">{dates}</text>',
    ]
    if note:
        out.append(f'<text x="220" y="40" class="note" font-family="Segoe UI,Arial,sans-serif" font-size="18">{note}</text>')
    motion = []
    for (x, y), level in cells.items():
        px, py = left + x * 20, top + y * 20
        shape = f'x="{px}" y="{py}" width="16" height="16" rx="3.2"'
        out.append(f'<rect {shape} class="base" data-level="{level}"/>')
        if level:
            n = hit[(x, y)]
            out.append(f'<rect {shape} class="food l{level} day{n}"/>')
            at = n * gap
            motion.append(f'@keyframes eat{n}{{0%,{at:.4f}%{{opacity:1}}{at+.05:.4f}%,91%{{opacity:0}}97%,100%{{opacity:1}}}}')
            motion.append(f'.day{n}{{animation:eat{n} {duration} linear infinite;animation-delay:var(--start)}}')
    if hit:
        css.append('@media(prefers-reduced-motion:no-preference){')
        css.append(f'svg{{--start:{-initial*gap*seconds/100:.5f}s}}.snake,.progress{{display:inline}}')
        css.extend(motion)
        css.append('@keyframes travel{')
        for i, (x, y) in enumerate(trail):
            css.append(f'{i*gap:.4f}%{{transform:translate({20*x}px,{20*y}px)}}')
        css.append(f'100%{{transform:translate({20*weeks}px,{20*finish}px)}}}}')
        css.append('@keyframes eyes{')
        prior = None
        for i, (x, y) in enumerate(trail[:-1]):
            nx, ny = trail[i+1]
            angle = {(1, 0): 0, (0, 1): 90, (0, -1): -90}[nx-x, ny-y]
            if angle != prior:
                css.append(f'{i*gap:.4f}%{{transform:rotate({angle}deg)}}')
                prior = angle
        css.append('100%{transform:rotate(0deg)}}')
        css.append(f'.face{{animation:eyes {duration} steps(1,end) infinite;animation-delay:var(--start)}}')
        out.append(f'<g clip-path="url(#grid)" class="snake"><g transform="translate({left+8} {top+8})">')
        tones = ['#5323b8','#6932d2','#7b42e4','#9151ed','#a464f2','#ae73fa','#bc87ff','#cda6ff']
        for j in reversed(range(len(tones))):
            delay = (j-initial)*gap*seconds/100
            css.append(f'.s{j}{{animation:travel {duration} linear {delay:.5f}s infinite}}')
            size = [19,18.5,18,17.5,17,15.5,14,12.5][j]
            out.append(f'<g class="s{j}"><rect x="{-size/2}" y="{-size/2}" width="{size}" height="{size}" rx="5" fill="{tones[j]}"/>')
            if j == 0:
                out.append('<g class="face"><circle cx="3.6" cy="-4" r="2.25" fill="white"/><circle cx="3.6" cy="4" r="2.25" fill="white"/></g>')
            out.append('</g>')
        out.append('</g></g>')
        # The lower strip fills in order of collection. Width represents progress through the animation.
        out.append(f'<rect x="{left}" y="207" width="{width-left*2}" height="5" rx="2.5" class="base progress"/>')
        out.append(f'<g class="progress" transform="translate({left} 207)"><g class="meter">')
        ordered = sorted(hit, key=hit.get)
        unit = (width-2*left) / len(hit)
        for index, pos in enumerate(ordered):
            out.append(f'<rect x="{index*unit:.3f}" y="0" width="{unit+.13:.3f}" height="5" class="l{cells[pos]}"/>')
        out.append('</g></g>')
        css.append('@keyframes collect{0%{transform:scaleX(0)}')
        for index,pos in enumerate(ordered):
            css.append(f'{hit[pos]*gap:.4f}%{{transform:scaleX({(index+1)/len(hit):.5f})}}')
        css.append('91%{transform:scaleX(1)}97%,100%{transform:scaleX(0)}}')
        css.append(f'.meter{{animation:collect {duration} steps(1,end) infinite;animation-delay:var(--start)}}}}')
    css.append('svg:target .snake,svg:target .progress{display:none}svg:target .food{opacity:1!important;animation:none!important}')
    out[0] = out[0].replace('<svg ', '<svg id="still" ')
    out.insert(3, '<style>' + ''.join(css) + '</style>')
    out.append('</svg>')
    result = '\n'.join(out) + '\n'
    ET.fromstring(result)
    return result



def main():
    public = public_days()
    use_archive = min(public) <= ARCHIVE_END
    archive = archived_days(ASSETS / "snapshot.svg") if use_archive else {}
    rolling = rolling_days(public, archive)
    # Validate both SVGs before touching disk. The workflow commits them together.
    results = {
        "activity.svg": render(rolling, with_archive=use_archive),
        "public.svg": render(public),
    }
    print(f"GitHub calendar: {min(public)} through {max(public)} ({len(public)} days)")
    for name, result in results.items():
        path = ASSETS / name
        if path.exists() and path.read_text(encoding="utf-8") == result:
            print(f"Unchanged: {name}")
            continue
        temp = path.with_suffix(".tmp")
        temp.write_text(result, encoding="utf-8", newline="\n")
        temp.replace(path)
        print(f"Updated: {name}")


if __name__ == "__main__":
    main()

