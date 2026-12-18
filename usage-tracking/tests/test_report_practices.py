"""Report additions from Anthropic's claude.dev posts: cache hit rate and the bypass-mode nudge."""
import sys
import unittest

from helpers import ROOT
from test_report import ReportBase
from test_report_numbers import model, started, summ

sys.path.insert(0, ROOT)
import report  # noqa: E402

POST = "https://claude.dev/blog/rethinking-claude-code-best-practices/"


def kind(a, k):
    return [x for x in a["signals"] if x["kind"] == k]


class CacheHitRate(unittest.TestCase):
    def test_reads_over_all_input(self):
        p = {"models": {"m": [1000, 500, 8000, 1000]}}
        self.assertAlmostEqual(report._cache_hit(p), 0.8)
        self.assertEqual(report._fmt(report._cache_hit(p), "pct"), "80%")

    def test_no_tokens_is_none(self):
        self.assertIsNone(report._cache_hit({"models": {}}))
        self.assertEqual(report._fmt(None, "pct"), "n/a")

    def test_the_metric_is_listed(self):
        self.assertIn("Cache hit rate (approx.)", [m[0] for m in report.METRICS])


class BypassSignal(ReportBase):
    def week(self, n=2, mode="bypassPermissions", who="a@x.test", d0=11):
        evs = []
        for i in range(n):
            evs += [started(who, d0 + i, i), summ(who, d0 + i, eid="b%s%d-%d" % (who[0], d0, i), permission_mode=mode,
                                                  models=[model()])]
        return evs

    def test_personal_view_names_you_and_links_the_post(self):
        a = self.run_report(self.week(), view="me", me="a@x.test")
        s = kind(a, "bypass")
        self.assertEqual(len(s), 1)
        text = "\n".join(report.signal_lines(1, s[0]))
        self.assertIn("2 sessions", text)
        self.assertIn("auto mode", text)
        self.assertIn(POST, text)

    def test_owner_view_counts_people_and_names_nobody(self):
        evs = self.week() + self.week(who="b@x.test") + self.week(who="c@x.test", mode="default")
        s = kind(self.run_report(evs), "bypass")
        self.assertEqual(len(s), 1)
        self.assertIn("2 people", s[0]["label"])
        text = "\n".join(report.signal_lines(1, s[0]))
        self.assertNotIn("a@x.test", text)
        self.assertNotIn("b@x.test", text)

    def test_one_session_or_auto_mode_is_quiet(self):
        self.assertEqual(kind(self.run_report(self.week(1), view="me", me="a@x.test"), "bypass"), [])
        self.assertEqual(kind(self.run_report(self.week(3, mode="auto"), view="me", me="a@x.test"), "bypass"), [])

    def test_closes_when_the_next_week_has_no_bypass(self):
        a = self.run_report(self.week(d0=4) + self.week(2, mode="auto"), view="me", me="a@x.test")
        self.assertIn("bypass", [t["kind"] for t in a["prev"]["top"]])
        states = [st for st, label in report.closure_lines(a)[1] if "permission checks" in label]
        self.assertEqual(states, ["Closed"])
        still = self.run_report(self.week(d0=4) + self.week(2), view="me", me="a@x.test")
        states = [st for st, label in report.closure_lines(still)[1] if "permission checks" in label]
        self.assertEqual(states, ["Still open"])


if __name__ == "__main__":
    unittest.main()
