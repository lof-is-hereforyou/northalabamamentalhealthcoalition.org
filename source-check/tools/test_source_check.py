"""python3 -m unittest discover -s source-check/tools     (no network)"""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citations  # noqa: E402
import source_check as c  # noqa: E402

A, B = "https://a.example/report-2025.pdf", "https://b.example/page"
PAGE = f"""<main><section id="figures"><div class="fr" role="row"><h3>Supported housing</h3><div role="cell"><b class="lbl">Alabama</b>
<p>259 people in 2025.</p><span class="src"><a href="{A}">Agency, 2025</a></span></div></div></section>
<section id="local"><p>WellStone runs an early psychosis program in Huntsville for young adults. <span class="src"><a href="{B}">Agency</a></span></p>
<ul id="policy-list"><li><a href="https://law.example/">A law with its own weekly check</a></li></ul>
<a href="https://littleorangefish.org/">Little Orange Fish, the host of this site</a></section></main>"""
DAY = date(2027, 2, 5)
ENTRY = {"Name": "Agency report", "We use": "2025", "Find": "report-2025", "Next edition": "2026", "Look from": "2027-06", "Where": "https://a.example/"}


def said():
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "supports.html").write_text(PAGE, encoding="utf-8")
        return c.statements(Path(t))


def look(memory, a, b, day=DAY):
    return c.look(said(), memory, day, lambda u: {A: a, B: b}[u], wait=0)


class Pages(unittest.TestCase):
    def test_finds_the_words_beside_each_source(self):
        s = said()
        self.assertEqual(set(s), {A, B})
        self.assertEqual((s[A][0]["text"], s[A][0]["place"], s[A][0]["id"], s[A][0]["label"]), ("259 people in 2025.", "Supported housing", "figures", "Agency, 2025"))

    def test_the_real_pages_and_list(self):
        s = c.statements()
        self.assertGreater(len(s), 150)
        self.assertTrue(any(x["place"].startswith("Systems map: ") for xs in s.values() for x in xs))
        entries, wrong = c.yearly(c.YEARLY.read_text(encoding="utf-8"))
        self.assertEqual(wrong, [])
        self.assertGreater(len(entries), 5)


class Sources(unittest.TestCase):
    one, two = {"ok": ["In 2025 there were 259 people in supported housing."]}, {"ok": ["WellStone runs a program for early psychosis in Huntsville.", "News: a fair on Friday"]}

    def test_first_run_only_remembers(self):
        found, fresh = look({}, self.one, self.two)
        self.assertEqual((found["changed"], found["broken"], found["read"]), ([], [], 2))
        self.assertEqual(fresh[A]["figures"], ["259"])
        found, _ = look(fresh, self.one, self.two)
        self.assertEqual((found["changed"], found["other"]), ([], []))

    def test_a_figure_that_left(self):
        _, fresh = look({}, self.one, self.two)
        found, _ = look(fresh, {"ok": ["In 2026 there were 301 people in supported housing."]}, self.two)
        self.assertEqual(found["changed"][0][0], A)
        self.assertEqual(found["changed"][0][1]["figures"], ["259"])

    def test_changes_elsewhere_on_a_page_stay_out_of_the_issue(self):
        _, fresh = look({}, self.one, self.two)
        found, _ = look(fresh, self.one, {"ok": [self.two["ok"][0], "News: a picnic on Monday"]})
        self.assertEqual((found["changed"], found["other"]), ([], [B]))
        found, _ = look(fresh, self.one, {"ok": ["This program has closed.", "News: a fair on Friday"]})
        self.assertEqual(found["changed"][0][0], B)

    def test_broken_now_down_later(self):
        found, fresh = look({}, {"gone": "error 404"}, {"down": "timeout"})
        self.assertEqual([u for u, _ in found["broken"]], [A])
        found, _ = look(fresh, self.one, {"down": "timeout"}, date(2027, 3, 5))
        self.assertEqual([u for u, _ in found["broken"]], [B])

    def test_blocked_keeps_what_was_known(self):
        _, fresh = look({}, self.one, self.two)
        found, later = look(fresh, {"blocked": "error 403"}, self.two)
        self.assertEqual((found["hand"], later[A]), ([A], fresh[A]))


class Yearly(unittest.TestCase):
    def test_mistakes_are_named(self):
        for bad, word in (("Look from: soon", "year-month"), ("Lok from: 2027-01", "not understood"), ("", "add")):
            text = "\n".join(f"{k}: {v}" for k, v in ENTRY.items() if k != "Look from") + "\n" + bad
            self.assertIn(word, " ".join(c.yearly(text)[1]))

    def test_due_by_month_or_because_it_is_out(self):
        nothing = lambda u: {"gone": "error 404"}  # noqa: E731
        self.assertEqual(c.editions([ENTRY], said(), nothing, DAY), ([], []))
        self.assertEqual(len(c.editions([ENTRY], said(), nothing, date(2027, 6, 5))[0]), 1)
        early = {**ENTRY, "Try": "https://a.example/report-2026.pdf"}
        self.assertTrue(c.editions([early], said(), lambda u: {"file": "x"}, DAY)[0][0]["out"])
        self.assertFalse(c.editions([early], said(), nothing, DAY)[0])
        self.assertIn("no page links", c.editions([{**ENTRY, "Find": "zzz"}], said(), nothing, DAY)[1][0])


class Citations(unittest.TestCase):
    def test_statements_without_a_source_are_listed(self):
        page = PAGE.replace("<ul id", "<div><h3>Clinics</h3><p>Two clinics charge little.</p><p>No waiting list was found.</p></div><ul id")
        self.assertEqual([x["text"] for x in c.read_page("supports.html", page) if not x["url"]], ["Two clinics charge little."])

    def test_history_says_when_words_came_and_went(self):
        old, new = c.read_page("supports.html", PAGE), c.read_page("supports.html", PAGE.replace("259 people in 2025", "301 people in 2026"))
        now, past = citations.history([("aaa", "2026-12-30", "1.0", old), ("bbb", "2027-02-01", "1.1", new)])
        self.assertEqual([(r["Statement"], r["Since version"], r["Removed in version"]) for r in past], [("259 people in 2025.", "1.0 (aaa)", "1.1 (bbb)")])
        self.assertIn(("301 people in 2026.", "1.1 (bbb)"), [(r["Statement"], r["Since version"]) for r in now])
        self.assertEqual(len(now), 2)

    def test_a_date_that_passed_moves_to_the_history(self):
        pages = {"Workforce": "workforce.html"}
        d = c.build_dates.parse(f"Name: Opens\nDate: 2027-02-02\nSystems: All\nSource: Agency {A}\n\nIt opens.\n", "x.txt", pages)
        steps = [("aaa", "2027-01-01", "1.0", [], [(d, pages)])]
        now, past = citations.history(citations.expire(steps, date(2027, 2, 2)))
        self.assertEqual(([r["Statement"] for r in now], past), (["It opens."], []))
        now, past = citations.history(citations.expire(steps, date(2027, 3, 5)))
        self.assertEqual((now, [r["Removed on"] for r in past]), ([], ["2027-02-03"]))


class Issue(unittest.TestCase):
    def write(self, found=None, due=(), wrong=(), day=DAY, **kw):
        return c.write(day, list(due), {"broken": [], "changed": [], "other": [], "hand": [], **(found or {})}, said(), list(wrong), "o/r", **kw)

    def test_the_review_comes_even_when_the_sources_are_fine(self):
        title, body = self.write({"other": [B], "hand": [A]}, review="Look for new dates")
        self.assertEqual(title, "Monthly review, February 2027: new dates")
        self.assertIn("Look for new dates", body)
        self.assertIn("Nothing needs a look this month", body)

    def test_says_what_to_do_and_where(self):
        title, body = self.write({"broken": [(A, "error 404")]}, due=[{**ENTRY, "out": True, "Try": "https://a.example/n", "uses": said()[A]}])
        self.assertEqual(title, "Monthly review, February 2027: new dates, 1 new edition to look for, 1 broken link")
        for w in ("It is out", "259 people in 2025.", "supports.html#figures", "error 404", "Close issue"):
            self.assertIn(w, body)

    def test_by_hand_in_january_and_long_lists_are_cut(self):
        self.assertIn("1 source to open by hand", self.write({"hand": [A]}, day=date(2027, 1, 5))[0])
        self.assertLess(len(self.write(wrong=["x" * 250] * 400)[1]), 65000)


if __name__ == "__main__":
    unittest.main()
