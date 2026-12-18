import contextlib
import csv
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone

from helpers import ROOT, Sandbox, fixture

sys.path.insert(0, ROOT)
import report  # noqa: E402

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


def md(a, notes=(), team_min=1, argv=()):
    return report.render_md(a, notes, team_min, argv)


def csvt(a, notes=(), team_min=1, argv=()):
    return report.render_csv(a, notes, team_min, argv)


def ev(who, skill, origin, day=16, n=1, team="platform"):
    return [{"event": "skill_used", "distinct_id": who, "timestamp": "2026-12-%02dT10:00:00.000Z" % day,
             "properties": {"skill": skill, "skill_origin": origin, "team": team, "event_id": "%s-%s-%d-%d" % (who, skill, day, i)}}
            for i in range(n)]


def loaded(who, names, day=15, team="platform"):
    return {"event": "skills_loaded", "distinct_id": who, "timestamp": "2026-12-%02dT09:00:00.000Z" % day,
            "properties": {"team": team, "skills": [{"name": n, "hash": "x", "source": "plugin", "skill_origin": o}
                                                    for n, o in names], "skill_names": [n for n, _ in names]}}


def accept_rec(email, acc, rej, day="2026-12-15", actor="user_actor"):
    return {"date": day, "actor": {"type": actor, "email_address": email},
            "tool_actions": {"edit_tool": {"accepted": acc, "rejected": rej}, "write_tool": {"accepted": 0, "rejected": 0}}}


class ReportBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, name, obj, lines=False):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as f:
            if lines:
                f.write("\n".join(json.dumps(x) for x in obj))
            else:
                f.write(obj if isinstance(obj, str) else json.dumps(obj))
        return p

    def run_report(self, events, **kw):
        evs, _ = report.normalise(events)
        return report.analyse(evs, end=NOW, **kw)


class Flags(ReportBase):
    def test_shared_one_user(self):
        a = self.run_report(ev("ann@x.test", "deploy", "company", n=3) + ev("bob@x.test", "lint", "personal"))
        self.assertEqual(len(a["flags"]), 1)
        self.assertEqual(a["flags"][0], "deploy is shared but only ann@x.test uses it.")
        step = "\n".join(report.signal_lines(1, a["signals"][0]))
        self.assertIn("Could you show it to the team?", step)
        self.assertIn("move it to your personal skills", step)
        self.assertIn("Can help: ann@x.test", step)

    def test_shared_one_user_needs_two_active_people(self):
        self.assertEqual(self.run_report(ev("ann@x.test", "deploy", "third_party"))["flags"], [])

    def test_shared_two_users_no_flag(self):
        a = self.run_report(ev("ann@x.test", "deploy", "company") + ev("bob@x.test", "deploy", "company"))
        self.assertEqual(a["flags"], [])

    def test_loaded_never_used(self):
        evs = [loaded("ann@x.test", [("rev", "company")]), loaded("bob@x.test", [("rev", "company")])]
        a = self.run_report(evs + ev("ann@x.test", "other", "personal"))
        self.assertEqual(len(a["flags"]), 1)
        self.assertIn("rev is loaded for 2 people and nobody used it", a["flags"][0])
        self.assertIn("Claude picks a skill by its description", a["signals"][0]["message"])

    def test_loaded_by_one_or_used_no_flag(self):
        a = self.run_report([loaded("ann@x.test", [("rev", "company")])] + ev("ann@x.test", "o", "personal"))
        self.assertEqual(a["flags"], [])
        evs = [loaded("ann@x.test", [("rev", "company")]), loaded("bob@x.test", [("rev", "company")])]
        a = self.run_report(evs + ev("ann@x.test", "rev", "company") + ev("bob@x.test", "rev", "company"))
        self.assertEqual(a["flags"], [])

    def test_loaded_is_union_of_all_events(self):
        # each skills_loaded event lists the skills of one repo, so an older one still counts
        evs = [loaded("ann@x.test", [("rev", "company")], day=10), loaded("ann@x.test", [("other", "company")], day=15),
               loaded("bob@x.test", [("rev", "company")])]
        a = self.run_report(evs + ev("bob@x.test", "z", "personal"))
        self.assertEqual(a["loaded"]["rev"], {"ann@x.test", "bob@x.test"})
        self.assertEqual(a["loaded"]["other"], {"ann@x.test"})
        self.assertIn("rev is loaded for 2 people and nobody used it", a["flags"][0])

    def test_loaded_outside_lookback_ignored(self):
        old = loaded("ann@x.test", [("rev", "company")], day=15)
        old["timestamp"] = "2026-10-01T09:00:00.000Z"
        a = self.run_report([old, loaded("bob@x.test", [("rev", "company")])] + ev("bob@x.test", "z", "personal"))
        self.assertEqual(a["loaded"]["rev"], {"bob@x.test"})

    def test_third_party_shared_needs_two_who_have_it(self):
        one = ev("ann@x.test", "deploy", "third_party", n=3) + ev("bob@x.test", "lint", "personal")
        self.assertEqual(self.run_report(one + [loaded("ann@x.test", [("deploy", "third_party")])])["flags"], [])
        self.assertEqual(self.run_report(one)["flags"], [])  # no skills_loaded data at all
        two = one + [loaded("ann@x.test", [("deploy", "third_party")]), loaded("bob@x.test", [("deploy", "third_party")])]
        a3 = self.run_report(two)
        flags = a3["flags"]
        self.assertEqual(len(flags), 1)
        self.assertIn("deploy is a third-party skill that 2 people installed and only ann@x.test uses.", flags[0])
        self.assertIn("you can remove it", a3["signals"][0]["message"])
        self.assertNotIn("personal skills", a3["signals"][0]["message"])

    def test_company_shared_rule_unchanged_without_loaded_data(self):
        a = self.run_report(ev("ann@x.test", "deploy", "company") + ev("bob@x.test", "lint", "personal"))
        self.assertIn("move it to your personal skills", a["signals"][0]["message"])

    def test_personal_worth_sharing(self):
        evs = ev("ann@x.test", "mine", "personal", n=5) + ev("bob@x.test", "mine2", "personal", n=4)
        self.assertEqual(self.run_report(evs)["flags"], [])  # never in the owner view
        a = self.run_report(evs, view="me", me="ann@x.test")
        self.assertEqual(len(a["flags"]), 1)
        self.assertIn("You used your personal skill mine 5 times", a["flags"][0])
        self.assertEqual(a["signals"][0]["lesson"][0], "Teach Claude your way of working using skills")
        self.assertEqual(self.run_report(evs, view="me", me="bob@x.test")["flags"], [])

    def test_accept_rate(self):
        recs = [accept_rec("hi@x.test", 60, 0), accept_rec("hi@x.test", 40, 1, day="2026-12-16"),
                accept_rec("ok@x.test", 40, 10), accept_rec("few@x.test", 10, 0)]
        path = self.write("acc.json", {"data": recs})
        acc, bad = report.read_accept_rates(path)
        self.assertEqual((acc["hi@x.test"], bad), ((100, 1), 0))
        a = self.run_report([], accept=acc)
        self.assertEqual(len(a["flags"]), 1)
        self.assertIn("hi@x.test accepts 99% of Claude's edits (100 of 101 decisions)", a["flags"][0])
        self.assertIn("Auto-accept modes also give this result", a["flags"][0])
        a = self.run_report([], accept=acc, accept_threshold=0.5, accept_min=10)
        self.assertEqual(len(a["flags"]), 3)

    def test_accept_rate_malformed(self):
        recs = [{"actor": {"type": "api_actor", "api_key_name": "k"}, "tool_actions": {"edit_tool": {"accepted": 50, "rejected": 0}}},
                {"actor": {"email_address": "b@x.test"}}, "junk", None, 5,
                {"actor": {"email_address": "c@x.test"}, "tool_actions": {"edit_tool": {"accepted": "9", "rejected": None},
                                                                          "multi_edit_tool": "x", "write_tool": {"accepted": True, "rejected": -3}}},
                accept_rec("Good@X.test", 30, 0)]
        acc, bad = report.read_accept_rates(self.write("a.json", recs))
        self.assertEqual(acc, {"c@x.test": (0, 0), "good@x.test": (30, 0)})
        self.assertEqual(bad, 5)
        self.assertEqual(report.read_accept_rates(self.write("b.json", {"nothing": 1})), ({}, 0))
        self.assertEqual(self.run_report([], accept=acc)["flags"][0].split(" accepts")[0], "good@x.test")

    def test_accept_with_team_only_team_members(self):
        acc = {"ann@x.test": (50, 0), "zed@other.test": (50, 0)}
        a = self.run_report(ev("ann@x.test", "s", "personal"), accept=acc, team="platform")
        self.assertEqual(len(a["flags"]), 1)
        self.assertIn("ann@x.test", a["flags"][0])

    def test_accept_with_team_and_hashed_identities_says_so(self):
        hashed = ev("a1b2c3d4", "s", "personal") + ev("e5f6a7b8", "t", "personal")
        a = self.run_report(hashed, accept={"ann@x.test": (50, 0)}, team="platform")
        self.assertEqual(a["flags"], [])
        text = md(a)
        self.assertIn("keyed by email and the events are not (identity mode hashed_email)", text)
        self.assertIn("keyed by email", csvt(a))
        # no note when there is no accept file, no --team, or a match
        self.assertEqual(self.run_report(hashed, team="platform")["notes"], [])
        self.assertEqual(self.run_report(hashed, accept={"ann@x.test": (50, 0)})["notes"], [])
        ok = self.run_report(ev("ann@x.test", "s", "personal"), accept={"ann@x.test": (50, 0)}, team="platform")
        self.assertEqual(ok["notes"], [])

    def test_top_three_most_useful_first(self):
        evs = []
        for i in range(4):
            evs += ev("p%d@x.test" % i, "sh%d" % i, "company", n=2)
        evs += ev("q@x.test", "mine", "personal", n=9)
        a = self.run_report(evs, accept={"hi@x.test": (50, 0)})
        self.assertEqual(len(a["flags"]), 5)  # 4 shared, 1 accept
        self.assertEqual(len(a["top"]), 3)
        text = md(a)
        head = text.split("## Who")[0]
        self.assertEqual(len([l for l in head.splitlines() if l[:3] in ("1. ", "2. ", "3. ", "4. ", "5. ")]), 3)
        self.assertIn("hi@x.test", text.split("1. ")[1].splitlines()[0])  # accept rate first
        self.assertIn("2 more signals not shown", text)

    def test_none(self):
        text = md(self.run_report(ev("ann@x.test", "s", "personal")))
        self.assertIn("Nothing to flag this week.", text)


class Tables(ReportBase):
    def test_pivot_and_skills_table(self):
        evs = (ev("ann@x.test", "a", "company", n=3) + ev("bob@x.test", "a", "company", n=2) + ev("bob@x.test", "b", "personal")
               + [loaded("ann@x.test", [("a", "company"), ("c", "company")])])
        a = self.run_report(evs)
        head, rows = report.pivot(a)
        self.assertEqual(head, ["Person", "a", "b", "Total"])
        self.assertEqual(rows, [["ann@x.test", 3, 0, 3], ["bob@x.test", 2, 1, 3], ["Total", 5, 1, 6]])
        head, rows = report.skills_table(a)
        self.assertEqual(rows[0], ["a", "company", 2, 5, 1])
        self.assertIn(["c", "company", 0, 0, 1], rows)
        text = md(a)
        self.assertLess(text.index("What to do this week"), text.index("Who used which skill"))
        self.assertLess(text.index("Who used which skill"), text.index("## Skills"))

    def test_column_cap_and_other(self):
        evs = []
        for i in range(15):
            evs += ev("ann@x.test", "s%02d" % i, "personal", n=20 - i)
        head, rows = report.pivot(self.run_report(evs))
        self.assertEqual(len(head), 1 + 12 + 1 + 1)
        self.assertEqual(head[1], "s00")
        self.assertEqual(head[-2:], ["other", "Total"])
        self.assertEqual(rows[0][-2], (20 - 12) + (20 - 13) + (20 - 14))

    def test_window_and_team(self):
        old = ev("old@x.test", "a", "personal", day=1)
        evs = old + ev("ann@x.test", "a", "personal") + ev("zed@x.test", "b", "personal", team="other")
        a = self.run_report(evs, team="platform")
        self.assertEqual(a["active"], ["ann@x.test"])
        self.assertEqual(a["order"], ["a"])
        self.assertEqual(self.run_report(evs, days=30)["active"], ["ann@x.test", "old@x.test", "zed@x.test"])

    def test_duplicates_by_event_id_and_origin_pick(self):
        e = ev("ann@x.test", "a", "unknown")[0]
        a = self.run_report([e, dict(e)] + ev("ann@x.test", "a", "company", n=1)[:0])
        self.assertEqual(a["total"]["a"], 1)
        a = self.run_report(ev("ann@x.test", "a", "unknown", n=3) + ev("ann@x.test", "a", "third_party", n=1, day=15))
        self.assertEqual(a["origin"]["a"], "third_party")

    def test_csv(self):
        a = self.run_report(ev("ann@x.test", "a", "company", n=2) + ev("bob@x.test", "b", "personal"))
        text = csvt(a)
        self.assertIn("# What to do this week", text)
        self.assertIn("Person,a,Personal skill uses,Total", text)
        self.assertNotIn("b,", text.split("# Who used")[1].split("# Skills")[0].splitlines()[2])
        self.assertIn("Skill,Origin,People who used it,Total uses,People who have it loaded", text)

    def test_csv_cells_cannot_be_formulas(self):
        for bad in ("=1+1", "+1", "-1", "@SUM(A1)"):
            self.assertEqual(report._csv_cell(bad), "'" + bad)
        self.assertEqual((report._csv_cell("deploy"), report._csv_cell(3), report._csv_cell("")), ("deploy", 3, ""))
        a = self.run_report(ev("ann@x.test", "@sum", "company") + ev("bob@x.test", "-cmd", "company"))
        a["origin"]["=cmd"] = "company"
        a["total"]["=cmd"] = 0
        a["order"].append("=cmd")
        rows = list(csv.reader(io.StringIO(csvt(a))))
        cells = [c for r in rows for c in r]
        self.assertIn("'@sum", cells)
        self.assertIn("'-cmd", cells)
        self.assertIn("'=cmd", cells)
        self.assertFalse([c for c in cells if c[:1] in ("=", "@", "+", "-")])

    def test_plurals(self):
        a = self.run_report(ev("ann@x.test", "s", "personal", day=17), days=1)
        text = md(a)
        self.assertIn("(1 day). 1 person active.", text)
        self.assertEqual((report.plural(1, "event"), report.plural(2, "event"), report.plural(0, "person", "people"),
                          report.plural(1, "person", "people")), ("1 event", "2 events", "0 people", "1 person"))
        a = self.run_report(ev("ann@x.test", "s", "personal", n=5), accept={"hi@x.test": (1, 0)}, accept_min=1)
        self.assertIn("(1 of 1 decision)", md(a))
        self.assertIn("5 times", md(self.run_report(ev("ann@x.test", "s", "personal", n=5), view="me", me="ann@x.test")))

    def test_timestamps(self):
        for v in ("2026-12-16T10:00:00Z", "2026-12-16T10:00:00.123456+00:00", "2026-12-16 10:00:00", "2026-12-16T12:00:00+02:00"):
            self.assertEqual(report.parse_ts(v).replace(microsecond=0), datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc), v)
        self.assertIsNone(report.parse_ts("garbage"))
        self.assertIsNone(report.parse_ts(None))


class Inputs(ReportBase):
    EVS = ev("ann@x.test", "deploy", "company", n=2) + ev("bob@x.test", "mine", "personal", n=1)

    def cli(self, *args, **kw):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = report.main(list(args) + ([] if "--team-min" in args else ["--team-min", "1"]), now=NOW, **kw)
        return rc, out.getvalue(), err.getvalue()

    def test_three_formats(self):
        for name, p in (("array", self.write("a.json", self.EVS)),
                        ("lines", self.write("l.jsonl", self.EVS, lines=True)),
                        ("wrapped", self.write("w.json", {"results": self.EVS}))):
            rc, out, _ = self.cli("--events", p)
            self.assertEqual(rc, 0, name)
            self.assertIn("deploy is shared but only ann@x.test uses it", out, name)

    def test_query_export_rows(self):
        rows = [[e["event"], e["distinct_id"], e["timestamp"], e["properties"]["skill"], e["properties"]["skill_origin"],
                 None, None, "platform", e["properties"]["event_id"]] for e in self.EVS]
        p = self.write("q.json", {"columns": list(report.COLUMNS), "results": rows})
        rc, out, _ = self.cli("--events", p)
        self.assertIn("deploy is shared but only ann@x.test", out)

    def test_plugin_dry_run_file(self):
        sb = Sandbox(user_config={"company_marketplaces": ["mk"]})
        self.addCleanup(sb.close)
        sb.write_skill("user", "mine")
        f = fixture("pretool_skill")
        f["tool_input"]["skill"] = "mine"
        sb.run("", stdin=json.dumps(f), USAGE_DRY_RUN="1")
        sb.run("session_start_startup", USAGE_DRY_RUN="1")
        evs, skipped = report.read_events(sb.dry_file())
        self.assertEqual((len(evs), skipped), (3, 0))
        a = report.analyse(evs, days=40000, end=datetime(2100, 1, 1, tzinfo=timezone.utc))  # events carry the real clock
        self.assertEqual(report.skills_table(a)[1], [["mine", "personal", 1, 1, 1]])
        self.assertEqual(self.cli("--events", sb.dry_file())[0], 0)

    def test_untrusted_names_dropped_and_counted(self):
        good = ev("ann@x.test", "deploy", "company")[0]

        def mk(who="ann@x.test", skill="deploy", origin="company", team="platform"):
            e = json.loads(json.dumps(good))
            e["distinct_id"] = who
            e["properties"].update(skill=skill, skill_origin=origin, team=team)
            return e
        bad = [mk(skill="x\n[click](http://evil.test)"), mk(skill="a b"), mk(skill="x" * 101), mk(skill=5),
               mk(who="ann\n@x.test"), mk(who="a b"), mk(who=""), mk(who="[l](http://e)@x"),
               mk(team="p\nq"), mk(team="[t](u)")]
        loaded_bad = loaded("ann@x.test", [("fine", "company"), ("bad\nname", "company")])
        events, skipped = report.normalise([good] + bad + [loaded_bad])
        self.assertEqual((len(events), skipped), (1, len(bad) + 1))
        # an unknown origin becomes "unknown" and the event is kept
        events, skipped = report.normalise([mk(origin="evil")])
        self.assertEqual((events[0]["props"]["skill_origin"], skipped), ("unknown", 0))
        p = self.write("m.json", [good] + bad)
        rc, out, _ = self.cli("--events", p)
        self.assertEqual(rc, 0)
        self.assertIn("%d events could not be read and were skipped." % len(bad), out)
        self.assertNotIn("evil.test", out)
        rc, out, _ = self.cli("--events", self.write("n.json", [good, bad[0]]))
        self.assertIn("1 event could not be read and was skipped.", out)

    def test_accept_emails_checked(self):
        recs = [accept_rec("ok@x.test", 5, 0), accept_rec("bad name@x.test", 5, 0), accept_rec("[a](http://e)@x.test", 5, 0)]
        acc, bad = report.read_accept_rates(self.write("a.json", recs))
        self.assertEqual((list(acc), bad), (["ok@x.test"], 2))
        rc, out, _ = self.cli("--events", self.write("e.json", self.EVS), "--accept-rates", self.write("b.json", recs))
        self.assertIn("2 Claude analytics records could not be read and were skipped.", out)

    def test_bad_lines_skipped_and_noted(self):
        p = self.write("m.jsonl", json.dumps(self.EVS[0]) + "\nnot json\n" + json.dumps({"event": "x"}) + "\n")
        rc, out, _ = self.cli("--events", p)
        self.assertEqual(rc, 0)
        self.assertIn("2 events could not be read", out)

    def test_missing_file_and_out_and_csv(self):
        self.assertEqual(self.cli("--events", os.path.join(self.tmp, "nope.json"))[0], 1)
        o = os.path.join(self.tmp, "r.csv")
        rc, out, _ = self.cli("--events", self.write("a.json", self.EVS), "--format", "csv", "--out", o)
        self.assertEqual((rc, out), (0, ""))
        with open(o) as f:
            self.assertIn("Person,deploy,Personal skill uses,Total", f.read())

    def test_accept_file_via_cli(self):
        acc = self.write("acc.json", [accept_rec("hi@x.test", 99, 1)])
        rc, out, _ = self.cli("--events", self.write("a.json", self.EVS), "--accept-rates", acc)
        self.assertIn("hi@x.test accepts 99%", out)
        rc, out, _ = self.cli("--events", self.write("a.json", self.EVS), "--accept-rates", acc, "--accept-threshold", "1.0")
        self.assertNotIn("hi@x.test", out)


class Fetch(ReportBase):
    def test_stubbed_fetch(self):
        calls = []

        def post(host, project, key, query):
            calls.append((host, project, key, query))
            return {"columns": list(report.COLUMNS), "results": [
                ["skill_used", "ann@x.test", "2026-12-16T10:00:00Z", "deploy", "company", None, None, "platform", "e1"],
                ["skill_used", "bob@x.test", "2026-12-16T10:00:00Z", "mine", "personal", None, None, "platform", "e2"],
                ["skills_loaded", "bob@x.test", "2026-12-15T10:00:00Z", None, None, '["deploy"]',
                 '[{"name": "deploy", "skill_origin": "company"}]', "platform", "e3"]]}
        evs, skipped = report.fetch_posthog("https://us.posthog.com", "123", "KEY", 7, "platform", post=post)
        self.assertEqual((len(evs), skipped, calls[0][:3]), (3, 0, ("https://us.posthog.com", "123", "KEY")))
        self.assertIn("INTERVAL 7 DAY", calls[0][3])
        self.assertIn("properties.team = 'platform'", calls[0][3])
        a = report.analyse(evs, end=NOW)
        self.assertEqual(a["loaded"]["deploy"], {"bob@x.test"})
        self.assertEqual(len(a["flags"]), 1)

    def test_main_posthog_uses_env_key_and_never_prints_it(self):
        seen = {}
        orig = report.post_query
        report.post_query = lambda host, pid, key, q, timeout=60: seen.update(key=key) or {"columns": [], "results": []}
        self.addCleanup(setattr, report, "post_query", orig)
        os.environ["POSTHOG_PERSONAL_API_KEY"] = "phx_SECRET"
        self.addCleanup(os.environ.pop, "POSTHOG_PERSONAL_API_KEY", None)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = report.main(["--posthog", "--project-id", "1"], now=NOW)
        self.assertEqual((rc, seen["key"]), (0, "phx_SECRET"))
        self.assertNotIn("SECRET", out.getvalue() + err.getvalue())

    def test_host_check(self):
        for ok in ("https://us.posthog.com", "https://localhost", "http://localhost", "http://localhost:8000",
                   "http://127.0.0.1:8000", "http://[::1]:8000"):
            self.assertTrue(report.host_allowed(ok), ok)
        for bad in ("http://localhost.evil.com", "http://127.0.0.1.evil.com", "http://evil.test", "ftp://localhost",
                    "http://localhost@evil.com", "us.posthog.com", "https://", "", "http://[::1"):
            self.assertFalse(report.host_allowed(bad), bad)
        called = []
        with self.assertRaises(ValueError):
            report.fetch_posthog("http://localhost.evil.com", "1", "k", 7, post=lambda *a: called.append(a) or {})
        self.assertEqual(called, [])
        os.environ["POSTHOG_PERSONAL_API_KEY"] = "k"
        self.addCleanup(os.environ.pop, "POSTHOG_PERSONAL_API_KEY", None)
        orig = report.post_query
        report.post_query = lambda *a, **k: called.append(a) or {}
        self.addCleanup(setattr, report, "post_query", orig)
        with contextlib.redirect_stderr(io.StringIO()):
            rc = report.main(["--posthog", "--project-id", "1", "--host", "http://localhost.evil.com"], now=NOW)
        self.assertEqual((rc, called), (1, []))

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            report.build_query(7, "x'; DROP")
        with self.assertRaises(ValueError):
            report.fetch_posthog("http://evil.test", "1", "k", 7, post=lambda *a: {})
        with self.assertRaises(ValueError):
            report.fetch_posthog("https://us.posthog.com", "1/../2", "k", 7, post=lambda *a: {})
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            os.environ.pop("POSTHOG_PERSONAL_API_KEY", None)
            report.main(["--posthog", "--project-id", "1"])


if __name__ == "__main__":
    unittest.main()
