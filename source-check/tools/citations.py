#!/usr/bin/env python3
"""Writes one list of every statement on the systems pages with its source, for every version ever published.

It reads the history of the pages in git, so nothing is kept by hand and the list can be made again at any time.

    python3 source-check/tools/citations.py FOLDER    writes citations.csv (what the pages say now) and
                                                      citations-history.csv (every version since the first) into FOLDER
"""
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import source_check as c  # noqa: E402

TITLES = c.ROOT / "source-check" / "titles.json"  # full titles of sources; one that is missing shows its short label only
NOW = ["ID", "Page", "Section", "Statement", "Source", "Title", "Link", "On the page since", "Since version"]
PAST = NOW + ["Status", "Removed on", "Removed in version"]


def git(*a):
    return subprocess.run(["git", *a], cwd=c.ROOT, check=True, capture_output=True, text=True).stdout


def policies(name, text):
    """One entry of the Policy in effect list."""
    head, _, body = text.replace("\r\n", "\n").partition("\n\n")
    f = dict((k.strip(), v.strip()) for k, _, v in (ln.partition(":") for ln in head.split("\n")))
    if f.get("On the page") != "yes" or not f.get("Link") or c.policy_build.TODO in text:
        return []
    return [{"page": "index.html", "id": "in-effect", "place": "Policy in effect", "label": f["Name"], "url": f["Link"], "text": " ".join(body.split())}]


def key(x):
    return x["page"], x["place"], x["text"], x["url"]


def number(x):
    """The same statement in the same place always gets the same ID, in every version."""
    return hashlib.sha256("|".join(key(x)[:3]).encode()).hexdigest()[:8]


def expire(steps, today):
    """Steps with their files from dates/ worked out for the day, and one more step for each day a date dropped off the pages by itself."""
    steps = list(steps)
    for i, (commit, day, label, rows, dates) in enumerate(steps):
        until = steps[i + 1][1] if i + 1 < len(steps) else (today + timedelta(1)).isoformat()
        gone = {(d["day"] + timedelta(1)).isoformat() for d, _ in dates}
        for when in [day, *sorted(g for g in gone if day < g < until)]:
            yield commit, when, label, rows + [x for d, pages in dates if d["day"].isoformat() >= when for x in c.date_rows(d, pages)]


def versions():
    """Yields (short commit, day, version line, statements, dates) for each published change, oldest first."""
    seen, read = {}, {}
    for ln in git("log", "--date-order", "--reverse", "--format=%h %cI", "HEAD", "--", "systems/*.html", "policies/*.txt", "dates/*.txt").split("\n"):
        if not ln:
            continue
        commit, when = ln.split()
        rows, label, pages, files = [], "", {}, []
        for f in git("ls-tree", "-r", commit, "systems/", "policies/", "dates/").split("\n"):
            m = re.match(r"\d+ blob (\w+)\t((?:systems/[^/]+\.html)|(?:(?:policies|dates)/[^/]+\.txt))$", f)
            if not m:
                continue
            blob, path = m.groups()
            if path.startswith("dates/"):
                files.append((blob, path))
                continue
            if (blob, path) not in seen:
                text, name = git("cat-file", "blob", blob), path.split("/")[1]
                v = re.search(r"Version (\d+(?:\.\d+)*), \w+ \d+, \d{4}", text)
                seen[blob, path] = (policies if path.endswith(".txt") else c.read_page)(name, text), v[1] if v else ""
            rows += seen[blob, path][0]
            if path == "systems/index.html":
                label = seen[blob, path][1]
                if blob not in read:
                    read[blob] = c.build_dates.pages_in(git("cat-file", "blob", blob))
                pages = read[blob]
        dates = []
        for blob, path in files:
            if blob not in read:
                read[blob] = git("cat-file", "blob", blob)
            try:
                dates.append((c.build_dates.parse(read[blob], path.split("/")[1], pages), pages))
            except c.build_dates.Mistake:
                pass  # a version with a mistake in it was never published
        day = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(ZoneInfo("America/Chicago")).date().isoformat()
        yield commit, day, label, rows, dates


def history(steps):
    """One row for each time a statement with a source was on the pages: when it came and when it left."""
    now, past = {}, []
    for commit, day, label, rows in steps:
        name = f"{label} ({commit})" if label else commit
        here = {key(x): x for x in rows}
        for k in [k for k in now if k not in here]:
            past.append({**now.pop(k), "Status": "Removed or reworded", "Removed on": day, "Removed in version": name})
        for k, x in here.items():
            if k not in now:
                now[k] = {"ID": number(x), "Page": x["page"], "Section": x["place"], "Statement": x["text"], "Source": x["label"] or "NO SOURCE LINKED",
                          "Link": x["url"], "On the page since": day, "Since version": name, "Status": "On the page"}
    return list(now.values()), past


def main():
    folder = Path(sys.argv[1])
    if git("rev-parse", "--is-shallow-repository").strip() == "true":
        sys.exit("This copy of the repository has no history. Run: git fetch --unshallow")
    titles = json.loads(TITLES.read_text(encoding="utf-8"))
    now, past = history(expire(versions(), c.policy_build.today()))
    order = lambda r: (r["Page"] != "index.html", r["Page"])  # noqa: E731
    index = (c.ROOT / "systems" / "index.html").read_text(encoding="utf-8")
    names = {f: html.unescape(n) for f, n in re.findall(r'<li data-id="[^"]+"><a href="([^"]+)"[^>]*>([^<]+)</a>', index)}
    now.sort(key=order)
    past.sort(key=lambda r: (*order(r), r["Removed on"]))
    for name, columns, rows in (("citations.csv", NOW, now), ("citations-history.csv", PAST, now + past)):
        with open(folder / name, "w", encoding="utf-8-sig", newline="") as f:  # the mark at the start tells Excel how to read it
            w = csv.DictWriter(f, columns, extrasaction="ignore")
            w.writeheader()
            w.writerows({**r, "Title": titles.get(r["Link"], ""), "Page": names.get(r["Page"], "Overview" if r["Page"] == "index.html" else r["Page"])} for r in rows)
    bare = [r for r in now if not r["Link"]]
    print(f"{len({r['ID'] for r in now})} statements, {len({r['Link'] for r in now if r['Link']})} sources, {len(bare)} statements with no source linked, "
          f"{len(past)} rows from earlier versions.")


if __name__ == "__main__":
    main()
