"""Session numbers in report.py: validation of session_summary, personal and owner views, prices, new signals."""
import contextlib
import copy
import csv
import io
import json
import os
import sys
import unittest

from helpers import ROOT
from test_report import NOW, ReportBase, ev, md, csvt

sys.path.insert(0, ROOT)
import report  # noqa: E402

COST_WORDING = "API list-price equivalent, not your bill (Team seats are a flat price)"
COSTS = "https://code.claude.com/docs/en/costs"
PERMS = "https://code.claude.com/docs/en/permission-modes"
SECRET = "sk-canary-12345"


def model(name="claude-sonnet-x", i=1000, o=500, cr=2000, cw=300):
    return {"model": name, "input_tokens": i, "output_tokens": o, "cache_read_tokens": cr, "cache_creation_tokens": cw}


def props(**over):
    p = {"team": "platform", "event_id": "e0", "parse_version": 1, "parse_ok": True, "parse_error": "none",
         "span_s": 600, "prompts": 5, "assistant_turns": 20, "tool_calls": 30, "subagent_calls": 2,
         "plan_mode_uses": 0, "tools": {"Edit": 10, "Bash": 15, "mcp": 5}, "permission_mode": "default",
         "lines_added": 100, "lines_removed": 20, "commits": 2, "prs": 1, "models": [model()], "subagent_tokens": 50}
    p.update(over)
    return p


def summ(who, day=16, eid=None, **over):
    return {"event": "session_summary", "distinct_id": who, "timestamp": "2026-12-%02dT10:00:00.000Z" % day,
            "properties": props(event_id=eid or "sum-%s-%d" % (who, day), **over)}


def started(who, day=16, n=0):
    return {"event": "session_started", "distinct_id": who, "timestamp": "2026-12-%02dT08:00:0%d.000Z" % (day, n),
            "properties": {"team": "platform", "event_id": "st-%s-%d-%d" % (who, day, n)}}


def mcp(who, server, source="unknown", day=16, n=0):
    return {"event": "mcp_tool_used", "distinct_id": who, "timestamp": "2026-12-%02dT09:00:0%d.000Z" % (day, n),
            "properties": {"mcp_server": server, "mcp_tool": "t", "mcp_server_source": source,
                           "event_id": "m-%s-%s-%d-%d" % (who, server, day, n)}}


def sub(who, name, day=16, n=0):
    return {"event": "subagent_used", "distinct_id": who, "timestamp": "2026-12-%02dT09:30:0%d.000Z" % (day, n),
            "properties": {"subagent": name, "event_id": "a-%s-%s-%d-%d" % (who, name, day, n)}}


PEOPLE = ["ann@x.test", "bob@x.test", "cy@x.test", "di@x.test", "ed@x.test"]


class Validation(ReportBase):
    def drop(self, **over):
        evs, skipped = report.normalise([{"event": "session_summary", "distinct_id": "a@x.test",
                                          "timestamp": "2026-12-16T10:00:00Z", "properties": props(**over)}])
        self.assertEqual((len(evs), skipped), (0, 1), over)

    def test_a_good_event_passes_and_dollar_keys_are_ignored(self):
        evs, skipped = report.normalise([summ("a@x.test", **{"$lib": "x", "$ip": "1.2.3.4"})])
        self.assertEqual((len(evs), skipped), (1, 0))
        self.assertNotIn("$ip", evs[0]["props"])

    def test_every_kind_of_violation_drops_the_event(self):
        self.drop(extra_key=1)
        self.drop(prompts="5")
        self.drop(prompts=True)
        self.drop(prompts=5.0)
        self.drop(prompts=-1)
        self.drop(prompts=100001)
        self.drop(lines_added=10000001)
        self.drop(span_s=86401)
        self.drop(subagent_tokens=10000000001)
        self.drop(parse_version=2)
        self.drop(parse_ok="true")
        self.drop(parse_error="whatever")
        self.drop(parse_ok=True, parse_error="timeout")
        self.drop(parse_ok=False, parse_error="none")
        self.drop(parse_ok=False, parse_error="timeout")  # counts must not come with a failed parse
        self.drop(permission_mode="yolo")
        self.drop(tools={"edit": 1})
        self.drop(tools={"Edit": "1"})
        self.drop(tools={"Edit": 100001})
        self.drop(tools={"A%d" % i if False else "T" + "x" * (i + 1): 1 for i in range(31)})
        self.drop(tools=["Edit"])
        self.drop(models=[model("arn:aws:bedrock:us-east-1:123456789012:model/x")])
        self.drop(models=[model("<synthetic>")])
        self.drop(models=[model()] * 6)
        self.drop(models=[dict(model(), extra=1)])
        self.drop(models=[{"model": "claude-x"}])
        self.drop(models=[model(i=10000000001)])
        self.drop(models=[model(i="1")])
        self.drop(models={"model": "claude-x"})

    def test_a_failed_parse_with_no_counts_is_kept(self):
        p = {"team": "platform", "event_id": "f1", "parse_version": 1, "parse_ok": False, "parse_error": "too_big"}
        evs, skipped = report.normalise([{"event": "session_summary", "distinct_id": "a@x.test",
                                          "timestamp": "2026-12-16T10:00:00Z", "properties": p}])
        self.assertEqual((len(evs), skipped), (1, 0))

    def test_other_and_mcp_tool_keys_and_other_model_pass(self):
        evs, _ = report.normalise([summ("a@x.test", tools={"mcp": 3, "other": 2, "Edit": 1}, models=[model("other")])])
        self.assertEqual(len(evs), 1)

    def test_tools_and_models_may_arrive_as_json_text(self):
        e = summ("a@x.test")
        e["properties"]["tools"] = json.dumps({"Edit": 2})
        e["properties"]["models"] = json.dumps([model()])
        evs, skipped = report.normalise([e])
        self.assertEqual((len(evs), skipped), (1, 0))

    def test_dropped_events_are_counted_in_the_skipped_note(self):
        bad = summ("a@x.test", prompts="x")
        path = self.write("e.json", [bad, summ("b@x.test")])
        evs, skipped = report.read_events(path)
        self.assertEqual((len(evs), skipped), (1, 1))

    def test_bad_mcp_and_subagent_names_are_dropped(self):
        evs, skipped = report.normalise([mcp("a@x.test", "bad name"), sub("a@x.test", "x;y"), mcp("a@x.test", "ok")])
        self.assertEqual((len(evs), skipped), (1, 2))

    def test_query_asks_for_the_new_columns(self):
        q = report.build_query(7)
        for k in ("session_summary", "properties.parse_ok", "properties.models", "properties.mcp_server_source",
                  "properties.subagent"):
            self.assertIn(k, q)


class Numbers(ReportBase):
    def week(self, people=PEOPLE, **kw):
        evs = []
        for w in people:
            evs += [started(w, 16), summ(w, 16, **kw)]
        return evs

    def test_dedup_by_event_id(self):
        a = self.run_report([started("a@x.test"), summ("a@x.test", eid="same"), summ("a@x.test", eid="same")],
                            view="me", me="a@x.test")
        self.assertEqual(a["nums"]["people"]["a@x.test"]["summaries"], 1)
        self.assertEqual(a["nums"]["people"]["a@x.test"]["prompts"], 5)

    def test_parse_ok_false_is_left_out_of_sums_and_counted_in_coverage(self):
        bad = {"event": "session_summary", "distinct_id": "a@x.test", "timestamp": "2026-12-16T11:00:00Z",
               "properties": {"event_id": "b1", "parse_version": 1, "parse_ok": False, "parse_error": "too_big"}}
        a = self.run_report([started("a@x.test", n=0), started("a@x.test", n=1), started("a@x.test", n=2),
                             summ("a@x.test"), bad], view="me", me="a@x.test")
        self.assertEqual(a["nums"]["people"]["a@x.test"]["prompts"], 5)
        text = md(a)
        self.assertIn("Coverage: 1 of 3 sessions started have a summary (33%).", text)
        self.assertIn("1 summary could not be read by the plugin (parse_ok false) and is left out of every sum.", text)

    def test_personal_numbers_with_last_week_beside(self):
        evs = [started("a@x.test"), summ("a@x.test", prompts=8, commits=3), started("a@x.test", 8), summ("a@x.test", 8, prompts=4, commits=1)]
        text = md(self.run_report(evs, view="me", me="a@x.test"))
        self.assertIn("## Your week in numbers", text)
        self.assertIn("| Number | This week | Last week |", text)
        self.assertIn("| Prompts (approx.) | 8 | 4 |", text)
        self.assertIn("| Commits (approx.) | 3 | 1 |", text)
        self.assertNotIn("Team median", text)

    def test_last_week_without_data_is_n_a(self):
        text = md(self.run_report([started("a@x.test"), summ("a@x.test")], view="me", me="a@x.test"))
        self.assertIn("| Prompts (approx.) | 5 | n/a |", text)

    def test_median_only_at_five_people(self):
        four = md(self.run_report(self.week(PEOPLE[:4]), view="me", me=PEOPLE[0]))
        five = md(self.run_report(self.week(PEOPLE), view="me", me=PEOPLE[0]))
        self.assertNotIn("Team median", four)
        self.assertIn("| Number | This week | Last week | Team median |", five)
        self.assertIn("| Prompts (approx.) | 5 | n/a | 5 |", five)
        for w in PEOPLE[1:]:
            self.assertNotIn(w, five)

    def test_tokens_are_never_one_grand_total(self):
        text = md(self.run_report(self.week(PEOPLE[:1]), view="me", me=PEOPLE[0]))
        self.assertIn("| Tokens, input + output | 1,500 |", text)
        self.assertIn("| Cache tokens, read + written | 2,300 |", text)
        self.assertNotIn("3,800", text)

    def test_permission_mode_share_is_personal_only(self):
        evs = self.week(PEOPLE[:3])
        me = md(self.run_report(evs, view="me", me=PEOPLE[0]))
        owner = md(self.run_report(evs))
        self.assertIn("Your permission modes", me)
        self.assertIn("| default | 100% | n/a |", me)
        self.assertNotIn("ermission mode", owner)

    def test_no_summaries_means_no_numbers_and_no_footer(self):
        text = md(self.run_report(ev("a@x.test", "s", "company"), view="me", me="a@x.test"))
        self.assertNotIn("week in numbers", text)
        self.assertNotIn("session files", text)

    def test_summaries_exist_but_not_for_me(self):
        text = md(self.run_report(self.week(PEOPLE[:3]) + [started("z@x.test")], view="me", me="z@x.test"))
        self.assertIn("no session numbers for you in this window yet", text)

    def test_footer_whenever_summaries_are_present(self):
        for view, me in (("me", PEOPLE[0]), ("owner", "")):
            text = md(self.run_report(self.week(PEOPLE[:3]), view=view, me=me))
            self.assertIn("whose format Anthropic calls internal", text)
            self.assertIn("not yet\nchecked" if False else "Not yet checked on a real machine", text)
            self.assertIn("USAGE_DRY_RUN=1", text)
            self.assertIn("/cost", text)
        self.assertIn("session files", csvt(self.run_report(self.week(PEOPLE[:3]))))


class OwnerView(ReportBase):
    def evs(self):
        out = []
        for i, w in enumerate(PEOPLE[:4]):
            out += [started(w, 16), summ(w, 16, prompts=10 + i, tools={"Edit": 3, "mcp": 2})]
        out += [mcp("ann@x.test", "secret-private-srv"), mcp("ann@x.test", "shared-crm", "plugin"),
                mcp("bob@x.test", "both-use"), mcp("cy@x.test", "both-use"),
                sub("ann@x.test", "my-private-agent"), sub("bob@x.test", "reviewer"), sub("cy@x.test", "reviewer")]
        return out

    def test_totals_medians_and_the_lists(self):
        text = md(self.run_report(self.evs()))
        self.assertIn("## Team numbers", text)
        self.assertIn("| Prompts (approx.) | 46 | n/a |\n", text)  # 4 people: totals only, no median column
        self.assertNotIn("Median per person", text)
        for h in ("## Sessions per weekday", "## Active people per day", "## Top tools", "## Top MCP servers",
                  "## Top subagent types", "## Tokens by model"):
            self.assertIn(h, text)
        self.assertIn("| Wednesday | 4 |", text)
        self.assertIn("| 2026-12-16 | 4 |", text)
        self.assertIn("| Edit | 12 |", text)

    def test_no_per_person_numbers_and_no_personal_mcp_or_subagent_names(self):
        a = self.run_report(self.evs())
        for fmt in (md(a), csvt(a)):
            self.assertIn("both-use", fmt)
            self.assertIn("shared-crm", fmt)
            self.assertIn("reviewer", fmt)
            self.assertNotIn("secret-private-srv", fmt)
            self.assertNotIn("my-private-agent", fmt)
        text = md(a)
        self.assertIn("1 server not named", text)
        self.assertIn("1 type not named", text)
        numbers = text.split("## Team numbers", 1)[1].split("## Who used which skill", 1)[0]
        for w in PEOPLE[:4]:
            self.assertNotIn(w, numbers)

    def test_fewer_than_three_people_with_numbers_turns_team_numbers_off(self):
        evs = [started(w) for w in PEOPLE[:4]] + [summ(PEOPLE[0]), summ(PEOPLE[1])]
        text = md(self.run_report(evs))
        self.assertIn("Team numbers are off: fewer than 3 people have session numbers.", text)
        self.assertNotIn("| Prompts", text)

    def test_spend_concentration_line_names_nobody(self):
        evs = self.evs()
        evs[1]["properties"]["models"] = [model(i=9000, o=9000)]
        text = md(self.run_report(evs))
        self.assertRegex(text, r"Spend concentration: the largest share held by one person is (about )?\d+% of the team's input and output tokens\.")

    def test_csv_numbers_escape_formula_cells(self):
        evs = self.evs() + [mcp("ann@x.test", "@evil", "plugin"), mcp("bob@x.test", "-minus", "plugin")]
        rows = list(csv.reader(io.StringIO(csvt(self.run_report(evs)))))
        cells = [c for r in rows for c in r]
        self.assertIn("'@evil", cells)
        self.assertIn("'-minus", cells)
        self.assertNotIn("@evil", cells)
        self.assertNotIn("-minus", cells)


class Prices(ReportBase):
    def pfile(self, models, **extra):
        d = {"models": models}
        d.update(extra)
        return self.write("prices.json", d)

    def entry(self, i, o, cr=0, cw=0):
        return {"input": i, "output": o, "cache_read": cr, "cache_write": cw}

    def test_longest_prefix_wins(self):
        pr = report.read_prices(self.pfile({"claude-a": self.entry(1, 1), "claude-a-big": self.entry(10, 10)}))
        self.assertEqual(report.price_for(pr, "claude-a-big-1")[0], 10.0)
        self.assertEqual(report.price_for(pr, "claude-a-small")[0], 1.0)
        self.assertIsNone(report.price_for(pr, "claude-b"))

    def test_cost_math_and_missing_price(self):
        pr = report.read_prices(self.pfile({"claude-a": self.entry(1, 2, 0.5, 4)}))
        cost, missing = report.cost_of({"claude-a": [1000000, 1000000, 1000000, 1000000], "other": [5, 5, 5, 5]}, pr)
        self.assertAlmostEqual(cost, 7.5)
        self.assertEqual(missing, ["other"])

    def test_personal_report_with_prices_says_the_words_and_lists_missing(self):
        pf = self.pfile({"claude-sonnet": self.entry(3, 15, 0.3, 3.75)}, as_of="2026-01-01", source="my notes")
        evs = [started("a@x.test"), summ("a@x.test", models=[model("claude-sonnet-x", 1000000, 1000000, 0, 0), model("other")])]
        text = md(self.run_report(evs, view="me", me="a@x.test", prices=report.read_prices(pf)))
        self.assertIn("| Estimated cost, " + COST_WORDING + " | $18.00 |", text)
        self.assertIn("Models with no price given, left out of the cost: other.", text)
        self.assertIn("no price given", text)
        self.assertIn("as of 2026-01-01", text)

    def test_without_prices_there_is_no_cost(self):
        text = md(self.run_report([started("a@x.test"), summ("a@x.test")], view="me", me="a@x.test"))
        self.assertNotIn("$", text)
        self.assertIn("add --prices FILE", text)

    def test_owner_cost_total(self):
        pf = report.read_prices(self.pfile({"claude-sonnet": self.entry(1, 1, 0, 0)}))
        evs = []
        for w in PEOPLE[:3]:
            evs += [started(w), summ(w, models=[model("claude-sonnet-x", 1000000, 0, 0, 0)])]
        text = md(self.run_report(evs, prices=pf))
        self.assertIn("| Estimated cost, " + COST_WORDING + " | $3.00 |", text)

    def test_bad_price_files(self):
        for bad in ({"models": {}}, {"models": {"claude-a": {"input": 1}}}, {"models": {"claude-a": {
                "input": -1, "output": 1, "cache_read": 1, "cache_write": 1}}}, [], {"nope": 1}):
            with self.assertRaises(ValueError):
                report.read_prices(self.write("p.json", bad))

    def test_the_example_file_is_marked_and_loads(self):
        path = os.path.join(ROOT, "examples", "prices.example.json")
        with open(path) as f:
            data = json.load(f)
        self.assertIn("EXAMPLE ONLY", data["_note"])
        self.assertIn("pricing page", data["_note"])
        self.assertEqual(report.read_prices(path)["as_of"], "1970-01-01")

    def test_no_price_is_built_into_the_code(self):
        self.assertFalse(hasattr(report, "PRICES"))
        with open(os.path.join(ROOT, "report.py")) as f:
            self.assertNotRegex(f.read(), r"claude-(opus|sonnet|haiku)")


class NewSignals(ReportBase):
    def plan_week(self, n=5, plan=0, who="a@x.test", d0=11):
        evs = []
        for i in range(n):
            evs += [started(who, d0 + i % 5, i), summ(who, d0 + i % 5, eid="p%d-%d" % (d0, i), plan_mode_uses=plan if i == 0 else 0)]
        return evs

    def test_plan_mode_signal_in_the_personal_view_only(self):
        a = self.run_report(self.plan_week(), view="me", me="a@x.test")
        s = [x for x in a["signals"] if x["kind"] == "plan"]
        self.assertEqual(len(s), 1)
        text = "\n".join(report.signal_lines(1, s[0]))
        self.assertIn("What happened:", text)
        self.assertIn("Next step", text)
        self.assertIn("approximate", text)
        self.assertIn(PERMS, text)
        self.assertEqual(text.count("https://"), 1)
        owner = self.run_report(self.plan_week() + [started("b@x.test"), started("c@x.test")])
        self.assertEqual([x for x in owner["signals"] if x["kind"] == "plan"], [])

    def test_plan_mode_needs_five_sessions_and_no_use(self):
        self.assertEqual([x for x in self.run_report(self.plan_week(4), view="me", me="a@x.test")["signals"] if x["kind"] == "plan"], [])
        self.assertEqual([x for x in self.run_report(self.plan_week(5, plan=1), view="me", me="a@x.test")["signals"] if x["kind"] == "plan"], [])
        mode = self.plan_week(5)
        mode[1]["properties"]["permission_mode"] = "plan"
        self.assertEqual([x for x in self.run_report(mode, view="me", me="a@x.test")["signals"] if x["kind"] == "plan"], [])

    def test_plan_mode_closure(self):
        last = self.plan_week(5, d0=4)
        this = self.plan_week(5, plan=2)
        a = self.run_report(last + this, view="me", me="a@x.test")
        state = lambda x: [st for st, label in report.closure_lines(x)[1] if "plan mode" in label]
        self.assertIn("plan", [t["kind"] for t in a["prev"]["top"]])
        self.assertEqual(state(a), ["Closed"])
        still = self.run_report(last + self.plan_week(5, d0=11), view="me", me="a@x.test")
        self.assertEqual(state(still), ["Still open"])

    def spend_week(self, big_out, day=16, shift=0):
        evs = []
        for i, w in enumerate(PEOPLE[:4]):
            m = [model(i=100, o=big_out if i == 0 else 100, cr=0, cw=0)]
            evs += [started(w, day), summ(w, day, models=m, eid="sp-%s-%d" % (w, day))]
        return evs

    def test_spend_concentration_signal_names_the_person_as_a_check_in(self):
        a = self.run_report(self.spend_week(1000))
        s = [x for x in a["signals"] if x["kind"] == "spend"]
        self.assertEqual(len(s), 1)
        text = "\n".join(report.signal_lines(1, s[0]))
        self.assertIn("ann@x.test holds", text)
        self.assertIn("Hi, a check-in", text)
        self.assertIn("model", text)
        self.assertIn(COSTS, text)
        self.assertEqual(text.count("https://"), 1)

    def test_spend_signal_is_off_below_forty_percent_below_three_people_and_in_the_personal_view(self):
        self.assertEqual([x for x in self.run_report(self.spend_week(100))["signals"] if x["kind"] == "spend"], [])
        two = [e for e in self.spend_week(1000) if e["distinct_id"] in PEOPLE[:2]]
        self.assertEqual([x for x in self.run_report(two)["signals"] if x["kind"] == "spend"], [])
        me = self.run_report(self.spend_week(1000), view="me", me="ann@x.test")
        self.assertEqual([x for x in me["signals"] if x["kind"] == "spend"], [])

    def test_spend_uses_priced_cost_when_prices_are_given(self):
        evs = self.spend_week(100)  # equal tokens
        evs[1]["properties"]["models"] = [model("claude-big", 100, 100, 0, 0)]
        for e in evs[3::2]:
            e["properties"]["models"] = [model("claude-small", 100, 100, 0, 0)]
        pr = {"models": {"claude-big": (100.0, 100.0, 0.0, 0.0), "claude-small": (1.0, 1.0, 0.0, 0.0)}, "as_of": "", "source": ""}
        a = self.run_report(evs, prices=pr)
        s = [x for x in a["signals"] if x["kind"] == "spend"]
        self.assertEqual(len(s), 1)
        self.assertIn("estimated spend", s[0]["what"])

    def test_spend_closure(self):
        last = self.spend_week(1000, day=5)
        a = self.run_report(last + self.spend_week(100, day=16))
        state = lambda x: [st for st, label in report.closure_lines(x)[1] if "team's spend" in label]
        self.assertEqual(a["prev"]["top"][0]["kind"], "spend")
        self.assertEqual(state(a), ["Closed"])
        a2 = self.run_report(last + self.spend_week(1000, day=16))
        self.assertEqual(state(a2), ["Still open"])

    def test_new_signals_sit_inside_the_top_three(self):
        a = self.run_report(self.spend_week(1000))
        self.assertLessEqual(len(a["top"]), 3)
        self.assertEqual(a["top"][0]["kind"], "spend")


class LocalFile(ReportBase):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = report.main(list(argv), now=NOW)
        return code, out.getvalue(), err.getvalue()

    def lines(self, who="ann@x.test", n=1):
        return [summ(who, 16, eid="l%s%d" % (who, i)) for i in range(n)]

    def test_one_person_needs_no_me(self):
        path = self.write("my.jsonl", self.lines(), lines=True)
        code, out, err = self.run_main("--local", "--local-file", path)
        self.assertEqual(code, 0, err)
        self.assertIn("## Your week in numbers", out)
        self.assertIn("ann@x.test", out)
        self.assertIn("| Sessions | 1 |", out)  # sessions come from the summaries when the file has no session starts

    def test_several_ids_are_one_person(self):
        path = self.write("my.jsonl", self.lines("ann@x.test") + self.lines("bob@x.test"), lines=True)
        code, out, err = self.run_main("--local", "--local-file", path)
        self.assertEqual((code, err), (0, ""))  # several ids in one local file are one person
        self.assertIn("## Your week in numbers", out)
        code, out, err = self.run_main("--local", "--local-file", path, "--me", "bob@x.test")
        self.assertEqual(code, 0, err)
        self.assertIn("## Your week in numbers", out)

    def test_anonymous_id_and_email_merge_into_you(self):
        anon = "a1b2c3d4e5f60718293a4b5c6d7e8f90"
        evs = [summ(anon, 16, eid="m1", session_id="s1"), summ("ann@x.test", 16, eid="m2", session_id="s2")]
        path = self.write("my.jsonl", evs, lines=True)
        code, out, err = self.run_main("--local", "--local-file", path)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("## Your week in numbers", out)
        self.assertIn("| Sessions | 2 |", out)
        self.assertIn("| Prompts (approx.) | 10 |", out)

    def test_local_sessions_count_distinct_session_ids(self):
        evs = [summ("ann@x.test", 16, eid="r1", session_id="s1"), summ("ann@x.test", 16, eid="r2", session_id="s1"),
               summ("ann@x.test", 16, eid="r3", session_id="s2")]
        path = self.write("my.jsonl", evs, lines=True)
        code, out, err = self.run_main("--local", "--local-file", path)
        self.assertIn("| Sessions | 2 |", out)
        self.assertIn("| Prompts (approx.) | 15 |", out)  # all three summaries still add up

    def test_a_missing_file_is_one_calm_line(self):
        code, out, err = self.run_main("--local", "--local-file", os.path.join(self.tmp, "nope.jsonl"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(out.strip(), "No local usage file yet. The plugin writes it after your first session ends.")

    def test_local_file_option_needs_local(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                report.main(["--events", "x", "--local-file", "y"])

    def test_empty_local_file_is_calm(self):
        path = self.write("my.jsonl", "")
        code, out, err = self.run_main("--local", "--local-file", path)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("no readable numbers yet", out)

    def test_main_with_prices_and_events(self):
        pf = self.write("pr.json", {"models": {"claude-sonnet": {"input": 1, "output": 1, "cache_read": 1, "cache_write": 1}}})
        path = self.write("e.jsonl", [started("a@x.test"), summ("a@x.test")], lines=True)
        code, out, err = self.run_main("--events", path, "--me", "a@x.test", "--prices", pf)
        self.assertEqual(code, 0, err)
        self.assertIn(COST_WORDING, out)
        code, out, err = self.run_main("--events", path, "--me", "a@x.test", "--prices", os.path.join(self.tmp, "none.json"))
        self.assertEqual(code, 1)


class Leaks(ReportBase):
    def week(self, n, big_out=100, **over):
        evs = []
        for i, w in enumerate(PEOPLE[:n]):
            m = [model(i=100, o=big_out if i == 0 else 100, cr=0, cw=0)]
            evs += [started(w), summ(w, models=m, prompts=10 + i, **over)]
        return evs

    def test_median_column_needs_five_people(self):
        for n in (3, 4):
            text = md(self.run_report(self.week(n)))
            self.assertIn("## Team numbers", text)
            self.assertNotIn("Median per person", text)
        text = md(self.run_report(self.week(5)))
        self.assertIn("Median per person", text)
        self.assertIn("| Prompts (approx.) | 60 | n/a | 12 |", text)

    def test_concentration_with_three_people_is_rounded_and_names_one_person(self):
        a = self.run_report(self.week(3, big_out=1000))  # ann holds 1100 of 1500 tokens, 73.3%
        s = [x for x in a["signals"] if x["kind"] == "spend"]
        self.assertEqual(len(s), 1)
        self.assertIn("ann@x.test holds about 70%", s[0]["what"])
        text = md(a)
        self.assertIn("is about 70% of", text)
        self.assertNotIn("73%", text)
        self.assertNotIn("27%", text)

    def test_concentration_with_four_people_never_prints_an_exact_unnamed_share(self):
        text = md(self.run_report(self.week(4, big_out=1000)))
        self.assertIn("ann@x.test holds", text)
        line = [l for l in text.splitlines() if l.startswith("Spend concentration")][0]
        self.assertIn("about", line)


class Unpriced(ReportBase):
    PR = {"models": {"claude-sonnet": (1.0, 1.0, 0.0, 0.0)}, "as_of": "", "source": ""}
    NONE = {"models": {"claude-zzz": (1.0, 1.0, 0.0, 0.0)}, "as_of": "", "source": ""}

    def week(self, names):
        evs = []
        for i, w in enumerate(PEOPLE[:5]):
            evs += [started(w), summ(w, models=[model(names[i % len(names)], 1000, 500, 0, 0)])]
        return evs

    def test_all_unpriced_shows_no_dollar_figure(self):
        text = md(self.run_report(self.week(["claude-sonnet-x"]), prices=self.NONE))
        row = [l for l in text.splitlines() if l.startswith("| Estimated cost")][0]
        self.assertNotIn("$", row)
        self.assertIn("n/a (no price given for these models)", row)
        me = md(self.run_report(self.week(["claude-sonnet-x"]), prices=self.NONE, view="me", me=PEOPLE[0]))
        row = [l for l in me.splitlines() if l.startswith("| Estimated cost")][0]
        self.assertNotIn("$", row)
        self.assertIn("n/a (no price given", row)

    def test_some_unpriced_shows_figure_and_names_the_models(self):
        text = md(self.run_report(self.week(["claude-sonnet-x", "claude-odd-1"]), prices=self.PR))
        row = [l for l in text.splitlines() if l.startswith("| Estimated cost")][0]
        self.assertIn("$", row)
        self.assertIn("left out of the cost: claude-odd-1", text)

    def test_shares_fall_back_to_tokens_when_any_model_is_unpriced(self):
        evs = self.week(["claude-sonnet-x", "claude-odd-1"])
        a = self.run_report(evs, prices=self.PR)
        self.assertEqual(a["share_basis"], "input and output tokens")
        self.assertAlmostEqual(sum(a["shares"].values()), 1.0)
        self.assertIn("Shares use input and output tokens, because these models have no price given: claude-odd-1.", md(a))
        b = self.run_report(self.week(["claude-sonnet-x"]), prices=self.PR)
        self.assertEqual(b["share_basis"], "estimated spend")


class Strict(ReportBase):
    def test_trailing_newline_is_not_a_valid_name(self):
        evs = [started("ann@x.test"), {"event": "skill_used", "distinct_id": "ann@x.test",
               "timestamp": "2026-12-16T09:00:00Z", "properties": {"skill": "deploy\n", "event_id": "k1"}}]
        _, skipped = report.normalise(evs)
        self.assertEqual(skipped, 1)

    def test_lenient_on_purpose(self):
        p = props()
        del p["prompts"]
        p["$ip"] = "x"
        p["tools"] = json.dumps({"Edit": 1})
        p["models"] = json.dumps([model()])
        out, skipped = report.normalise([{"event": "session_summary", "distinct_id": "a@x.test",
                                          "timestamp": "2026-12-16T10:00:00Z", "properties": p}])
        self.assertEqual(skipped, 0)
        self.assertEqual(out[0]["props"]["tools"], {"Edit": 1})

    def test_price_prefix_matches_a_longer_model_id(self):
        pr = {"models": {"claude-opus": (5.0, 25.0, 0.5, 6.0)}, "as_of": "", "source": ""}
        self.assertEqual(report.price_for(pr, "claude-opus-5-5"), (5.0, 25.0, 0.5, 6.0))
        self.assertIsNone(report.price_for(pr, "claude-sonnet-5"))
        self.assertEqual(report.cost_of({"claude-opus-5-5": [1000000, 0, 0, 0]}, pr), (5.0, []))


class Canary(ReportBase):
    def test_names_never_reach_the_numbers(self):
        a = self.run_report([started("a@x.test"), summ("a@x.test", tools={"Edit": 1, SECRET: 1})], view="me", me="a@x.test")
        self.assertEqual(a["nums"]["people"].get("a@x.test", {"summaries": 0})["summaries"], 0)
        self.assertNotIn(SECRET, md(a))


if __name__ == "__main__":
    unittest.main()
