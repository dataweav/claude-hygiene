"""Owner and personal views of report.py: signals, top 3, closure, identity join, privacy."""
import contextlib
import io
import json
import re
import sys
import unittest

from helpers import ROOT
from test_report import NOW, ReportBase, ev, loaded, md, csvt

sys.path.insert(0, ROOT)
import report  # noqa: E402

ALLOWED = {
    "https://academy.claude.com/tutorials/the-4-ds-of-ai-fluency-behavioral-indicators",
    "https://academy.claude.com/tutorials/creating-your-first-skill",
    "https://academy.claude.com/use-cases/explore-what-claude-can-do-for-you",
    "https://academy.claude.com/tutorials/teach-claude-your-way-of-working-using-skills",
}
COSTS = "https://code.claude.com/docs/en/costs"


def rec(email, day, sessions=1, cents=0, acc=0, rej=0, actor="user_actor", models=True):
    r = {"date": day, "actor": {"type": actor, "email_address": email},
         "core_metrics": {"num_sessions": sessions, "lines_of_code": {"added": 1, "removed": 0}},
         "tool_actions": {"edit_tool": {"accepted": acc, "rejected": rej}}}
    if models:
        r["model_breakdown"] = [{"model": "m", "estimated_cost": {"amount": cents, "currency": "USD"}}]
    return r


def session(who, day=16, team="platform"):
    return {"event": "session_started", "distinct_id": who, "timestamp": "2026-12-%02dT08:00:00.000Z" % day,
            "properties": {"team": team, "event_id": "s-%s-%d" % (who, day)}}


class Views(ReportBase):
    def analytics(self, recs, **kw):
        out, bad = report.read_analytics(self.write("an.json", {"data": recs}))
        return out, bad

    def run_a(self, events, recs=(), **kw):
        an, _ = self.analytics(list(recs)) if recs else (None, 0)
        evs, _ = report.normalise(events)
        return report.analyse(evs, end=NOW, analytics=an, **kw)

    def kinds(self, a):
        return [s["kind"] for s in a["signals"]]

    def test_every_signal_has_two_parts_and_one_link(self):
        events = (ev("ann@x.test", "deploy", "company", n=3) + [session("ann@x.test"), session("bob@x.test")]
                  + ev("ann@x.test", "mine", "personal", n=5)
                  + [loaded("ann@x.test", [("rev", "company")]), loaded("bob@x.test", [("rev", "company")])])
        recs = [rec("hi@x.test", "2026-12-15", acc=60, rej=0), rec("hi@x.test", "2026-12-16", acc=40, rej=0, cents=9000),
                rec("low@x.test", "2026-12-05", sessions=6), rec("low@x.test", "2026-12-16", sessions=1)]
        for view, me in (("owner", ""), ("me", "ann@x.test"), ("me", "hi@x.test"), ("me", "low@x.test"), ("me", "bob@x.test")):
            a = self.run_a(events, recs, view=view, me=me)
            for i, s in enumerate(a["signals"]):
                text = "\n".join(report.signal_lines(i + 1, s))
                self.assertIn("What happened:", text)
                self.assertIn("Next step, a message to", text)
                urls = re.findall(r"https://\S+", text)
                self.assertEqual(len([u for u in urls if u in ALLOWED or u == COSTS]), len(urls))
                self.assertLessEqual(len(urls), 1, text)
                self.assertTrue(s["lesson"] or s["pointer"] or s["helper"], text)  # one link or pointer, or a helper
                self.assertFalse(s["lesson"] and s["pointer"], text)
        owner = self.run_a(events, recs)
        self.assertEqual(set(self.kinds(owner)), {"accept", "cost", "dropped", "nouse", "shared", "loaded"})

    def test_accept_owner_and_personal(self):
        recs = [rec("hi@x.test", "2026-12-15", acc=100, rej=0)]
        o = self.run_a([], recs)
        self.assertEqual(self.kinds(o), ["accept"])
        self.assertEqual(o["signals"][0]["lesson"][2], "https://academy.claude.com/tutorials/the-4-ds-of-ai-fluency-behavioral-indicators")
        self.assertIn("hi@x.test accepts 100%", o["flags"][0])
        self.assertIn("check with them first", o["flags"][0])
        self.assertEqual(self.kinds(self.run_a([], recs, view="me", me="hi@x.test")), ["accept"])
        self.assertEqual(self.run_a([], recs, view="me", me="other@x.test")["signals"], [])

    def test_cost_in_cents_and_per_active_day(self):
        # 2 active days, 7000 cents = $70 in total = $35 per active day: above $30
        high = [rec("big@x.test", "2026-12-14", cents=3500), rec("big@x.test", "2026-12-15", cents=3500)]
        # same total over 3 active days = about $23: no flag
        low = high + [rec("big@x.test", "2026-12-16", cents=0)]
        a = self.run_a([], high)
        self.assertEqual(self.kinds(a), ["cost"])
        s = a["signals"][0]
        self.assertIn("about $35 per active day (2 active days)", s["what"])
        self.assertIn("Check with them", s["what"])
        self.assertNotIn("overspend", s["what"].lower())
        self.assertIn(COSTS, s["pointer"])
        self.assertIsNone(s["lesson"])
        self.assertEqual(self.run_a([], low)["signals"], [])
        exact = [rec("e@x.test", "2026-12-15", cents=3000)]  # exactly $30 is not above
        self.assertEqual(self.run_a([], exact)["signals"], [])
        self.assertEqual(self.kinds(self.run_a([], high, view="me", me="big@x.test")), ["cost"])
        self.assertEqual(self.run_a([], high, view="me", me="x@x.test")["signals"], [])

    def test_api_actor_and_unreadable_records_skipped(self):
        recs = [rec("ci@x.test", "2026-12-15", acc=99, rej=0, actor="api_actor"),
                {"actor": {"type": "api_actor", "api_key_name": "k"}, "tool_actions": {}},
                {"actor": {"email_address": "bad"}}, "junk", rec("ok@x.test", "2026-12-15", sessions=2)]
        out, bad = self.analytics(recs)
        self.assertEqual(([r["email"] for r in out], bad), (["ok@x.test"], 4))

    def test_dropped_owner_counts_personal_names(self):
        recs = [rec("a@x.test", "2026-12-05", sessions=8), rec("a@x.test", "2026-12-16", sessions=4),   # exactly half
                rec("b@x.test", "2026-12-05", sessions=5), rec("b@x.test", "2026-12-16", sessions=3),   # not half
                rec("c@x.test", "2026-12-05", sessions=3)]                                              # too few before
        o = self.run_a([], recs)
        self.assertEqual(self.kinds(o), ["dropped"])
        s = o["signals"][0]
        self.assertEqual(s["what"], "1 person had half or fewer Claude Code sessions than the week before.")
        self.assertEqual(s["to"], "everyone")
        self.assertNotIn("a@x.test", "\n".join(report.signal_lines(1, s)))
        self.assertEqual(s["lesson"][0], "Explore what Claude can do for you")
        m = self.run_a([], recs, view="me", me="a@x.test")
        self.assertIn("You had 4 Claude Code sessions, down from 8", m["flags"][0])
        self.assertEqual(self.run_a([], recs, view="me", me="b@x.test")["signals"], [])

    def test_active_but_no_skill(self):
        events = [session("ann@x.test"), session("bob@x.test"), session("cy@x.test")] + ev("cy@x.test", "deploy", "company") \
            + ev("dee@x.test", "deploy", "company") + ev("dee@x.test", "deploy", "company", day=15)
        o = self.run_a(events)
        self.assertEqual(self.kinds(o), ["nouse"])
        s = o["signals"][0]
        self.assertEqual(s["what"], "2 people started Claude Code but used no skill.")
        self.assertEqual(s["to"], "everyone")
        self.assertEqual(s["lesson"][0], "Creating your first skill")
        self.assertEqual(s["helper"], "cy@x.test")  # a person who used a shared skill, alphabetical first
        text = "\n".join(report.signal_lines(1, s))
        self.assertNotIn("ann@x.test", text)
        self.assertNotIn("bob@x.test", text)
        m = self.run_a(events, view="me", me="bob@x.test")
        self.assertEqual(m["flags"], ["You used Claude Code this week but no skill."])
        self.assertEqual(self.run_a(events, view="me", me="cy@x.test")["signals"], [])

    def test_shared_and_loaded_in_both_views(self):
        events = (ev("ann@x.test", "deploy", "company", n=3) + ev("bob@x.test", "other", "company")
                  + ev("bob@x.test", "other", "company", day=15) + ev("ann@x.test", "other", "company")
                  + [loaded("ann@x.test", [("rev", "company")]), loaded("bob@x.test", [("rev", "company")])])
        o = self.run_a(events)
        self.assertEqual(sorted(self.kinds(o)), ["loaded", "shared"])
        shared = [s for s in o["signals"] if s["kind"] == "shared"][0]
        self.assertEqual(shared["helper"], "ann@x.test")
        self.assertEqual([s["lesson"][0] for s in o["signals"] if s["kind"] == "loaded"], ["Teach Claude your way of working using skills"])
        m = self.run_a(events, view="me", me="ann@x.test")
        self.assertIn("You are the only one who uses the shared skill deploy.", m["flags"])
        self.assertIn("rev is loaded for 2 people and nobody used it.", m["flags"])
        b = self.run_a(events, view="me", me="bob@x.test")
        self.assertNotIn("deploy", " ".join(b["flags"]))

    def test_personal_view_only_my_rows_and_skill_names(self):
        events = ev("ann@x.test", "mine", "personal", n=2) + ev("bob@x.test", "secret", "personal", n=3) \
            + ev("bob@x.test", "shared", "company")
        m = self.run_a(events, view="me", me="ann@x.test")
        text = md(m)
        self.assertIn("mine", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("bob@x.test", text)
        head, rows = report.pivot(m, "me")
        self.assertEqual((head, [r[0] for r in rows]), (["Person", "mine", "Total"], ["ann@x.test", "Total"]))
        self.assertTrue(text.split("## What")[0].count("Who sees what:") == 1)
        self.assertIn("about you only", text)

    def test_owner_output_holds_no_personal_skill_name(self):
        events = (ev("ann@x.test", "zq-private-one", "personal", n=9) + ev("bob@x.test", "zq-private-two", "personal", n=6)
                  + ev("ann@x.test", "team-deploy", "company", n=2) + [session("cy@x.test")]
                  + [loaded("cy@x.test", [("zq-private-three", "personal")])])
        # a week earlier ann used personal skills a lot too, so the closure lines have something to say
        events += ev("ann@x.test", "zq-private-one", "personal", n=9, day=8)
        recs = [rec("hi@x.test", "2026-12-15", acc=100, rej=0), rec("hi@x.test", "2026-12-08", acc=100, rej=0)]
        a = self.run_a(events, recs)
        outputs = [md(a), csvt(a), md(a, team_min=3)]
        for text in outputs:
            self.assertNotIn("zq-private", text)
        self.assertIn("3 personal or unknown skills are not listed", outputs[0])
        self.assertIn("team-deploy", outputs[0])
        for s in a["signals"] + (a["prev"]["signals"] if a["prev"] else []):
            self.assertNotIn("zq-private", s["what"] + s["message"] + s["label"])
        self.assertIn("Personal skill uses", outputs[0])
        self.assertEqual(report.pivot(a, "owner")[0][-2:], ["Personal skill uses", "Total"])
        self.assertTrue(outputs[0].count("Who sees what:") == 1)
        # and the personal skill is still visible to its owner in the personal view
        self.assertIn("zq-private-one", md(self.run_a(events, recs, view="me", me="ann@x.test")))

    def test_under_three_people_prints_only_the_note(self):
        events = ev("ann@x.test", "mine", "personal") + ev("bob@x.test", "deploy", "company")
        a = self.run_a(events)
        text = md(a, team_min=3, argv=["--events", "e.json", "--out", "x.md", "--team-min", "3"])
        self.assertIn("Fewer than 3 people were active", text)
        self.assertIn("python3 usage-tracking/report.py --events e.json --team-min 3 --me you@example.com", text)
        self.assertNotIn("## What to do", text)
        self.assertNotIn("| Person", text)
        self.assertNotIn("x.md", text)
        self.assertIn("## What to do", md(a, team_min=2))
        # analytics emails with sessions count as people too
        b = self.run_a(events, [rec("c@x.test", "2026-12-15", sessions=3)])
        self.assertEqual(b["n_people"], 3)
        self.assertIn("## What to do", md(b, team_min=3))
        self.assertIn("Fewer than 3 people", csvt(a, team_min=3, argv=["--events", "e.json"]))
        # personal view is never gated
        self.assertIn("## What to do", md(self.run_a(events, view="me", me="ann@x.test"), team_min=3))

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = report.main(list(args), now=NOW)
        return rc, out.getvalue(), err.getvalue()

    def test_options_alias_me_and_team_min(self):
        ev_path = self.write("e.json", ev("ann@x.test", "deploy", "company", n=2) + ev("bob@x.test", "mine", "personal"))
        an = self.write("an.json", [rec("hi@x.test", "2026-12-15", sessions=0, acc=99, rej=1)])
        outs = []
        for flag in ("--claude-analytics", "--accept-rates"):
            rc, out, _ = self.cli("--events", ev_path, flag, an, "--team-min", "1")
            self.assertEqual(rc, 0)
            self.assertIn("hi@x.test accepts 99%", out)
            outs.append(out)
        self.assertEqual(outs[0], outs[1])
        rc, out, _ = self.cli("--events", ev_path, "--claude-analytics", an)  # default team-min 3: only the note
        self.assertIn("Fewer than 3 people", out)
        self.assertIn("--me you@example.com", out)
        self.assertIn("--claude-analytics", out)
        rc, out, _ = self.cli("--events", ev_path, "--me", "bob@x.test")
        self.assertIn("about you only (bob@x.test)", out)
        self.assertIn("mine", out)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.cli("--events", ev_path, "--me", "nobody")

    def test_hashed_identity_join(self):
        h = report.email_hash("ann@x.test")
        self.assertEqual(h, report.email_hash("ann@x.test"))
        self.assertEqual(len(h), 32)
        events = [session(h), session("e5f6a7b8e5f6a7b8e5f6a7b8e5f6a7b8"), session("bob@x.test")] \
            + ev(h, "deploy", "company", n=2) + ev("bob@x.test", "x", "company")
        recs = [rec("ann@x.test", "2026-12-16", acc=100, rej=0)]
        a = self.run_a(events, recs)
        self.assertIn("ann@x.test", a["active"])
        self.assertNotIn(h, a["active"])
        self.assertEqual(report.pivot(a, "owner")[1][0][0] in ("ann@x.test", "bob@x.test"), True)
        text = md(a)
        self.assertNotIn(h, text)
        self.assertIn("ann@x.test accepts 100%", text)
        self.assertNotIn("person 1 (hashed id)", text.split("Can help")[-1].split("\n")[0])
        self.assertNotIn("e5f6a7b8e5f6", text)
        # --me with an address finds the hashed events; uppercase address works too
        m = self.run_a(events, view="me", me="Ann@X.test")
        self.assertEqual(report.pivot(m, "me")[1][0][0], "ann@x.test")
        self.assertEqual(m["notes"], [])
        # an address that matches nothing says so
        n = self.run_a(events, view="me", me="zed@x.test")
        self.assertIn("Nothing was found for zed@x.test", md(n))

    def test_no_match_with_team_drops_analytics_signals_and_says_so(self):
        events = ev("a1b2c3d4e5f6a7b8a1b2c3d4e5f6a7b8", "s", "personal")
        a = self.run_a(events, [rec("ann@x.test", "2026-12-16", acc=100, rej=0)], team="platform")
        self.assertEqual(a["signals"], [])
        self.assertIn("could not be worked out with --team", md(a))

    # ---------------------------------------------------------------- closure

    def test_closure_closed_open_cant_tell(self):
        recs = [rec("ann@x.test", "2026-12-08", acc=100, rej=0),   # last week high
                rec("bob@x.test", "2026-12-08", acc=100, rej=0),
                rec("cy@x.test", "2026-12-08", acc=100, rej=0),
                rec("ann@x.test", "2026-12-15", acc=50, rej=50),   # now fine: closed
                rec("bob@x.test", "2026-12-15", acc=100, rej=0),   # still high: still open
                rec("cy@x.test", "2026-12-15", acc=2, rej=0)]      # too few decisions: can't tell
        a = self.run_a([], recs)
        kind, lines = a["closure"]
        self.assertEqual(kind, "lines")
        got = dict((label, state) for state, label in lines)
        self.assertEqual(got, {"ann@x.test accepts almost every edit": "Closed",
                               "bob@x.test accepts almost every edit": "Still open",
                               "cy@x.test accepts almost every edit": "Can't tell"})
        text = md(a)
        self.assertIn("Last week's top 3:", text)
        self.assertIn("- Closed: ann@x.test accepts almost every edit", text)
        self.assertIn("- Still open: bob@x.test accepts almost every edit", text)
        self.assertIn("- Can't tell: cy@x.test accepts almost every edit", text)
        self.assertIn("## What to do this week", text.split("Last week's")[0])

    def test_closure_uses_only_last_weeks_top_three(self):
        recs = [rec("p%d@x.test" % i, "2026-12-08", acc=100 + i, rej=0) for i in range(5)]
        a = self.run_a([], recs)
        self.assertEqual(len(a["closure"][1]), 3)

    def test_closure_no_previous_data_and_nothing_flagged(self):
        a = self.run_a(ev("ann@x.test", "s", "personal"))
        self.assertEqual(a["closure"], ("none", "Last week's top 3: no data for the week before, so there is nothing to compare."))
        self.assertIn("no data for the week before", md(a))
        self.assertEqual(len([l for l in md(a).splitlines() if l.startswith("Last week")]), 1)
        quiet = self.run_a(ev("ann@x.test", "s", "personal") + ev("ann@x.test", "s", "personal", day=8))
        self.assertEqual(quiet["closure"], ("none", "Last week's top 3: nothing was flagged last week."))

    def test_closure_for_shared_skill_and_no_skill(self):
        events = (ev("ann@x.test", "deploy", "company", n=2, day=8) + ev("bob@x.test", "z", "company", day=8)
                  + [session("cy@x.test", day=8), session("cy@x.test", day=16)]
                  + ev("ann@x.test", "deploy", "company", n=2) + ev("bob@x.test", "deploy", "company")
                  + ev("cy@x.test", "other", "company"))
        a = self.run_a(events)
        got = dict((label, state) for state, label in a["closure"][1])
        self.assertEqual(got["deploy: only ann@x.test uses it"], "Closed")  # now two people use it
        self.assertEqual(got["1 active person used no skill"], "Closed")

    def test_closure_in_personal_view_and_owner_closure_has_no_personal_name(self):
        events = ev("ann@x.test", "mine", "personal", n=6, day=8) + ev("ann@x.test", "mine", "personal", n=6) \
            + ev("bob@x.test", "x", "company")
        m = self.run_a(events, view="me", me="ann@x.test")
        self.assertEqual(m["closure"][1], [("Still open", "your skill mine is worth sharing")])
        o = self.run_a(events)
        self.assertEqual(o["closure"], ("none", "Last week's top 3: nothing was flagged last week."))

    def test_footnote_labels_for_analytics(self):
        a = self.run_a([], [rec("hi@x.test", "2026-12-15", acc=100, rej=0)])
        text = md(a)
        self.assertIn("From Anthropic's docs, not checked by us", text)
        self.assertIn("cost amount in cents", text)
        self.assertIn("$30 per active day", text)
        self.assertNotIn("From Anthropic's docs", md(self.run_a(ev("ann@x.test", "s", "personal"))))

    def test_plain_words(self):
        events = [session("ann@x.test")] + ev("bob@x.test", "d", "company") + ev("bob@x.test", "d", "company", day=15)
        for view, me in (("owner", ""), ("me", "ann@x.test")):
            text = md(self.run_a(events, [rec("ann@x.test", "2026-12-15", acc=100, rej=0)], view=view, me=me), team_min=1)
            self.assertNotIn("\u2014", text)
            self.assertNotIn("manager", text.lower())

    # ---------------------------------------------------------------- review fixes

    def test_owner_pivot_leaves_out_people_with_no_shared_use(self):
        events = (ev("ann@x.test", "deploy", "company", n=2) + ev("bob@x.test", "mine", "personal", n=4)
                  + [session("cy@x.test"), session("bob@x.test")])
        a = self.run_a(events)
        rows = report.pivot(a, "owner")[1]
        self.assertEqual([r[0] for r in rows], ["ann@x.test", "Total"])
        text = md(a)
        self.assertNotIn("cy@x.test", text)
        self.assertNotIn("bob@x.test", text)
        self.assertIn("1 person started Claude Code but used no skill", text)
        me = self.run_a(events, view="me", me="cy@x.test")  # the personal view is unchanged
        self.assertEqual(report.pivot(me, "me")[1][0], ["cy@x.test", 0])
        mine = self.run_a(events, view="me", me="bob@x.test")
        self.assertEqual(report.pivot(mine, "me")[1][0][0], "bob@x.test")

    def test_unknown_origin_is_hidden_like_personal(self):
        events = (ev("ann@x.test", "zq-mystery", "unknown", n=3) + ev("bob@x.test", "deploy", "company")
                  + ev("cy@x.test", "deploy", "company") + [loaded("bob@x.test", [("zq-other", "unknown")])])
        a = self.run_a(events)
        for text in (md(a), csvt(a)):
            self.assertNotIn("zq-mystery", text)
            self.assertNotIn("zq-other", text)
        self.assertIn("Personal skill uses", report.pivot(a, "owner")[0])
        other = self.run_a(events, view="me", me="bob@x.test")
        self.assertNotIn("zq-mystery", md(other))
        own = self.run_a(events, view="me", me="ann@x.test")
        self.assertIn("zq-mystery", md(own))

    def test_undated_records_count_this_week_only(self):
        r = rec("ann@x.test", None, sessions=8)
        a = self.run_a([session("ann@x.test"), session("bob@x.test"), session("bob@x.test", day=8)], [r])
        self.assertEqual(a["cur"]["ann@x.test"]["sessions"], 8)
        self.assertNotIn("ann@x.test", a["prev"]["cur"])
        self.assertTrue(any("no date" in n and "this week only" in n for n in a["notes"]))
        self.assertIn("this week only", md(a))
        dated = self.run_a([session("ann@x.test")], [rec("ann@x.test", "2026-12-16")])
        self.assertFalse(any("no date" in n for n in dated["notes"]))

    def test_last_weeks_top_three_includes_dropped(self):
        events = [session("ann@x.test", day=16), session("bob@x.test", day=8)]
        recs = [rec("ann@x.test", "2026-12-01", sessions=8), rec("ann@x.test", "2026-12-09", sessions=2)]
        a = self.run_a(events, recs)
        self.assertIn("dropped", [s["kind"] for s in a["prev"]["signals"]])
        self.assertIn("sessions dropped for 1 person", [s["label"] for s in a["prev"]["top"]][0] if a["prev"]["top"] else "")
        none = self.run_a(events, [rec("ann@x.test", "2026-12-09", sessions=9)])
        self.assertNotIn("dropped", [s["kind"] for s in none["prev"]["signals"]])

    def test_can_help_never_names_a_hashed_id(self):
        h1, h2 = "a1b2c3d4e5f6a7b8a1b2c3d4e5f6a7b8", "e5f6a7b8e5f6a7b8e5f6a7b8e5f6a7b8"
        events = ([session(h1), session(h2), session("cy@x.test")] + ev(h1, "deploy", "company", n=2)
                  + ev(h2, "lint", "company"))
        a = self.run_a(events)
        text = md(a)
        self.assertNotIn("hashed id)", text.split("Can help")[-1].split("\n")[0] if "Can help" in text else "")
        self.assertNotIn("Can help: person", text)
        for s in a["signals"]:
            self.assertFalse(s["helper"] and "hashed id" in s["helper"])
        self.assertTrue(any(s["kind"] == "nouse" and s["helper"] is None for s in a["signals"]))
        text = "\n".join(report.signal_lines(1, next(s for s in a["signals"] if s["kind"] == "nouse")))
        self.assertNotIn("Can help", text)

    def test_accept_min_zero(self):
        recs = [rec("ann@x.test", "2026-12-16", sessions=3, acc=0, rej=0)]
        a = self.run_a([session("ann@x.test")], recs, accept_min=0)
        self.assertNotIn("accept", self.kinds(a))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.cli("--events", self.write("e.json", ev("ann@x.test", "s", "company")), "--accept-min", "0")

    def test_analytics_file_shapes(self):
        r1, r2 = rec("ann@x.test", "2026-12-15", acc=5), rec("bob@x.test", "2026-12-16", acc=6)
        shapes = {
            "page.json": self.write("page.json", {"data": [r1, r2]}),
            "list.json": self.write("list.json", [r1, r2]),
            "pages.json": self.write("pages.json", [{"data": [r1]}, {"data": [r2], "has_more": False}]),
            "lines_rec.jsonl": self.write("lr.jsonl", [r1, r2], lines=True),
            "lines_page.jsonl": self.write("lp.jsonl", [{"data": [r1]}, {"data": [r2]}], lines=True),
        }
        for name, path in shapes.items():
            out, bad = report.read_analytics(path)
            self.assertEqual(sorted(x["email"] for x in out), ["ann@x.test", "bob@x.test"], name)
            self.assertEqual(bad, 0, name)
        out, bad = report.read_analytics(self.write("mixed.jsonl", json.dumps(r1) + "\nnot json\n"))
        self.assertEqual((len(out), bad), (1, 1))
        with self.assertRaises(ValueError):
            report.read_analytics(self.write("junk.json", "not json at all"))


if __name__ == "__main__":
    unittest.main()
