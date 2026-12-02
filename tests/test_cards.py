import datetime
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import github_activity  # noqa: E402
import tokscale_machines  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures")
GOLD = os.path.join(ROOT, "tests", "golden")
LAPTOP = "dev_b081c3f447b348458313cc5e62adf075"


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


class MachinesTest(unittest.TestCase):
    def one(self):
        return load("tokscale-devices-2026-12-02-one-device.json")

    def two(self):
        # Derived from the real response: a second device not in the label map.
        payload = self.one()
        second = dict(payload["devices"][0], deviceKey="dev_other", customName="Box <&> \"1\"",
                      totalTokens=1234567, totalCost=12.5, lastSubmittedAt="2026-12-01T23:30:00.000Z")
        payload["devices"] = [second, payload["devices"][0]]
        return payload

    def test_golden_one_device(self):
        svg = tokscale_machines.render(self.one(), {LAPTOP: "Laptop"})
        self.assertEqual(svg, gold("tokscale-machines-one.svg"))

    def test_golden_two_devices(self):
        svg = tokscale_machines.render(self.two(), {LAPTOP: "Laptop"})
        self.assertEqual(svg, gold("tokscale-machines-two.svg"))

    def test_order_and_labels(self):
        rows = tokscale_machines.ordered(self.two()["devices"], {LAPTOP: "Laptop"})
        self.assertEqual([r[0] for r in rows], ["Laptop", 'Box <&> "1"'])

    def test_order_follows_label_map(self):
        devices = self.two()["devices"]
        labels = {LAPTOP: "Laptop", "dev_other": "Netcup"}
        rows = tokscale_machines.ordered(devices, labels)
        self.assertEqual([r[0] for r in rows], ["Laptop", "Netcup"])

    def test_display_name_fallback(self):
        payload = self.one()
        rows = tokscale_machines.ordered(payload["devices"], {})
        self.assertEqual(rows[0][0], "Unnamed device")

    def test_xml_escaped(self):
        svg = tokscale_machines.render(self.two(), {LAPTOP: "Laptop"})
        self.assertIn("Box &lt;&amp;&gt; \"1\"", svg)

    def test_date_converted_to_utc(self):
        self.assertEqual(tokscale_machines.fmt_date("2026-12-01T23:30:00+02:00"), "Dec 1, 2026")
        self.assertEqual(tokscale_machines.fmt_date("2026-12-01T01:30:00+02:00"), "Nov 30, 2026")

    def test_formats(self):
        self.assertEqual(tokscale_machines.fmt_tokens(139903062444), "139.9B")
        self.assertEqual(tokscale_machines.fmt_cost(53407.1139), "$53.4K")
        self.assertEqual(tokscale_machines.fmt_cost(12.5), "$12.50")

    def test_repo_labels_file(self):
        self.assertEqual(tokscale_machines.load_labels()[LAPTOP], "Laptop")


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
