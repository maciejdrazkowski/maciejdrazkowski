import datetime
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import github_activity  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures")
GOLD = os.path.join(ROOT, "tests", "golden")


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


def gold(name):
    with open(os.path.join(GOLD, name), encoding="utf-8") as f:
        return f.read()


class ActivityTest(unittest.TestCase):
    today = datetime.date(2026, 12, 2)

    def render(self):
        return github_activity.render(load("github-contributions-2026-12-02.json"), self.today)

    def test_golden(self):
        self.assertEqual(self.render(), gold("github-activity.svg"))

    def test_thirty_days_and_window(self):
        series = github_activity.extract_days(load("github-contributions-2026-12-02.json"), self.today)
        self.assertEqual(len(series), 30)
        self.assertEqual(series[0][0], datetime.date(2026, 11, 3))
        self.assertEqual(series[-1][0], self.today)

    def test_integer_ticks(self):
        self.assertEqual(github_activity.y_ticks(62), [0, 20, 40, 60, 80])
        self.assertEqual(github_activity.y_ticks(0), [0, 1])
        self.assertEqual(github_activity.y_ticks(3), [0, 1, 2, 3])

    def test_missing_days_are_zero(self):
        payload = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {"weeks": []}}}}}
        series = github_activity.extract_days(payload, self.today)
        self.assertEqual([c for _, c in series], [0] * 30)


class ValidXmlTest(unittest.TestCase):
    def test_golden_files_parse(self):
        import xml.dom.minidom
        for name in os.listdir(GOLD):
            xml.dom.minidom.parse(os.path.join(GOLD, name))

    def test_uses_own_tempdir(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.svg")
            with open(p, "w") as f:
                f.write(github_activity.render(load("github-contributions-2026-12-02.json"), datetime.date(2026, 12, 2)))
            self.assertGreater(os.path.getsize(p), 100)


if __name__ == "__main__":
    unittest.main()
