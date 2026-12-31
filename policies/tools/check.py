#!/usr/bin/env python3
"""The weekly check of the "Policy in effect" list. Runs in GitHub Actions. Uses fixed rules, no AI.

It looks for end dates, broken links, source pages whose wording changed, new laws and final rules in the
public policy feed, and entries that have not been looked at for a while. For each one it opens a pull request.
It never changes the live list itself: nothing happens until a person merges.

    python3 policies/tools/check.py --dry-run    print what it would propose; changes nothing
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date
from fnmatch import fnmatchcase
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

ROOT = build.FOLDER.parent
FEED = "https://lof-is-hereforyou.github.io/policy-watch/policy-feed.json"
AGENT = "Mozilla/5.0 (compatible; namhc-policy-check/1.0; +https://northalabamamentalhealthcoalition.org/systems/)"
MEMORY = "policy-checks"      # the branch that remembers what each source page said last time
LABEL = "policy list"         # marks its pull requests and issues
WARN_DAYS = 45                # how long before an end date to speak up
HAND_DAYS, ALL_DAYS = 90, 365  # look again: sources that cannot be read automatically, and every other entry
MOST = 10                     # proposals in one run; the rest wait a week


# ---------------------------------------------------------------- reading a source page

class Text(HTMLParser):
    """The readable lines of a page, without menus, scripts and footers."""
    SKIP = {"script", "style", "nav", "header", "footer", "aside", "noscript", "form", "svg", "template", "button", "select"}
    BLOCK = {"p", "div", "li", "td", "th", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "br", "section", "article", "main", "dd", "dt", "pre", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip, self.main, self.all, self.inmain = [], [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip.append(tag)
        if tag == "main":
            self.inmain += 1
        if tag in self.BLOCK:
            self.add("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and tag in self.skip:
            while self.skip.pop() != tag:
                pass
        if tag in self.BLOCK:
            self.add("\n")
        if tag == "main":
            self.inmain = max(0, self.inmain - 1)

    def handle_data(self, data):
        self.add(re.sub(r"\s+", " ", data))

    def add(self, s):
        if not self.skip:
            self.all.append(s)
            if self.inmain:
                self.main.append(s)


# Lines that change without the policy changing.
NOISE = re.compile(r"cookie|javascript|browser|copyright|©|all rights reserved|disclaimer|newsletter|subscribe|sign up|log ?in|last (?:updated|reviewed|modified)|page (?:updated|last)|universal citation|\bviews?\b.*\bago\b", re.I)

# Short lines are usually labels and buttons, but these can hold the news.
DATED = re.compile(r"\b(?:effective|amended|expires?|ends?|extended|repealed|terminat\w+)\b.*\d{4}", re.I)


def lines(body, kind):
    text = body.decode("utf-8", "replace")
    if "json" in kind:
        def walk(v):
            if isinstance(v, dict):
                for k in v:
                    yield from walk(v[k])
            elif isinstance(v, list):
                for k in v:
                    yield from walk(k)
            elif isinstance(v, str):
                yield v
        text = "\n".join(walk(json.loads(text)))
    if "json" in kind or "html" in kind:
        t = Text()
        t.feed(text)
        got = "".join(t.main)
        text = got if len(got) > 400 else "".join(t.all)
    out = []
    for ln in text.split("\n"):
        ln = " ".join(ln.split())
        if (len(ln) >= 40 or DATED.search(ln)) and not NOISE.search(ln) and ln not in out:
            out.append(ln)
    return out


def pdf(body):
    """The words of a PDF, sentence by sentence, or only its fingerprint if it cannot be read."""
    try:
        text = subprocess.run(["pdftotext", "-raw", "-", "-"], input=body, capture_output=True, check=True).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.CalledProcessError):
        text = ""
    rows = [" ".join(r.split()) for r in re.split(r"[\n\f]", text)]
    shape = Counter(re.sub(r"\d+", "#", r) for r in rows)
    text = " ".join(r for r in rows if shape[re.sub(r"\d+", "#", r)] < 5)  # leaves out page headers, footers and line numbers
    got = lines(re.sub(r"(?<=[.;]) ", "\n", " ".join(text.split())).encode(), "text")
    return {"ok": got} if got else {"file": hashlib.sha256(body).hexdigest()[:16]}


def read(url):
    """What a source answers: {"ok": [lines]}, {"file": hash}, {"gone": why}, {"blocked": why} or {"down": why}."""
    why = ""
    for wait in (0, 5, 20):
        time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "text/html,application/json,application/pdf,*/*;q=0.5"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body, kind = r.read(40_000_000), r.headers.get("Content-Type", "").lower()
            if body[:5] == b"%PDF-":
                return pdf(body)
            if "html" not in kind and "json" not in kind and "text" not in kind:
                return {"file": hashlib.sha256(body).hexdigest()[:16]}
            got = lines(body, kind)
            return {"ok": got} if got else {"blocked": "the page needs a browser to show its text"}
        except urllib.error.HTTPError as e:
            why = f"error {e.code}"
            if e.code in (404, 410):
                gone = True
            elif e.code in (401, 403, 405, 406, 429, 451, 503):
                return {"blocked": f"the site turns away automatic checks ({why})"}
            else:
                gone = False
        except Exception as e:  # noqa: BLE001 - any other failure means the page did not answer
            why, gone = type(e).__name__, False
    return {"gone": why} if gone else {"down": why}


def difference(old, new):
    """Lines that left and lines that arrived."""
    minus, plus = [x for x in old if x not in new], [x for x in new if x not in old]
    return minus, plus


# ---------------------------------------------------------------- what to propose

def stem(p):
    return p["file"][:-4]


def field(text, name, value):
    """The same file with one field changed."""
    head, gap, body = text.partition("\n\n")
    head, n = re.subn(rf"(?m)^{re.escape(name)}:.*$", lambda m: f"{name}: {value}", head)
    return (head if n else f"{head}\n{name}: {value}") + gap + body


HOW = """**What to do**

- {right}
- **Something needs changing:** open **Files changed**, press **…** beside the file and choose **Edit file**. Change it, commit to this same branch, then merge.
- **No change wanted:** press **Close pull request**. You will not be asked about this one again.

Merging updates the public page within a few minutes. More help is in `policies/README.md`."""


def quote(rows, mark, most=12):
    out = [f"{mark} {r[:500].replace('`', chr(39))}" for r in rows[:most]]
    return out + ([f"{mark} (and {len(rows) - most} more lines)"] if len(rows) > most else [])


def plain(s):
    """Text from outside, safe to show in a pull request."""
    return re.sub(r"[`<>\[\]|*]", "", " ".join(str(s).split())).replace("@", "(at)").strip()


def date_findings(policies, texts, day):
    out = []
    for p in policies:
        if p["On the page"] != "yes" or not p.get("Ends"):
            continue
        ends, f = build.as_date(p, "Ends"), p["file"]
        when = build.long_date(ends)
        if ends < day:
            out.append({"slug": stem(p), "reason": f"ended-{ends}", "ended": True, "title": f"Ended {when}: {p['Name']}",
                        "files": {f: field(texts[f], "On the page", "no")},
                        "body": f"The end date in this entry, {when}, has passed. The page already says so. This proposal takes the entry off the page and keeps its file.\n\nSource: {p['Link']}\n\n"
                        + HOW.format(right="**It has ended:** merge.") + "\n\nIf it was extended, set **On the page** back to `yes`, correct **Ends** and the summary, and merge."})
        elif (ends - day).days <= WARN_DAYS:
            out.append({"slug": stem(p), "reason": f"ending-{ends}", "title": f"Ends {when}: {p['Name']}",
                        "files": {f: field(texts[f], "Last checked", day.isoformat())},
                        "body": f"This entry ends in {(ends - day).days} days. Check whether it has been extended or replaced.\n\nSource: {p['Link']}\n\n"
                        + HOW.format(right=f"**It still ends on {when}:** merge. This only records that it was looked at today.")})
    return out


def source_findings(policies, texts, memory, answers, day):
    """Compares each source with last time. Returns proposals; a proposal carries the new memory to save once it is open."""
    out = []
    for p in policies:
        src = p["Link"]
        if p["On the page"] != "yes" or src not in answers:
            continue
        f, a, was = p["file"], answers[src], memory.get(src, {})
        checked = {f: field(texts[f], "Last checked", day.isoformat())}
        now = {k: v for k, v in was.items() if k not in ("down_since", "blocked")}
        if "blocked" in a:
            memory[src] = {**now, "blocked": a["blocked"]}
            continue
        if "gone" in a or "down" in a:
            since = was.get("down_since") or day.isoformat()
            memory[src] = {**now, "down_since": since}
            if "gone" in a or (day - date.fromisoformat(since)).days >= 7:
                out.append({"slug": stem(p), "reason": f"link-{p['Last checked']}", "title": f"Source not found: {p['Name']}", "files": checked,
                            "body": f"The source of this entry could not be opened ({a.get('gone') or a.get('down')}):\n\n{src}\n\nFind the new address, and check that the policy itself has not changed.\n\n"
                            + HOW.format(right="**It opens for you:** merge.")})
            continue
        new = {"lines": a["ok"]} if "ok" in a else {"file": a["file"]}
        if "lines" in was and "lines" in new:
            minus, plus = difference(was["lines"], new["lines"])
            changed = bool(minus or plus)
            detail = "~~~diff\n" + "\n".join(quote(minus, "-") + quote(plus, "+")).replace("~~~", "") + "\n~~~\n\nLines with `-` were there last time. Lines with `+` are new."
        else:
            changed = "file" in was and "file" in new and was["file"] != new["file"]
            detail = "The source is a file, such as a PDF, so the check can only tell that it was replaced, not what changed in it."
        if not changed:
            memory[src] = new
            continue
        memory[src] = now
        mark = hashlib.sha256(json.dumps(new).encode()).hexdigest()[:8]
        out.append({"slug": stem(p), "reason": f"source-{mark}", "title": f"Source changed: {p['Name']}", "files": checked, "remember": {src: new},
                    "body": f"The source of this entry has changed since the last check:\n\n{src}\n\n{detail}\n\nMany changes to a source do not change the policy. Compare them with the summary:\n\n> {p['Summary']}\n\n"
                    + HOW.format(right="**The entry is still right:** merge. This only records that it was looked at today.")})
    return out


def new_findings(policies, feed, memory, day):
    """New laws and final rules in the public policy feed. The first run only notes what is already there."""
    first, seen = "seen" not in memory, set(memory.get("seen", []))
    names = {d["id"]: d["label"] for d in feed["domains"] + feed["connected_systems"]}
    have, out = {p["Link"].rstrip("/") for p in policies}, []
    number = max((int(m.group()) for p in policies if (m := re.match(r"\d+", p["file"]))), default=0)
    for i in sorted(feed["items"], key=lambda i: i["date"]):
        if i.get("status") not in ("Enacted", "Final rule") or i["id"] in seen or not str(i.get("source_url", "")).startswith("https://"):
            continue
        if first or i["source_url"].rstrip("/") in have:
            seen.add(i["id"])
            continue
        number += 10
        title, when = plain(i["title"])[:200], build.long_date(date.fromisoformat(i["date"]))
        where = "; ".join(names[s] for s in (i.get("domain_ids") or []) + (i.get("system_ids") or []) if s in names)
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50].strip("-")
        law = i["type"] == "bill"
        text = "\n".join([
            f"Name: {title}", f"Level: {'State' if i['jurisdiction'] == 'Alabama' else 'Federal'}", f"Type: {'Law' if law else 'Rule'}",
            f"In effect since: {build.TODO}", "Ends:", f"Link: {i['source_url']}", f"Systems: {where or build.TODO}",
            f"Last checked: {day.isoformat()}", "On the page: yes", "", f"{build.TODO}: one to three plain sentences on what it does and who it affects.", ""])
        out.append({"slug": f"new-{i['id']}", "reason": "", "title": f"{'New law' if law else 'New final rule'}: {title[:150]}",
                    "files": {f"{number:03d}-{slug}.txt": text}, "seen": i["id"],
                    "body": f"The daily policy feed lists this as **{i['status'].lower()}** on {when}:\n\n{i['source_url']}\n\nThe feed picks items by keyword, so many will not belong on the list.\n\n"
                    f"- **It belongs on the list:** open **Files changed**, press **…** beside the file and choose **Edit file**. Replace each `{build.TODO}` and check the name and the systems, which were suggested by keyword. Commit to this same branch, then merge.\n"
                    f"- **It does not belong:** press **Close pull request**. You will not be asked about it again.\n\nIf it is merged with `{build.TODO}` left in it, it stays off the page until that is filled in. More help is in `policies/README.md`."})
    memory["seen"] = sorted(seen)
    return out


def amended_findings(policies, texts, feed, memory, day):
    """New Alabama laws that name a Code section an entry is about. The first run only notes what is already there."""
    if "laws" not in feed:
        return []
    first, seen, out = "laws" not in memory, set(memory.get("laws", [])), []
    for law in feed["laws"]:
        for p in policies:
            hit = [c for c in law["code"] if any(fnmatchcase(c, s) for s in build.sections(p))]
            key = f"{law['id']} {stem(p)}"
            if not hit or key in seen or p["On the page"] != "yes" or law["source_url"] == p["Link"]:
                continue
            if first:
                seen.add(key)
                continue
            out.append({"slug": stem(p), "reason": f"law-{law['id']}", "title": f"New law may change: {p['Name']}", "law": key,
                        "files": {p["file"]: field(texts[p["file"]], "Last checked", day.isoformat())},
                        "body": f"A new Alabama law names Code of Alabama {', '.join(hit)}, which this entry is about:\n\n{plain(law['title'])}\n{law['source_url']}\n\nCompare it with the summary:\n\n> {p['Summary']}\n\n"
                        + HOW.format(right="**The entry is still right:** merge. This only records that it was looked at today.")})
    memory["laws"] = sorted(seen)
    return out


def old_findings(policies, texts, memory, busy, day):
    """One proposal for all entries that are due for a look by a person."""
    due = []
    for p in policies:
        if p["On the page"] != "yes" or p["file"] in busy:
            continue
        why = memory.get(p["Link"], {}).get("blocked")
        if (day - build.as_date(p, "Last checked")).days > (HAND_DAYS if why else ALL_DAYS):
            due.append((p, why))
    if not due:
        return []
    rows = "\n".join(f"- [ ] {p['Name']}: {p['Link']}" + (f" ({why})" if why else "") for p, why in due)
    return [{"slug": "by-hand", "reason": day.isoformat(), "title": f"Check by hand: {len(due)} polic{'y' if len(due) == 1 else 'ies'}",
             "files": {p["file"]: field(texts[p["file"]], "Last checked", day.isoformat()) for p, _ in due},
             "body": f"These entries have not been looked at for a while, or their sources cannot be read automatically. Open each link and compare it with the entry.\n\n{rows}\n\n"
             + HOW.format(right="**All still right:** merge. This records that they were looked at today.")}]


# ---------------------------------------------------------------- GitHub

def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, cwd=kw.pop("cwd", ROOT), **kw).stdout


def branch_of(x):
    return "policy/" + x["slug"] + ("/" + x["reason"] if x["reason"] else "")


def history():
    """Proposals made before, open or not, and the policy files that open ones touch."""
    run("gh", "label", "create", LABEL, "--force", "--color", "2B5C8A", "--description", "Proposed by the weekly policy list check")
    prs = json.loads(run("gh", "pr", "list", "--state", "all", "--label", LABEL, "--limit", "1000", "--json", "number,state,headRefName"))
    prs = [p for p in prs if p["headRefName"].startswith("policy/")]
    issues = json.loads(run("gh", "issue", "list", "--state", "all", "--limit", "1000", "--label", LABEL, "--json", "number,state,body"))
    done, busy = {}, {}
    for p in prs:
        done[p["headRefName"]] = p["state"]
        if p["state"] == "OPEN":
            for f in json.loads(run("gh", "pr", "view", str(p["number"]), "--json", "files"))["files"]:
                busy.setdefault(Path(f["path"]).name, []).append(("pr", p["number"], p["headRefName"]))
    for i in issues:
        m = re.search(r"<!-- policy-branch: (\S+) files: (.*?) -->", i["body"])
        if m and m.group(1) not in done:
            done[m.group(1)] = i["state"]
            if i["state"] == "OPEN":
                for f in m.group(2).split():
                    busy.setdefault(f, []).append(("issue", i["number"], m.group(1)))
    return done, busy


def push_files(branch, start, files, message, folder=""):
    """Commits files on top of `start` (or on an empty branch) and pushes them as `branch`."""
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp) / "w"
        run("git", "worktree", "add", "--detach", str(w), start)
        try:
            for name, text in files.items():
                (w / folder / name).write_text(text, encoding="utf-8")
                run("git", "add", str(Path(folder) / name), cwd=w)
            run("git", "commit", "-m", message, cwd=w)
            run("git", "push", "--force", "origin", f"HEAD:refs/heads/{branch}", cwd=w)
        finally:
            run("git", "worktree", "remove", "--force", str(w))


def propose(x):
    """A pull request, or an issue with a one-press link if this repository does not let GitHub Actions open them."""
    branch, repo = branch_of(x), os.environ["GITHUB_REPOSITORY"]
    push_files(branch, "HEAD", x["files"], x["title"][:200], "policies")
    try:
        print(run("gh", "pr", "create", "--base", "main", "--head", branch, "--title", x["title"], "--body", x["body"], "--label", LABEL).strip())
        return
    except subprocess.CalledProcessError as e:
        if "not permitted to create" not in e.stderr:
            raise
    body = (f"**To see and approve this change, [open it as a pull request](https://github.com/{repo}/compare/main...{branch}?expand=1), then press Create pull request.** "
            f"Close this issue when you are done.\n\n{x['body']}\n\n<!-- policy-branch: {branch} files: {' '.join(x['files'])} -->")
    link = run("gh", "issue", "create", "--title", x["title"], "--body", body, "--label", LABEL).strip()
    print(link)
    # A pull request emails the person in CODEOWNERS by itself; an issue has to be assigned to them.
    owners = ROOT / ".github" / "CODEOWNERS"
    for who in re.findall(r"(?m)^/policies/.*?@([\w-]+)\s*$", owners.read_text() if owners.exists() else ""):
        subprocess.run(["gh", "issue", "edit", link, "--add-assignee", who], cwd=ROOT, capture_output=True, check=False)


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
    commit = run("git", "commit-tree", tree, "-m", "What each policy source said at the last check").strip()
    run("git", "push", "--force", "origin", f"{commit}:refs/heads/{MEMORY}")


def settle(memory, x):
    """Once something has been proposed, it is not proposed again."""
    memory.update(x.get("remember", {}))
    for key, box in (("seen", "seen"), ("law", "laws")):
        if x.get(key):
            memory[box] = sorted({*memory[box], x[key]})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    dry, day = ap.parse_args().dry_run, build.today()
    labels = build.labels_in(build.PAGE.read_text(encoding="utf-8"))
    texts = {f.name: f.read_text(encoding="utf-8").replace("\r\n", "\n") for f in sorted(build.FOLDER.glob("*.txt"))}
    every = [build.parse(t, n) for n, t in texts.items()]
    policies = [p for p in every if build.check(p, labels)]
    summary, trouble = [], []
    for p in every:
        if p not in policies:
            summary.append(f"- Not on the page until it is filled in: {p['file']}")
    memory = {} if dry else recall()
    done, busy = ({}, {}) if dry else history()

    answers = {}
    for p in policies:
        if p["On the page"] == "yes":
            a = answers[p["Link"]] = read(p["Link"])
            state = next(iter(a))
            print(f"{state:8}{p['file']}: {len(a['ok'])} lines" if state == "ok" else f"{state:8}{p['file']}: {a[state]}")
            if state == "blocked":
                also = ", but new laws that name its Code sections are caught" if p.get("Code sections") else ""
                summary.append(f"- The source has to be opened by hand: {p['Name']} ({a[state]}){also}")
            time.sleep(1)
    if not any("ok" in a for a in answers.values()):
        print("::error::No source page could be read, so nothing was compared.")
        return 1
    try:
        with urllib.request.urlopen(urllib.request.Request(FEED, headers={"User-Agent": AGENT}), timeout=60) as r:
            feed = json.load(r)
        if (day - date.fromisoformat(feed["checked_at"][:10])).days > 7:
            trouble.append("The daily policy feed has not been updated for over a week. See the policy-watch repository.")
        news = amended_findings(policies, texts, feed, memory, day) + new_findings(policies, feed, memory, day)
    except Exception as e:  # noqa: BLE001 - the other checks should still count
        trouble.append(f"The daily policy feed could not be read ({type(e).__name__}).")
        news = []

    found = date_findings(policies, texts, day) + source_findings(policies, texts, memory, answers, day) + news
    opened = 0
    for step in (found, None):
        # Entries due for a look come last, and only if nothing else is open for them.
        for x in step if step is not None else old_findings(policies, texts, memory, busy, day):
            branch, mine = branch_of(x), [b for f in x["files"] for b in busy.get(f, [])]
            if branch in done:
                settle(memory, x)
                continue
            if x.get("ended"):  # the date has passed, so the earlier "ends soon" question is out of date
                for kind, n, old in [b for b in mine if "/ending-" in b[2]]:
                    run("gh", kind, "close", str(n), "--comment", f"Replaced by a newer proposal: {x['title']}")
                mine = [b for b in mine if "/ending-" not in b[2]]
            if mine or opened >= MOST:
                summary.append(f"- Waiting for an open proposal first: {x['title']}" if mine else f"- Waiting for next week: {x['title']}")
                continue
            opened += 1
            summary.append(f"- Proposed: {x['title']}")
            if dry:
                print(f"\n=== {branch}\n{x['title']}\n{x['body']}\n--- {json.dumps(x['files'], ensure_ascii=False)[:1500]}")
            else:
                try:
                    propose(x)
                except subprocess.CalledProcessError as e:
                    trouble.append(f"Could not open: {x['title']} ({(e.stderr or '').strip()[:300]})")
                    continue
            for f in x["files"]:
                busy.setdefault(f, []).append(("new", 0, branch))
            settle(memory, x)
    if not dry:
        remember(memory)
    report = f"## Policy list check, {build.long_date(day)}\n\n{len(answers)} source pages, {opened} proposals.\n\n" + "\n".join(summary) + "\n"
    print("\n" + report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report)
    for t in trouble:
        print(f"::error::{t}")
    return 1 if trouble else 0


if __name__ == "__main__":
    sys.exit(main())
