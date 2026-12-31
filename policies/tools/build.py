#!/usr/bin/env python3
"""Writes the "Policy in effect" list into the systems page from the text files in policies/.

    python3 policies/tools/build.py                   update systems/index.html in this folder
    python3 policies/tools/build.py some/index.html   update that copy instead (the publish step does this)
    python3 policies/tools/build.py --check           only check the files; also stops on anything left to fill in

Needs only Python. One mistake in one file stops it and names the file, so a broken list never goes live.
"""
import html
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

FOLDER = Path(__file__).resolve().parent.parent
PAGE = FOLDER.parent / "systems" / "index.html"
FIELDS = ["Name", "Level", "Type", "In effect since", "Starts", "Ends", "Link", "Code sections", "Systems", "Last checked", "On the page"]
OPTIONAL = {"Starts", "Ends", "In effect since", "Code sections"}
TYPES = {"Law": "law", "Rule": "rule", "Budget": "money", "Medicaid approval": "money", "Court order": "court", "Court decision": "court"}
TODO = "FILL IN"


class Mistake(Exception):
    pass


def today():
    return datetime.now(ZoneInfo("America/Chicago")).date()


def long_date(d):
    return f"{d:%B} {d.day}, {d.year}"


def parse(text, name):
    """One policy file: "Field: value" lines, an empty line, then the summary."""
    head, _, body = text.replace("\r\n", "\n").lstrip("\ufeff\n").partition("\n\n")
    p = {}
    for line in head.split("\n"):
        k, colon, v = line.partition(":")
        k = k.strip()
        if not colon or k not in FIELDS:
            raise Mistake(f'{name}: this line does not start with a known field: "{line[:60]}"')
        if k in p:
            raise Mistake(f'{name}: "{k}" is there twice')
        p[k] = v.strip()
    p["Summary"] = " ".join(body.split())
    p["file"] = name
    return p


def check(p, labels):
    """Raises on a mistake. Returns False when something is still to be filled in."""
    f = p["file"]
    if any(TODO in str(v) for v in p.values()):
        return False
    for k in FIELDS + ["Summary"]:
        if k not in OPTIONAL and not p.get(k):
            raise Mistake(f'{f}: "{k}" is missing')
    if not p.get("In effect since") and not p.get("Starts"):
        raise Mistake(f'{f}: "In effect since" is missing')
    if p["Level"] not in ("State", "Federal"):
        raise Mistake(f"{f}: Level must be State or Federal")
    if p["Type"] not in TYPES:
        raise Mistake(f"{f}: Type must be one of: {', '.join(TYPES)}")
    if not re.fullmatch(r"https://[^\s\"<>]+", p["Link"]):
        raise Mistake(f"{f}: Link must be one web address that starts with https://")
    if p.get("Code sections") and not all(re.fullmatch(r"\d+[A-Z]?-\d+[A-Z]?-[\d.]*\*?", c) for c in sections(p)):
        raise Mistake(f"{f}: Code sections must look like 22-52-91 or 22-52-*, with a comma between them")
    if p["On the page"] not in ("yes", "no"):
        raise Mistake(f"{f}: On the page must be yes or no")
    for k in ("Starts", "Ends", "Last checked"):
        if p.get(k):
            as_date(p, k)
    for s in systems(p):
        if s not in labels:
            raise Mistake(f'{f}: "{s}" is not a system. Use these names, with a semicolon between them: {"; ".join(labels)}')
    return True


def as_date(p, k):
    try:
        return date.fromisoformat(p[k])
    except ValueError:
        raise Mistake(f'{p["file"]}: {k} must look like 2027-01-31, not "{p[k]}"') from None


def systems(p):
    return [s.strip() for s in p["Systems"].split(";") if s.strip()]


def sections(p):
    return [c.strip() for c in p.get("Code sections", "").split(",") if c.strip()]


def labels_in(page):
    """The system names and their ids, read from the page itself."""
    return {html.unescape(n): i for i, n in re.findall(r'<button class="sys-pick"[^>]*data-id="([^"]+)">([^<]+)</button>', page)}


def load(folder=FOLDER):
    return [parse(f.read_text(encoding="utf-8"), f.name) for f in sorted(folder.glob("*.txt"))]


def row(p, labels, day):
    esc = lambda s: html.escape(s, quote=False)  # noqa: E731
    starts = as_date(p, "Starts") if p.get("Starts") else None
    since = f"Starts {long_date(starts)}" if starts and starts > day else p.get("In effect since") or long_date(starts)
    kind = p["Type"] if p["Type"].startswith("Medicaid") else p["Type"].lower()
    late = ""
    if p.get("Ends") and as_date(p, "Ends") < day:
        late = '<p class="feed-note">The end date listed here has passed. This entry is being checked.</p>'
    return (f'            <li data-level="{p["Level"]}" data-kind="{TYPES[p["Type"]]}" data-systems="{" ".join(labels[s] for s in systems(p))}">'
            f'<p class="policy-since">{esc(since)}</p><div><a href="{html.escape(p["Link"])}" target="_blank" rel="noopener">{esc(p["Name"])}</a>'
            f'<p>{esc(p["Summary"])}</p>{late}<p class="feed-note"><span class="feed-status">{p["Level"]} {kind}</span> {esc(", ".join(systems(p)))}</p></div></li>')


def swap(page, pattern, new):
    page, n = re.subn(pattern, lambda m: m.group(1) + new + m.group(2), page, flags=re.S)
    if n != 1:
        raise Mistake("The systems page no longer has the marked place for the policy list (data-built).")
    return page


def build(page, policies, day):
    labels = labels_in(page)
    if not labels:
        raise Mistake("No system names were found on the systems page.")
    ready = [p for p in policies if check(p, labels) and p["On the page"] == "yes"]
    if not ready:
        raise Mistake("No policies were found.")
    oldest = min(as_date(p, "Last checked") for p in ready)
    page = swap(page, r'(<ul class="feed-list" id="policy-list" data-built="policies">\n).*?(\n        </ul>)', "\n".join(row(p, labels, day) for p in ready))
    return swap(page, r'(<span data-built="policies-checked">).*?(</span>)', long_date(oldest))


def main(args):
    try:
        policies = load()
        target = Path(args[0]) if args and args[0] != "--check" else PAGE
        page = target.read_text(encoding="utf-8")
        labels = labels_in(page)
        open_ = [p["file"] for p in policies if not check(p, labels)]
        new = build(page, policies, today())
    except Mistake as e:
        print(f"::error::{e}")
        return 1
    for f in open_:
        print(f"::warning::{f} still says {TODO}, so it is not on the page.")
    if "--check" in args:
        print(f"{len(policies)} policy files read.")
        return 1 if open_ else 0
    target.write_text(new, encoding="utf-8")
    print(f"{target}: policy list written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
