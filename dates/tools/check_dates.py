#!/usr/bin/env python3
"""The daily check of "Dates ahead". Runs in GitHub Actions. Uses fixed rules, no AI.

The page drops a date by itself the day after. This opens one GitHub issue that asks a person what happened and
whether a new date should replace it. Each date is asked about once. It never changes a page.

    python3 dates/tools/check_dates.py --dry-run    print the issue instead of opening it
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dates as b  # noqa: E402

LABEL = "dates ahead"


def mark(d):
    return f"<!-- date-passed: {d['file']} {d['Date']} -->"


def passed(dates, day, asked):
    """Entries whose day is over and that no earlier issue asked about. `asked` is the text of all earlier issues."""
    return [d for d in dates if d["day"] < day and mark(d) not in asked]


def write(new, repo):
    rows = []
    for d in new:
        edit = f"https://github.com/{repo}/edit/main/dates/{d['file']}"
        rows.append(f"- [ ] **{d['Name']}** ({b.shown(d)}), on: {', '.join(d['systems']) if len(d['systems']) < 13 else 'all 13 pages'}. [Edit this date]({edit})\n"
                    + (f"  - To do: {d['When it passes']}\n" if d.get("When it passes") else "")
                    + "".join(f"  - Source: [{label}]({url})\n" for label, url in d["sources"]))
    names = new[0]["Name"] if len(new) == 1 else f"{len(new)} dates"
    body = ("These dates have passed, so they are no longer shown under Dates ahead on the systems pages.\n\n" + "\n".join(rows)
            + "\n**What to do**\n\n"
            "1. Look up what happened.\n"
            "2. If there is a new date, press **Edit this date**, change **Date** and the words, and commit. It shows on the pages again within a few minutes.\n"
            "3. If there is not, delete the file, or leave it. It stays off the pages.\n"
            "4. If another part of a systems page is now out of date, correct it there.\n"
            f"5. Press **Close issue**.\n\nMore help: [dates/README.md](https://github.com/{repo}/blob/main/dates/README.md)\n\n"
            + "\n".join(mark(d) for d in new))
    return f"Date passed: {names}", body


def gh(*a):
    return subprocess.run(["gh", *a], check=True, capture_output=True, text=True, cwd=b.ROOT).stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    dry = ap.parse_args().dry_run
    repo = os.environ.get("GITHUB_REPOSITORY", "lof-is-hereforyou/northalabamamentalhealthcoalition.org")
    try:
        dates = b.load(b.pages_in((b.PAGES / "index.html").read_text(encoding="utf-8")))
    except b.Mistake as e:
        print(f"::error::dates/{e}")
        return 1
    asked = ""
    if not dry:
        gh("label", "create", LABEL, "--force", "--color", "8A5A00", "--description", "A date on the systems pages has passed")
        issues = json.loads(gh("issue", "list", "--state", "all", "--limit", "1000", "--label", LABEL, "--json", "body"))
        asked = "\n".join(i["body"] for i in issues)
    new = passed(dates, b.today(), asked)
    if not new:
        print(f"{len(dates)} dates. None to ask about.")
        return 0
    title, body = write(new, repo)
    if dry:
        print(title + "\n\n" + body)
        return 0
    link = gh("issue", "create", "--title", title, "--body", body, "--label", LABEL).strip()
    print(link)
    # Being assigned is what makes GitHub send the email.
    people = re.findall(r"(?m)^/dates/.*?@([\w-]+)\s*$", (b.ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8"))
    for who in people:
        gh("issue", "edit", link, "--add-assignee", who)
    if not people:
        print("::error::Nobody is named for /dates/ in .github/CODEOWNERS, so no email was sent.")
    return 0 if people else 1


if __name__ == "__main__":
    sys.exit(main())
