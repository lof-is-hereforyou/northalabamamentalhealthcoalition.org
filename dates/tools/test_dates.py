"""python3 -m unittest discover -s dates/tools     (no network)"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dates as b  # noqa: E402
import check_dates as c  # noqa: E402

PAGES = {"Workforce": "workforce.html", "Courts, police and jails": "courts.html"}
FILE = """Name: Session opens
Date: 2027-02-02
Systems: Workforce; Courts, police and jails
Source: Alabama & Co, 2026 https://a.example/?a=1&b=2
Source: Second https://b.example/
When it passes: Add the last day.

The session opens.

For Workforce: Rates are
decided.
For Courts, police and jails: Beds are funded.
"""


def one(text=FILE):
    return b.parse(text, "x.txt", PAGES)


class Dates(unittest.TestCase):
    def test_the_real_list(self):
        out = b.write(b.PAGES, b.today())
        self.assertEqual(len(out), 13)
        for text in out.values():
            self.assertEqual(text.count('data-built="dates"'), 1)

    def test_words_for_each_page(self):
        d = one()
        self.assertEqual(b.words(d, "Workforce"), "The session opens. Rates are decided.")
        self.assertEqual(b.words(d, "Courts, police and jails"), "The session opens. Beds are funded.")
        got = b.block([d], "Workforce")
        self.assertIn('<dt>February 2, 2027</dt>', got)
        self.assertIn('<a href="https://a.example/?a=1&amp;b=2" target="_blank" rel="noopener">Alabama &amp; Co, 2026</a>; <a', got)

    def test_shows_on_its_day_and_is_gone_the_next(self):
        d = one()
        self.assertEqual(b.ahead([d], date(2027, 2, 2)), [d])
        self.assertEqual(b.ahead([d], date(2027, 2, 3)), [])
        self.assertEqual(b.block([], "Workforce"), b.NONE)

    def test_words_instead_of_a_day(self):
        self.assertEqual(b.shown(one(FILE.replace("Systems:", "Shown as: October 2027\nSystems:", 1))), "October 2027")

    def test_all_systems(self):
        self.assertEqual(one(FILE.replace("Systems: Workforce; Courts, police and jails", "Systems: All"))["systems"], list(PAGES))

    def test_mistakes_name_the_file(self):
        for old, new in (("2027-02-02", "Feb 2"), ("Name:", "Nmae:"), ("https://b.", "http://b."), ("Systems: Workforce", "Systems: Workers"),
                         ("Systems: Workforce; ", "Systems: "), ("The session opens.\n\nFor Workforce: Rates are\ndecided.\n", ""), ("Date: 2027-02-02\n", "")):
            with self.assertRaises(b.Mistake, msg=new) as e:
                one(FILE.replace(old, new, 1))
            self.assertIn("x.txt", str(e.exception))

    def test_asks_once_and_again_after_a_new_date(self):
        d = one()
        self.assertEqual(c.passed([d], date(2027, 2, 2), ""), [])
        new = c.passed([d], date(2027, 2, 3), "")
        self.assertEqual(new, [d])
        title, body = c.write(new, "o/r")
        self.assertEqual(title, "Date passed: Session opens")
        self.assertIn("edit/main/dates/x.txt", body)
        self.assertIn("Add the last day.", body)
        self.assertEqual(c.passed([d], date(2027, 2, 4), body), [])
        later = one(FILE.replace("2027-02-02", "2027-05-17"))
        self.assertEqual(c.passed([later], date(2027, 5, 18), body), [later])


if __name__ == "__main__":
    unittest.main()
