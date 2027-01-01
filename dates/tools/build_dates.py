#!/usr/bin/env python3
"""Writes the "Dates ahead" part of each systems page from the text files in dates/.

    python3 dates/tools/build_dates.py                 update the pages in systems/ in this folder
    python3 dates/tools/build_dates.py some/systems    update that copy instead (the publish step does this)
    python3 dates/tools/build_dates.py --check         only check the files

Needs only Python. One mistake in one file stops it and names the file, so a broken list never goes live.
"""
import html
import re
import sys
from datetime import date
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent
ROOT = FOLDER.parent
PAGES = ROOT / "systems"
sys.path.insert(0, str(ROOT / "policies" / "tools"))
from build import Mistake, long_date, today  # noqa: E402 - the policy list's own build.py

FIELDS = ["Name", "Date", "Shown as", "Systems", "Source", "When it passes"]
NEEDED = ["Name", "Date", "Systems", "Source"]
PLACE = r'(<div data-built="dates">).*?(</div><!-- end of dates -->)'
NONE = "<p>No dates are listed right now.</p>"


def pages_in(index):
    """{system name: page}, read from the list of all systems on the overview page."""
    return {html.unescape(n): f for f, n in re.findall(r'<li data-id="[^"]+"><a href="([^"]+)"[^>]*>([^<]+)</a>', index)}


def parse(text, name, pages):
    """One file: "Field: value" lines, an empty line, then the words for every page. "For System name: ..." adds words for one page."""
    head, _, body = text.replace("\r\n", "\n").lstrip("\ufeff\n").partition("\n\n")
    d = {"file": name, "sources": [], "only": {}}
    for line in head.split("\n"):
        k, colon, v = (s.strip() for s in line.partition(":"))
        if not colon or k not in FIELDS:
            raise Mistake(f'{name}: this line does not start with a known field: "{line[:60]}"')
        if k == "Source":
            m = re.fullmatch(r'(.+?)\s+(https://[^\s"<>]+)', v)
            if not m:
                raise Mistake(f"{name}: Source must be a name, a space, and one web address that starts with https://")
            d["sources"].append(m.groups())
        elif k in d:
            raise Mistake(f'{name}: "{k}" is there twice')
        d[k] = v
    for k in NEEDED:
        if not d.get(k):
            raise Mistake(f'{name}: "{k}" is missing')
    try:
        d["day"] = date.fromisoformat(d["Date"])
    except ValueError:
        raise Mistake(f'{name}: Date must look like 2027-01-31, not "{d["Date"]}"') from None
    d["systems"] = systems(d["Systems"], name, pages)
    shared = []
    for part in re.split(r"\n\s*\n|\n(?=For [^\n]*?:)", body.strip()):
        m = re.match(r"For ([^:\n]+):\s*(.+)", part, re.S)
        if not m:
            shared.append(part)
            continue
        for s in systems(m[1], name, pages):
            if s not in d["systems"]:
                raise Mistake(f'{name}: there are words for "{s}", but it is not on the Systems line')
            d["only"][s] = " ".join(m[2].split())
    d["text"] = " ".join(" ".join(shared).split())
    for s in d["systems"]:
        if not words(d, s):
            raise Mistake(f"{name}: there are no words for {s}. Write them after an empty line")
    return d


def systems(line, name, pages):
    got = [s.strip() for s in line.split(";") if s.strip()]
    if got == ["All"]:
        return list(pages)
    for s in got:
        if s not in pages:
            raise Mistake(f'{name}: "{s}" is not a system. Use these names, with a semicolon between them, or All: {"; ".join(pages)}')
    return got


def words(d, system):
    return " ".join(x for x in (d["text"], d["only"].get(system, "")) if x)


def shown(d):
    return d.get("Shown as") or long_date(d["day"])


def load(pages, folder=FOLDER):
    """Every entry, soonest first."""
    return sorted((parse(f.read_text(encoding="utf-8"), f.name, pages) for f in folder.glob("*.txt")), key=lambda d: (d["day"], d["file"]))


def ahead(dates, day):
    """An entry shows through its own day and is gone the day after."""
    return [d for d in dates if d["day"] >= day]


def block(dates, system):
    esc = lambda s: html.escape(s, quote=False)  # noqa: E731
    rows = "".join(
        f"<div><dt>{esc(shown(d))}</dt><dd><p>{esc(words(d, system))} <span class=\"src\">"
        + "; ".join(f'<a href="{html.escape(url)}" target="_blank" rel="noopener">{esc(label)}</a>' for label, url in d["sources"])
        + "</span></p></dd></div>" for d in dates if system in d["systems"])
    return f'<dl class="rows">{rows}</dl>' if rows else NONE


def write(folder, day):
    """Returns {page: new text}. Nothing is saved if one page has lost its marked place."""
    pages = pages_in((folder / "index.html").read_text(encoding="utf-8"))
    if not pages:
        raise Mistake("No system names were found on the systems page.")
    dates, out = ahead(load(pages), day), {}
    for system, page in pages.items():
        new = block(dates, system)
        text, n = re.subn(PLACE, lambda m: m[1] + new + m[2], (folder / page).read_text(encoding="utf-8"), flags=re.S)  # noqa: B023
        if n != 1:
            raise Mistake(f'systems/{page} no longer has the marked place for the dates (data-built="dates").')
        out[folder / page] = text
    return out


def main(args):
    target = Path(args[0]) if args and args[0] != "--check" else PAGES
    try:
        out = write(target, today())
    except Mistake as e:
        print(f"::error::dates/{e}" if ".txt" in str(e) else f"::error::{e}")
        return 1
    count = len(list(FOLDER.glob("*.txt")))
    if "--check" in args:
        print(f"{count} date files read.")
        return 0
    for f, text in out.items():
        f.write_text(text, encoding="utf-8")
    print(f"{target}: dates written to {len(out)} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
