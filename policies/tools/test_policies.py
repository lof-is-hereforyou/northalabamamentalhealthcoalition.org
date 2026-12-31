"""python3 -m unittest discover -s policies/tools     (no network)"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import check  # noqa: E402

LABELS = {"Workforce": "workforce", "Courts, police and jails": "courts-police-and-jails"}
FILE = """Name: Example & Sons decree
Level: Federal
Type: Court order
In effect since: 2018
Ends: 2027-01-31
Link: https://example.org/case?a=1&b=2
Code sections: 22-52-*
Systems: Workforce; Courts, police and jails
Last checked: 2026-12-30
On the page: yes

One line.
And <another>.
"""
NAME = "010-example.txt"
TEXTS = {NAME: FILE}
FEED = {"checked_at": "2027-01-04T10:00:00+00:00", "domains": [{"id": "workforce", "label": "Workforce"}], "connected_systems": [], "laws": [],
        "items": [{"id": "al-bill-9", "title": "SB9: Beds @someone `x`", "source_url": "https://legiscan.com/AL/bill/SB9/2027", "date": "2027-01-02",
                   "type": "bill", "jurisdiction": "Alabama", "status": "Enacted", "domain_ids": ["workforce"], "system_ids": []},
                  {"id": "fr-1", "title": "Only proposed", "source_url": "https://www.federalregister.gov/x", "date": "2027-01-02",
                   "type": "rule", "jurisdiction": "Federal", "status": "Proposed rule", "domain_ids": [], "system_ids": []}]}


def one(text=FILE):
    return build.parse(text, NAME)


class Files(unittest.TestCase):
    def test_the_real_list(self):
        page = build.PAGE.read_text(encoding="utf-8")
        labels = build.labels_in(page)
        self.assertEqual(len(labels), 13)
        for p in build.load():
            build.check(p, labels)
        self.assertIn('id="policy-list"', build.build(page, build.load(), build.today()))

    def test_mistakes_name_the_file(self):
        for old, new in (("Level: Federal", "Level: Country"), ("2027-01-31", "Jan 31"), ("https:", "http:"), ("Workforce;", "Workers;"),
                         ("Name:", "Nmae:"), ("22-52-*", "Title 22"), ("On the page: yes", "On the page: maybe"), ("Type: Court order", "Type: Order")):
            with self.assertRaises(build.Mistake) as e:
                build.check(one(FILE.replace(old, new)), LABELS)
            self.assertIn(NAME, str(e.exception))

    def test_fill_in_is_held_back(self):
        self.assertFalse(build.check(one(FILE.replace("2018", build.TODO)), LABELS))

    def test_row_is_escaped(self):
        r = build.row(one(), LABELS, date(2027, 1, 31))
        self.assertIn("Example &amp; Sons", r)
        self.assertIn("One line. And &lt;another&gt;.", r)
        self.assertIn('data-kind="court" data-systems="workforce courts-police-and-jails"', r)
        self.assertNotIn("has passed", r)
        self.assertIn("has passed", build.row(one(), LABELS, date(2027, 2, 1)))

    def test_start_date_turns_over(self):
        p = one(FILE.replace("In effect since: 2018", "Starts: 2027-01-01"))
        self.assertIn(">Starts January 1, 2027<", build.row(p, LABELS, date(2026, 12, 31)))
        self.assertIn(">January 1, 2027<", build.row(p, LABELS, date(2027, 1, 1)))


class Checks(unittest.TestCase):
    def test_dates(self):
        f = lambda d: check.date_findings([one()], TEXTS, d)  # noqa: E731
        self.assertEqual(f(date(2026, 12, 1)), [])
        self.assertIn("Last checked: 2027-01-04", f(date(2027, 1, 4))[0]["files"][NAME])
        self.assertIn("On the page: no", f(date(2027, 2, 1))[0]["files"][NAME])

    def test_source_change(self):
        p, m, u = one(), {}, one()["Link"]
        go = lambda a, d=date(2027, 1, 4): check.source_findings([p], TEXTS, m, {u: a}, d)  # noqa: E731
        self.assertEqual(go({"ok": ["old line"]}), [])         # the first look only remembers
        self.assertEqual(go({"ok": ["old line"]}), [])
        self.assertEqual(go({"blocked": "no"}), [])
        self.assertEqual(go({"file": "abc"}), [])               # read another way: not a change
        self.assertEqual(go({"ok": ["old line"]}), [])
        x = go({"ok": ["new line"]})[0]
        self.assertIn("- old line\n+ new line", x["body"])
        self.assertEqual(m[u]["lines"], ["old line"])           # kept until the proposal is open
        check.settle(m, x)
        self.assertEqual(go({"ok": ["new line"]}), [])

    def test_missing_source(self):
        m, u = {}, one()["Link"]
        go = lambda a, d: check.source_findings([one()], TEXTS, m, {u: a}, d)  # noqa: E731
        self.assertEqual(go({"down": "timeout"}, date(2027, 1, 4)), [])   # one bad day is not news
        self.assertEqual(len(go({"down": "timeout"}, date(2027, 1, 11))), 1)
        self.assertEqual(len(go({"gone": "error 404"}, date(2027, 1, 11))), 1)

    def test_new_items(self):
        day, m = date(2027, 1, 4), {}
        self.assertEqual(check.new_findings([one()], FEED, m, day), [])   # the first run only remembers
        x = check.new_findings([one()], FEED, {"seen": []}, day)
        self.assertEqual(len(x), 1)
        name, text = next(iter(x[0]["files"].items()))
        self.assertTrue(name.startswith("020-sb9-beds"))
        self.assertNotIn("@", text)
        self.assertFalse(build.check(build.parse(text, name), LABELS))

    def test_amended_law(self):
        day, laws = date(2027, 1, 4), [{"id": "al-bill-7", "title": "HB7: Consent", "source_url": "https://legiscan.com/x", "date": "2027-01-02", "code": ["22-52-10.4"]}]
        self.assertEqual(check.amended_findings([one()], TEXTS, {**FEED, "laws": laws}, {}, day), [])
        m = {"laws": []}
        x = check.amended_findings([one()], TEXTS, {**FEED, "laws": laws}, m, day)[0]
        check.settle(m, x)
        self.assertEqual(check.amended_findings([one()], TEXTS, {**FEED, "laws": laws}, m, day), [])
        laws[0]["code"] = ["22-5-1"]
        self.assertEqual(check.amended_findings([one()], TEXTS, {**FEED, "laws": laws}, {"laws": []}, day), [])

    def test_by_hand(self):
        m = {one()["Link"]: {"blocked": "error 403"}}
        self.assertEqual(check.old_findings([one()], TEXTS, m, {}, date(2027, 3, 1)), [])
        self.assertEqual(len(check.old_findings([one()], TEXTS, m, {}, date(2027, 4, 5))), 1)
        self.assertEqual(check.old_findings([one()], TEXTS, m, {NAME: [1]}, date(2027, 4, 5)), [])
        self.assertEqual(check.old_findings([one()], TEXTS, {}, {}, date(2027, 4, 5)), [])

    def test_page_text(self):
        got = check.lines(b"<nav>" + b"menu " * 20 + b"</nav><main><p>" + b"The rule applies to every provider in the state. " * 9 + b"</p><p>Last updated on Monday, the fourth of January</p></main>", "text/html")
        self.assertEqual(len(got), 1)
        self.assertEqual(check.lines(b"Next page\neffective December 14, 2026.", "text/plain"), ["effective December 14, 2026."])


GH = r'''#!/usr/bin/env python3
import json, os, sys
box, a = os.environ["GH_BOX"], sys.argv[1:]
db = json.load(open(box))
opt = lambda n: a[a.index(n) + 1]
if a[1] == "list":
    print(json.dumps(db[a[0]]))
elif a[1] == "view":
    print(json.dumps({"files": [{"path": "policies/" + f} for f in db["files"]]}))
elif a[1] == "create" and a[0] != "label":
    if a[0] == "pr" and db["refuse"]:
        sys.exit("pull request create failed: GraphQL: GitHub Actions is not permitted to create or approve pull requests (createPullRequest)")
    db[a[0]].append({"number": len(db["pr"]) + len(db["issue"]) + 1, "state": "OPEN", "body": opt("--body"), "title": opt("--title"), "headRefName": opt("--head") if a[0] == "pr" else ""})
elif a[1] == "close":
    [x.update(state="CLOSED") for x in db[a[0]] if str(x["number"]) == a[2]]
json.dump(db, open(box, "w"))
'''


class WholeRun(unittest.TestCase):
    """The real program against a scratch repository and a stand-in for GitHub."""

    def test_propose_once_then_replace(self):
        for refuse in (False, True):
            with self.subTest(refuse=refuse), tempfile.TemporaryDirectory() as t:
                t = Path(t)
                sh = lambda *c, d=t / "site": subprocess.run(c, cwd=d, check=True, capture_output=True, text=True).stdout  # noqa: E731
                sh("git", "init", "-q", "--bare", "remote.git", d=t)
                sh("git", "clone", "-q", "remote.git", "site", d=t)
                (t / "site/policies").mkdir()
                (t / "site/policies" / NAME).write_text(FILE)
                (t / "gh").write_text(GH)
                (t / "gh").chmod(0o755)
                (t / "box").write_text(json.dumps({"pr": [], "issue": [], "files": [NAME], "refuse": refuse}))
                for k, v in (("user.name", "t"), ("user.email", "t@example.org")):
                    sh("git", "config", k, v)
                sh("git", "add", "-A"), sh("git", "commit", "-qm", "x"), sh("git", "push", "-q", "origin", "HEAD:main")
                kind, box = "issue" if refuse else "pr", lambda: json.loads((t / "box").read_text())

                def go(day):
                    env = {"PATH": f"{t}:{os.environ['PATH']}", "GH_BOX": str(t / "box"), "GITHUB_REPOSITORY": "o/r", "GITHUB_STEP_SUMMARY": ""}
                    with mock.patch.dict(os.environ, env), mock.patch.object(check, "ROOT", t / "site"), mock.patch.object(build, "FOLDER", t / "site/policies"), \
                            mock.patch.object(build, "today", lambda: day), mock.patch.object(check, "read", lambda u: {"ok": ["a line"]}), \
                            mock.patch.object(check.time, "sleep"), mock.patch.object(check.urllib.request, "urlopen", lambda *a, **k: open(t / "feed")), \
                            mock.patch.object(sys, "argv", ["check.py"]), mock.patch("builtins.print"):
                        (t / "feed").write_text(json.dumps({**FEED, "checked_at": day.isoformat()}))
                        return check.main()
                with mock.patch.object(build, "labels_in", lambda page: LABELS):
                    self.assertEqual((go(date(2027, 1, 4)), go(date(2027, 1, 5))), (0, 0))
                    self.assertEqual([x["title"] for x in box()[kind]], ["Ends January 31, 2027: Example & Sons decree"])
                    self.assertEqual(go(date(2027, 2, 1)), 0)
                self.assertEqual([x["state"] for x in box()[kind]], ["CLOSED", "OPEN"])
                self.assertIn("On the page: no", sh("git", "show", f"policy/010-example/ended-2027-01-31:policies/{NAME}", d=t / "remote.git"))
                self.assertIn("a line", sh("git", "show", "policy-checks:memory.json", d=t / "remote.git"))
                self.assertEqual(sh("git", "show", f"main:policies/{NAME}", d=t / "remote.git"), FILE)  # the live list is untouched


if __name__ == "__main__":
    unittest.main()
