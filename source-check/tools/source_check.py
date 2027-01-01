#!/usr/bin/env python3
"""The monthly check of the sources behind the systems pages. Runs in GitHub Actions. Uses fixed rules, no AI.

It opens every source linked on the systems pages, and reads yearly.txt to see which yearly reports should have a
new edition. It writes one GitHub issue each month: the review steps in monthly.md, the dates still ahead, and the
sources that need a person. It never changes a page.

    python3 source-check/tools/source_check.py --dry-run    print the issue instead of opening it; saves nothing
    python3 source-check/tools/source_check.py --list       only read the pages and yearly.txt; opens no sites
"""
import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "policies" / "tools"), str(ROOT / "dates" / "tools")]
import build as policy_build  # noqa: E402
import build_dates  # noqa: E402
import check as policy_check  # noqa: E402 - the weekly policy check already knows how to read a web page or a PDF

YEARLY = ROOT / "source-check" / "yearly.txt"
MONTHLY = ROOT / "source-check" / "monthly.md"  # the steps a person takes each month
SITE = "https://northalabamamentalhealthcoalition.org/systems/"
MEMORY = "source-checks"      # the branch that remembers what each source said last time
LABEL = "source check"        # marks its issues
OURS = ("northalabamamentalhealthcoalition.org", "littleorangefish.org", "lof-is-hereforyou.github.io")
HAND_MONTHS = (1, 7)          # when to list the sources that only a person can open
DOWN_DAYS = 20                # a site that does not answer is reported once it has been down this long
FIELDS = ("Name", "We use", "Find", "Next edition", "Look from", "Where", "Try", "Note")
NEEDED = ("Name", "We use", "Find", "Next edition", "Look from", "Where")
MOST = 60000                  # GitHub's limit for one issue is 65,536 characters


# ---------------------------------------------------------------- what the pages say, and with which source

class Page(HTMLParser):
    """Finds each outside link in the main part of a page, and the words it supports."""
    HOLD = {"p", "li", "dd", "td", "article"}
    VOID = {"img", "br", "input", "meta", "link", "hr", "source", "wbr", "path", "circle", "use"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.found, self.bare, self.heading, self.section = [], [], [], "", ""

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        a = dict(attrs)
        box = {"tag": tag, "text": [], "links": [], "hold": tag in self.HOLD or a.get("role") == "cell",
               "quiet": "src" in (a.get("class") or "").split() or (a.get("class") or "") == "lbl" or tag in ("script", "style"),
               "skip": a.get("id") == "policy-list" or a.get("data-built") == "dates"}  # kept as files in policies/ and dates/
        if tag == "section" and a.get("id"):
            self.section = a["id"]
        if tag in ("h2", "h3", "dt"):
            self.heading = ""
        self.stack.append(box)
        href = a.get("href") or ""
        if tag == "a" and re.match(r"https?://", href) and not any(o in href for o in OURS):
            if any(b["tag"] == "main" for b in self.stack) and not any(b["skip"] for b in self.stack):
                box["href"] = href

    def handle_data(self, data):
        if any(b["tag"] in ("h2", "h3", "dt") for b in self.stack) and self.stack[-1]["tag"] != "small":
            self.heading += data
        if self.stack and not any(b["quiet"] for b in self.stack):
            self.stack[-1]["text"].append(data)
        if self.stack and "href" in self.stack[-1]:
            self.stack[-1].setdefault("label", []).append(data)

    def handle_endtag(self, tag):
        if tag not in [b["tag"] for b in self.stack]:
            return
        while True:
            b = self.stack.pop()
            if "href" in b:
                b["links"].append((b["href"], " ".join("".join(b.get("label", [])).split())))
            words = " ".join("".join(b["text"]).split())
            if b["hold"] and not b["links"] and words and not b.get("full") and not any(x["skip"] for x in [*self.stack, b]):
                self.bare.append({"text": words, "place": " ".join(self.heading.split()), "id": self.section, "tag": b["tag"], "inside": [x["tag"] for x in self.stack]})
            if b["hold"] and b["links"] and (len(words) >= 25 or b["tag"] != "p"):
                for href, label in b["links"]:
                    self.found.append({"url": href, "label": label, "text": words, "place": " ".join(self.heading.split()), "id": self.section})
                b["links"], b["full"] = [], True
            if self.stack:
                self.stack[-1]["full"] = self.stack[-1].get("full") or b.get("full") or (b["hold"] and bool(words))
                self.stack[-1]["text"].append("".join(b["text"]) + " ")
                self.stack[-1]["links"] += b["links"]
            if b["tag"] == tag:
                return


SECTIONS = {"Local services", "Access", "Continuity of care", "Who decides", "Dates ahead", "Connections to other systems", "Key figures"}  # introductions

# Lines without a source that state no fact of their own.
NO_CLAIM = re.compile(r"^(?:Who is involved|How to take part|Possible next step):|^(?:What is known: )?No (?!.*\. .*\. ).*\b(?:found|published)\b|\bNone was found|^Each entry shows|^For how to reach a service"
                      r"|These are the barriers it affects most|^This is what can and cannot be seen|could not be opened during this review", re.I)


def read_page(name, text):
    """Every statement on one page, as {page, id, place, label, url, text}. Statements with no source beside them have an empty url."""
    p = Page()
    p.feed(text)
    out = [{"page": name, **{k: x[k] for k in ("id", "place", "label", "url", "text")}} for x in p.found]
    if name != "index.html":  # the overview explains the model; its facts are in the map and the policy list
        sourced = [x["text"] for x in out]
        for b in p.bare:
            kind = b["id"] in ("figures", "local", "access", "moves", "decides", "dates", "affects") or b["place"] == "Summary"
            if kind and b["place"] not in SECTIONS and not NO_CLAIM.search(b["text"]) and not any(b["text"] in s for s in sourced):
                out.append({"page": name, "id": b["id"], "place": b["place"], "label": "", "url": "", "text": b["text"]})
    m = re.search(r'id="sys-links">(.*?)</script>', text, re.S)
    if m:
        names = {i: n for n, i in policy_build.labels_in(text).items()}
        for a, b, short, *rest in json.loads(m[1]):
            more, sources = (rest + ["", []])[:2] if len(rest) >= 2 else ("", [])
            for label, url in sources:
                out.append({"page": name, "id": "", "place": f"Systems map: {names.get(a, a)} and {names.get(b, b)}", "label": label, "url": url,
                            "text": f"{short.rstrip('*')} {more}"})
    return out


def date_rows(d, pages):
    """What one file in dates/ says on each of its pages."""
    return [{"page": pages[s], "id": "dates", "place": build_dates.shown(d), "label": label, "url": url, "text": build_dates.words(d, s)}
            for s in d["systems"] for label, url in d["sources"]]


def statements(folder=ROOT / "systems", dates=(), pages=None):
    """{address: [statements]} for every source on the systems pages, and for the dates still ahead."""
    out = {}
    for x in (x for d in dates for x in date_rows(d, pages)):
        out.setdefault(x["url"], []).append(x)
    for f in sorted(folder.glob("*.html")):
        for x in read_page(f.name, f.read_text(encoding="utf-8")):
            if x["url"]:
                out.setdefault(x["url"], []).append(x)
    return out


# ---------------------------------------------------------------- yearly.txt

def yearly(text):
    """The entries, and a plain message for each mistake."""
    good, wrong = [], []
    for block in re.split(r"\n\s*\n", re.sub(r"(?m)^#.*\n?", "", text.replace("\r\n", "\n")).strip()):
        e = {}
        for ln in block.split("\n"):
            k, colon, v = ln.partition(":")
            if not colon or k.strip() not in FIELDS:
                wrong.append(f"This line was not understood: {ln.strip()[:120]}")
            else:
                e[k.strip()] = v.strip()
        name = e.get("Name", block[:60])
        missing = [k for k in NEEDED if not e.get(k)]
        if missing:
            wrong.append(f"{name}: add {', '.join(missing)}")
        elif not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", e["Look from"]):
            wrong.append(f"{name}: write Look from as year-month, such as 2027-05")
        else:
            good.append(e)
    return good, wrong


def uses(entry, said):
    """Where the pages use this report. Find is a piece of its web address; several are parted by a space."""
    return [x for url, xs in said.items() if any(piece in url for piece in entry["Find"].split()) for x in xs]


def editions(entries, said, answer, day):
    """Reports whose new edition is out, or should be; and entries that no longer match a page."""
    due, wrong = [], []
    for e in entries:
        found = uses(e, said)
        if not found:
            wrong.append(f"{e['Name']}: no page links to {e['Find']} any more. Correct Find, or delete the entry")
            continue
        out = bool(e.get("Try")) and bool({"ok", "file"} & set(answer(e["Try"])))
        if out or e["Look from"] <= f"{day:%Y-%m}":
            due.append({**e, "out": out, "uses": found})
    return due, wrong


# ---------------------------------------------------------------- comparing a source with last time

COMMON = set("about after alabama also among and are between county counties each from have health into local mental more most not only other over people services state system than that the their there these they this through under were what when where which while who with year years".split())


def figures(s):
    """The numbers in a sentence, without plain years and small counts, which appear everywhere."""
    out = set()
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", s):
        n = n.rstrip(",").replace(",", "")
        if "." in n or (len(n) >= 3 and not re.fullmatch(r"(19|20)\d\d", n)):
            out.add(n)
    return out


def words(s):
    return {w for w in re.findall(r"[a-z]{4,}", s.lower()) if w not in COMMON}


def support(statement, lines):
    """The lines of a source that a statement seems to rest on: they share a figure, or at least four telling words."""
    f, w = figures(statement), words(statement)
    return [ln for ln in lines if f & figures(ln) or len(w & words(ln)) >= 4]


def key(ln):
    return hashlib.sha256(ln.encode()).hexdigest()[:12]


def note(answer, said):
    """What to remember about a source: its fingerprint, our figures found in it, and the lines our words rest on."""
    if "file" in answer:
        return {"print": answer["file"]}
    lines = answer["ok"]
    have = set().union(*(figures(ln) for ln in lines)) if lines else set()
    rest = {ln[:400] for x in said for ln in support(x["text"], lines)}
    return {"print": key("\n".join(sorted(lines))), "figures": sorted(have & set().union(*(figures(x["text"]) for x in said))),
            "lines": sorted(rest)[:40]}


def compare(was, answer, said):
    """None if nothing moved, or {"figures": gone, "lines": gone, "other": bool}."""
    now = note(answer, said)
    if not was.get("print") or was["print"] == now["print"]:
        return None
    if "lines" not in was or "lines" not in now:
        return {"figures": [], "lines": [], "other": False, "file": True}
    all_now = {ln[:400] for ln in answer["ok"]}
    have = set().union(*(figures(ln) for ln in answer["ok"]))
    used = set().union(*(figures(x["text"]) for x in said))
    gone = [ln for ln in was["lines"] if ln not in all_now and any(support(x["text"], [ln]) for x in said)]
    return {"figures": [n for n in was.get("figures", []) if n in used and n not in have], "lines": gone, "other": not gone, "file": False}


def unproven(said, answers):
    """Figures on our pages that none of the sources linked beside them seem to hold. For a developer to look through:
    some are sums, rounded, or inside a picture or chart that cannot be read."""
    beside, held = {}, {}
    for url, xs in said.items():
        held[url] = set().union(*(figures(ln) for ln in answers[url]["ok"])) if answers[url].get("ok") else None
        for x in xs:
            beside.setdefault((x["page"], x["place"], x["text"]), []).append(url)
    out = []
    for (page, place, text), urls in beside.items():
        if any(held[u] is None for u in urls):
            continue
        missing = figures(text) - set().union(*(held[u] for u in urls))
        if missing:
            out.append((page, place, sorted(missing), urls))
    return out


def look(said, memory, day, read, wait=1.0):
    """Reads every source and sorts it. Sites are read side by side, but each site gets one request at a time."""
    hosts = {}
    for url in said:
        hosts.setdefault(urlsplit(url).netloc, []).append(url)

    def site(urls):
        got = {}
        for u in urls:
            got[u] = read(u)
            time.sleep(wait)
        return got
    answers = {}
    with ThreadPoolExecutor(12) as pool:
        for got in pool.map(site, hosts.values()):
            answers.update(got)
    out = {"broken": [], "changed": [], "other": [], "hand": [], "read": 0,
           "unproven": unproven(said, answers)}
    fresh = {}
    for url in sorted(said):
        a, was = answers[url], memory.get(url, {})
        keep = {k: v for k, v in was.items() if k != "down_since"}
        if "blocked" in a:
            out["hand"].append(url)
            fresh[url] = keep
        elif "gone" in a or "down" in a:
            since = was.get("down_since") or day.isoformat()
            fresh[url] = {**keep, "down_since": since}
            if "gone" in a or (day - date.fromisoformat(since)).days >= DOWN_DAYS:
                out["broken"].append((url, a.get("gone") or a.get("down")))
        else:
            out["read"] += 1
            fresh[url] = note(a, said[url])
            diff = compare(was, a, said[url])
            if diff and (diff["figures"] or diff["lines"] or diff["file"]):
                out["changed"].append((url, diff))
            elif diff:
                out["other"].append(url)
    return out, fresh


# ---------------------------------------------------------------- the issue

def safe(s, most=260):
    s = policy_check.plain(html.unescape(s))
    return s if len(s) <= most else s[:most].rsplit(" ", 1)[0] + " ..."


def where(xs, most=6):
    """The places on our pages, once each, with the words that rely on the source."""
    rows, seen = [], set()
    for x in xs:
        k = (x["page"], x["place"], x["text"])
        if k in seen:
            continue
        seen.add(k)
        link = SITE + ("" if x["page"] == "index.html" else x["page"]) + (f"#{x['id']}" if x["id"] else "")
        rows.append(f"  - [{safe(x['place'], 90) or x['page']}]({link}) (`systems/{x['page']}`): {safe(x['text'])}")
    return rows[:most] + ([f"  - and {len(rows) - most} more places. Search the `systems` folder for the address."] if len(rows) > most else [])


def month(s):
    return f"{date.fromisoformat(s + '-01'):%B %Y}"


def count(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def date_part(dates, pages, repo):
    """The dates still ahead, and the pages with fewer than two."""
    rows = [f"- {build_dates.shown(d)}: [{safe(d['Name'])}](https://github.com/{repo}/blob/main/dates/{d['file']})" for d in dates]
    few = [s for s in pages if sum(s in d["systems"] for d in dates) < 2]
    return ("### Dates on the pages now\n\n" + ("\n".join(rows) or "None.")
            + (f"\n\nPages with one date or none: {'; '.join(few)}." if few else ""))


def write(day, due, found, said, wrong, repo, first=False, review=""):
    """The title and text of the issue."""
    hand = found["hand"] if first or day.month in HAND_MONTHS else []
    parts, short = [], []
    if due:
        short.append(count(len(due), "new edition") + " to look for")
        rows = []
        for e in sorted(due, key=lambda e: not e["out"]):
            state = "**It is out:** " + e["Try"] if e["out"] else f"Expected around {month(e['Look from'])}. Look here: {e['Where']}"
            rows += [f"- [ ] **{safe(e['Name'])}: {safe(e['Next edition'])}.** Our pages use {safe(e['We use'])}. {state}"]
            rows += [f"  - Note: {safe(e['Note'], 500)}"] if e.get("Note") else []
            rows += where(e["uses"], 12)
        parts.append("## New editions\n\nThe months are estimates. When you have updated the pages, or if the report is not out yet, correct **We use** and **Look from** in "
                     f"[yearly.txt](https://github.com/{repo}/edit/main/source-check/yearly.txt). Otherwise the reminder comes back next month.\n\n" + "\n".join(rows))
    if found["broken"]:
        short.append(count(len(found["broken"]), "broken link"))
        rows = []
        for url, why in found["broken"]:
            rows += [f"- [ ] {url} ({why})"] + where(said[url])
        parts.append("## Broken links\n\nOpen each one. If it is gone, find the new address, or another source that says the same.\n\n" + "\n".join(rows))
    if found["changed"]:
        short.append(count(len(found["changed"]), "changed source"))
        rows = []
        for url, d in sorted(found["changed"], key=lambda c: not c[1]["figures"]):
            what = "This file was replaced." if d["file"] else "Text that our page seems to rest on has changed."
            if d["figures"]:
                what = f"**No longer in the source: {', '.join(d['figures'][:8])}.**"
            rows += [f"- [ ] {url}: {what}"] + [f"  - Was in the source: {safe(ln)}" for ln in d["lines"][:4]] + where(said[url])
        parts.append("## Changed sources\n\nCompare the source with our words. Many changes do not matter. Each change is listed once.\n\n" + "\n".join(rows))
    if wrong:
        short.append(count(len(wrong), "line") + " to fix in yearly.txt")
        parts.append(f"## To fix in [yearly.txt](https://github.com/{repo}/edit/main/source-check/yearly.txt)\n\n" + "\n".join(f"- [ ] {safe(w)}" for w in wrong))
    if hand:
        short.append(count(len(hand), "source") + " to open by hand")
        rows = [f"- [ ] {u} (" + ", ".join(sorted({f'`{x["page"]}`' for x in said[u]})) + ")" for u in hand]
        parts.append("## Open by hand\n\nThese sites turn away automatic checks, so nobody would notice a broken link. They are listed in January and July.\n\n"
                     f"<details><summary>Show the {len(hand)} links</summary>\n\n" + "\n".join(rows) + "\n\n</details>")
    parts.insert(0, "## The review\n\n" + review + "\n\n### 3. Check the sources\n\n" + ("Each part below needs a look." if parts else "Nothing needs a look this month."))
    head = ("The monthly review of the [systems pages](" + SITE + "). Nothing on the site has changed by itself. "
            f"**When you are done, press Close issue.** How it works: [source-check/README.md](https://github.com/{repo}/blob/main/source-check/README.md)\n\n")
    body = head + "\n\n".join(parts)
    if len(body) > MOST:
        body = body[:MOST].rsplit("\n", 1)[0] + "\n\nThe list was too long for one issue. The rest is in the run: Actions, Source check, latest run."
    return f"Monthly review, {day:%B %Y}: " + ", ".join(["new dates", *short]), body


# ---------------------------------------------------------------- GitHub

run = policy_check.run


def recall():
    try:
        run("git", "fetch", "origin", f"+refs/heads/{MEMORY}:refs/remotes/origin/{MEMORY}")
    except subprocess.CalledProcessError as e:
        if "couldn't find remote ref" in e.stderr:
            return {}
        raise
    return json.loads(run("git", "show", f"origin/{MEMORY}:memory.json"))


def remember(memory):
    """Saved as one commit with no history, so the branch stays small."""
    text = json.dumps(memory, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    blob = run("git", "hash-object", "-w", "--stdin", input=text).strip()
    tree = run("git", "mktree", input=f"100644 blob {blob}\tmemory.json\n").strip()
    commit = run("git", "commit-tree", tree, "-m", "What each source said at the last check").strip()
    run("git", "push", "--force", "origin", f"{commit}:refs/heads/{MEMORY}")


def report(title, body):
    """Opens the issue and assigns it, which is what makes GitHub send the email."""
    run("gh", "label", "create", LABEL, "--force", "--color", "18736A", "--description", "Written by the monthly source check")
    link = run("gh", "issue", "create", "--title", title[:250], "--body", body, "--label", LABEL).strip()
    print(link)
    owners = ROOT / ".github" / "CODEOWNERS"
    people = re.findall(r"(?m)^/source-check/.*?@([\w-]+)\s*$", owners.read_text(encoding="utf-8") if owners.exists() else "")
    for who in people:
        run("gh", "issue", "edit", link, "--add-assignee", who)
    if not people:
        print("::error::Nobody is named for /source-check/ in .github/CODEOWNERS, so no email was sent.")
    return bool(people)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list", action="store_true")
    args, day = ap.parse_args(), policy_build.today()
    pages = build_dates.pages_in((ROOT / "systems" / "index.html").read_text(encoding="utf-8"))
    dates = build_dates.ahead(build_dates.load(pages), day)
    said = statements(dates=dates, pages=pages)
    entries, wrong = yearly(YEARLY.read_text(encoding="utf-8"))
    if args.list:
        due, more = editions(entries, said, lambda u: {}, day)
        print(f"{len(said)} sources, {len(entries)} yearly reports, {len(due)} due by date.")
        for w in wrong + more:
            print("To fix:", w)
        return 1 if wrong + more else 0
    memory = {} if args.dry_run else recall()
    found, fresh = look(said, memory, day, policy_check.read)
    due, more = editions(entries, said, policy_check.read, day)
    if not found["read"]:
        print("::error::No source could be read, so nothing was compared.")
        return 1
    issue = write(day, due, found, said, wrong + more, os.environ.get("GITHUB_REPOSITORY", "lof-is-hereforyou/northalabamamentalhealthcoalition.org"), first=not memory,
                  review=MONTHLY.read_text(encoding="utf-8").strip() + "\n\n" + date_part(dates, pages, os.environ.get("GITHUB_REPOSITORY", "lof-is-hereforyou/northalabamamentalhealthcoalition.org")))
    text = (f"## Source check, {policy_build.long_date(day)}\n\n{len(said)} sources: {found['read']} read, {len(found['hand'])} that only a person can open, "
            f"{len(found['broken'])} broken, {len(found['changed'])} changed. {len(due)} new editions to look for.\n\n"
            + ("Changed in places that our pages do not seem to rest on:\n" + "\n".join(f"- {u}" for u in found["other"]) + "\n" if found["other"] else "")
            + ("\nFigures not found in the sources beside them (some are sums, rounded, or in a chart):\n"
               + "\n".join(f"- `{p}` {safe(w, 80)}: {', '.join(m)} ({' '.join(u)})" for p, w, m, u in found["unproven"]) + "\n" if found["unproven"] else ""))
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n" + issue[1])
    ok = True
    if args.dry_run:
        print("\n".join(issue))
    else:
        ok = report(*issue)
        remember(fresh)  # only after the issue is open, so a change is never lost
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
