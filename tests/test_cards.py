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

    def test_no_cap_when_no_day_dwarfs_the_rest(self):
        # 2026-12-02: highest 62, next 32: the axis keeps the highest day
        series = github_activity.extract_days(load("github-contributions-2026-12-02.json"), self.today)
        self.assertEqual(github_activity.axis_max([c for _, c in series]), 62)
        self.assertNotIn("Axis capped", self.render())

    def test_axis_max(self):
        self.assertEqual(github_activity.axis_max([472, 171, 98, 0]), 171)
        self.assertEqual(github_activity.axis_max([427, 171]), 427)        # exactly 2.5 times: not capped
        self.assertEqual(github_activity.axis_max([55, 23, 15]), 55)       # 2.4 times: not capped
        self.assertEqual(github_activity.axis_max([2000, 700, 200, 50, 10]), 50)
        self.assertEqual(github_activity.axis_max([9000, 3000, 1000, 300, 100, 30]), 300)   # at most 3 days capped
        self.assertEqual(github_activity.axis_max([5, 0, 0]), 5)
        self.assertEqual(github_activity.axis_max([40, 1, 0]), 10)
        self.assertEqual(github_activity.axis_max([0, 0]), 0)

    def test_missing_days_are_zero(self):
        payload = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {"weeks": []}}}}}
        series = github_activity.extract_days(payload, self.today)
        self.assertEqual([c for _, c in series], [0] * 30)


class CappedActivityTest(unittest.TestCase):
    # 2026-12-07: 472 contributions (445 commits in one repository), next highest day 171
    today = datetime.date(2026, 12, 10)

    def render(self):
        return github_activity.render(load("github-contributions-2026-12-10.json"), self.today)

    def test_golden(self):
        self.assertEqual(self.render(), gold("github-activity-capped.svg"))

    def test_peak_is_capped_and_labelled(self):
        svg = self.render()
        self.assertIn(">472</text>", svg)
        self.assertIn("Axis capped at 200", svg)
        self.assertIn(">200</text>", svg)
        self.assertNotIn(">400</text>", svg)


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
