"""Tests for the weekly journey: areas, fix prompts, start here, snapshots, progress, nudge, team view, Academy line."""
import io
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from support import SetupCase, hc
from test_report import pdf_text

ROOT = Path(__file__).resolve().parent.parent


class JourneyCase(SetupCase):
    def run_check(self, *args, today="2026-12-01"):
        out, err = io.StringIO(), io.StringIO()
        code = hc.main(list(args) + ["--pdf", str(self.root / "r.pdf")], home=self.home, out=out, err=err, today=today)
        return code, out.getvalue(), err.getvalue()

    @property
    def weeks(self):
        return self.home / ".claude-hygiene" / "weeks"

    def snapshots(self):
        return sorted(self.weeks.glob("*.json"))

    def sid(self, *folders):
        return hc.setup_id([str(Path(f).resolve()) for f in folders])


class AreaAndPromptTests(unittest.TestCase):
    def test_every_check_has_an_area_and_a_prompt(self):
        self.assertEqual(len(hc.CHECK_INFO), len(hc.CHECKS))
        for number in range(1, len(hc.CHECKS) + 1):
            self.assertIn(hc.check_area(number), hc.AREAS)
            prompt = hc.fix_prompt(number)
            self.assertTrue(prompt.strip())
            self.assertLess(len(prompt.split()), 100)
            self.assertIn("wait for my yes", prompt)
            self.assertIn("Change nothing else", prompt)

    def test_areas_follow_the_brief(self):
        expect = {1: "Instructions", 4: "Safety settings", 8: "Safety settings", 9: "Instructions", 11: "Instructions"}
        for number, area in expect.items():
            self.assertEqual(hc.check_area(number), area)
        self.assertEqual(hc.check_area(12), "Memory")
        self.assertEqual(hc.check_area(13), "Skills")

    def test_settings_prompts_never_print_a_value(self):
        for number in range(4, 9):
            self.assertIn("Never print a value from a settings file", hc.fix_prompt(number))

    def test_check_one_prompt_asks_for_a_short_claude_md(self):
        self.assertIn("CLAUDE.md", hc.fix_prompt(1))
        self.assertIn("under 60 lines", hc.fix_prompt(1))

    def test_prompts_for_checks_that_list_several_files_say_each(self):
        for number in (1, 2, 3, 4, 7, 9, 10, 11, 12, 13):
            prompt = hc.fix_prompt(number)
            self.assertIn("listed below", prompt, number)
            self.assertTrue("Each" in prompt or "each" in prompt, number)
            for bad in ("this one file", "the one mistake", "The instructions file listed", "The MEMORY.md listed"):
                self.assertNotIn(bad, prompt, number)

    def test_check_thirteen_names_the_description_field_and_the_top_block(self):
        prompt = hc.fix_prompt(13)
        self.assertIn("description:", prompt)
        self.assertIn("--- lines at the top", prompt)

    def test_following_the_check_nine_prompt_passes_the_check(self):
        prompt = hc.fix_prompt(9)
        self.assertIn("write it in", prompt)
        for example in ("npm test", "pytest", "make test", "cargo test"):
            self.assertIn(example, prompt)
            self.assertTrue(hc._VERIFY.search("Test: " + example), example)

    def test_the_checks_table_is_unchanged_four_tuples(self):
        for entry in hc.CHECKS:
            self.assertEqual(len(entry), 4)


class ReportTests(JourneyCase):
    def test_text_has_area_scores_start_here_and_the_rerun_line(self):
        code, out, _ = self.run_check(str(self.project))
        self.assertEqual(code, 0)
        self.assertIn("Score by area\n  Instructions: 1 of 2", out)
        self.assertIn("  Memory: not counted", out)
        self.assertLess(out.index("Score: "), out.index("Score by area"))
        self.assertLess(out.index("Score by area"), out.index(hc.START_HEADING))
        self.assertLess(out.index(hc.START_HEADING), out.index(hc.IMPROVE_HEADING))
        start = out[out.index(hc.START_HEADING) : out.index(hc.IMPROVE_HEADING)]
        self.assertIn("(check 1)", start)
        self.assertNotIn("(check 5)", start)
        self.assertIn("Paste this into Claude Code to fix it:", start)
        self.assertIn("The check found:", start)
        self.assertNotIn("\nFound:", out)
        improve = out[out.index(hc.IMPROVE_HEADING) : out.index("Passed: ")]
        self.assertEqual(improve.count("Paste this into Claude Code to fix it:"), 3)
        self.assertIn(hc.RERUN_LINE, improve)

    def test_the_found_lines_are_inside_the_paste_block(self):
        _, out, _ = self.run_check(str(self.project))
        block = out[out.index("Check 5.") :]
        block = block[block.index("Paste this into Claude Code") :]
        self.assertLess(block.index("wait for my yes"), block.index("The check found:"))
        # No blank line between the prompt and its found lines: one copy carries both.
        self.assertNotIn("\n\n", block[: block.index("no rule denies reading .env files")])
        self.assertIn("no rule denies reading .env files", block[block.index("The check found:") :])

    def test_the_pdf_carries_the_found_lines_after_the_prompt(self):
        self.run_check(str(self.project))
        shown = pdf_text((self.root / "r.pdf").read_bytes())
        self.assertIn("The check found:", shown)

    def test_a_clean_setup_has_no_start_here(self):
        results = [dict(r, outcome="passed", found=["x"], change=[]) for r in self.results()]
        text = hc.render_text(["/x"], results)
        self.assertNotIn(hc.START_HEADING, text)
        self.assertNotIn(hc.RERUN_LINE, text)

    def test_the_pdf_shows_the_same_new_sections(self):
        self.run_check(str(self.project))
        data = (self.root / "r.pdf").read_bytes()
        shown = pdf_text(data)
        for part in ("Score by area", hc.START_HEADING, "Paste this into Claude Code to fix it:", "tick off"):
            self.assertIn(part, shown)

    def test_json_is_unchanged_by_the_new_things(self):
        code, out, _ = self.run_check("--json", str(self.project))
        data = json.loads(out)
        self.assertEqual(list(data), ["folders", "score", "checks"])
        for check in data["checks"]:
            self.assertEqual(list(check), ["number", "title", "short", "outcome", "found", "change", "reason", "source"])
        self.assertEqual(out, hc.render_json(data["folders"], data["checks"]))
        self.assertFalse(self.weeks.exists())

    def test_the_golden_json_still_matches(self):
        compare = ROOT / "tests" / "golden" / "compare.sh"
        if not os.path.exists("/bin/bash") or not os.path.isdir("/tmp"):
            self.skipTest("needs bash")
        stage = self.root / "stage"
        done = subprocess.run(
            ["/bin/bash", str(compare), "--json-only", "--", sys.executable, str(ROOT / "hygiene_check.py")],
            capture_output=True,
            text=True,
            env=dict(os.environ, GOLDEN_STAGE=str(stage)),
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class AcademyTests(JourneyCase):
    def learn(self):
        _, out, _ = self.run_check(str(self.project))
        lines = [l for l in out.splitlines() if l.startswith(hc.LEARN_LABEL)]
        self.assertEqual(len(lines), 1)
        self.assertIn("read 2026-12-17", lines[0])
        return lines[0], out

    def test_no_level_and_level_one_get_claude_code_101(self):
        line, out = self.learn()
        self.assertIn("Claude Code 101", line)
        self.assertIn("https://academy.claude.com/courses/claude-code-101", line)
        self.assertLess(out.index("You are not on a level yet"), out.index(line))
        self.write(self.project / "CLAUDE.md")
        self.assertIn("Claude Code 101", self.learn()[0])

    def test_skills_get_introduction_to_agent_skills(self):
        self.write(self.project / ".claude" / "skills" / "a" / "SKILL.md", "---\nname: a\ndescription: Does a.\n---\n")
        line, _ = self.learn()
        self.assertIn("Introduction to agent skills", line)
        self.assertIn("introduction-to-agent-skills", line)

    def test_agents_get_introduction_to_subagents(self):
        self.write(self.project / ".claude" / "agents" / "h.md", "---\nname: h\n---\nHelp.\n")
        line, _ = self.learn()
        self.assertIn("Introduction to subagents", line)
        self.assertIn("introduction-to-subagents", line)


class WeeklyTests(JourneyCase):
    def test_first_run_saves_a_snapshot_and_says_so(self):
        code, out, _ = self.run_check("--weekly", str(self.project))
        self.assertEqual(code, 0)
        self.assertIn("first snapshot", out)
        self.assertEqual([p.name for p in self.snapshots()], ["%s-2026-12-01.json" % self.sid(self.project)])
        self.assertIn("Snapshot saved:", out)

    def test_the_snapshot_holds_only_the_allowed_keys_and_no_found_text(self):
        self.write(self.project / "CLAUDE.md", "Run `missing/file.md` now. SECRET-LINE\n")
        self.run_check("--weekly", "--name", "ana", str(self.project))
        path = self.weeks / ("ana-%s-2026-12-01.json" % self.sid(self.project))
        text = path.read_text()
        data = json.loads(text)
        self.assertEqual(list(data), ["schema", "date", "name", "setup_id", "score", "areas", "level", "checks"])
        self.assertRegex(data["setup_id"], r"^[0-9a-f]{8}$")
        self.assertNotIn(str(self.project), text)
        self.assertNotIn(str(self.root), text)
        self.assertEqual(data["schema"], 1)
        self.assertEqual(data["level"], 1)
        self.assertEqual(list(data["checks"][0]), ["number", "short", "area", "outcome"])
        self.assertEqual(len(data["checks"]), 13)
        self.assertNotIn("SECRET-LINE", text)
        self.assertNotIn("missing/file.md", text)
        self.assertTrue(hc.valid_snapshot(data))

    def test_same_day_overwrites(self):
        self.run_check("--weekly", str(self.project))
        self.run_check("--weekly", str(self.project))
        self.assertEqual(len(self.snapshots()), 1)

    def test_same_day_runs_on_different_folders_do_not_overwrite_each_other(self):
        other = self.root / "other"
        other.mkdir()
        self.run_check("--weekly", str(self.project))
        _, out, _ = self.run_check("--weekly", str(other))
        self.assertEqual(len(self.snapshots()), 2)
        self.assertIn("first snapshot", out)

    def test_the_setup_id_is_the_same_for_any_folder_order(self):
        one, two = str(self.project), str(self.root / "other")
        self.assertEqual(hc.setup_id([one, two]), hc.setup_id([two, one]))
        self.assertNotEqual(hc.setup_id([one]), hc.setup_id([one, two]))
        self.assertEqual(hc.setup_id([one]), __import__("hashlib").sha256(one.encode()).hexdigest()[:8])

    def test_a_file_without_a_setup_id_is_ignored(self):
        self.run_check("--weekly", str(self.project), today="2026-12-01")
        old = json.loads(self.snapshots()[0].read_text())
        del old["setup_id"]
        old["folders"] = [str(self.project)]
        self.assertFalse(hc.valid_snapshot(old))
        self.snapshots()[0].write_text(json.dumps(old))
        _, out, _ = self.run_check("--weekly", str(self.project), today="2026-12-08")
        self.assertIn("first snapshot", out)

    def test_a_second_run_shows_fixed_still_and_new(self):
        self.write(self.project / "CLAUDE.md", self.lines(250))
        self.run_check("--weekly", str(self.project), today="2026-12-01")
        # Fix check 3 (long file), break check 6 (bypass default), leave 5 and 8 failing.
        self.write(self.project / "CLAUDE.md", "Run npm test.\n")
        self.write(self.home / ".claude" / "settings.json", json.dumps({"permissions": {"defaultMode": "bypassPermissions"}}))
        code, out, _ = self.run_check("--weekly", str(self.project), today="2026-12-08")
        progress = out[out.index("Progress") : out.index(hc.START_HEADING)]
        self.assertIn("Fixed since 2026-12-01: 3 (instructions files are short)", progress)
        self.assertIn("Still to improve:", progress)
        self.assertIn("5 (secrets files are denied)", progress)
        self.assertIn("New since 2026-12-01: 6 (bypass is not the default)", progress)
        self.assertIn("Week 1 (2026-12-01): 5 of 8", progress)
        self.assertIn("Week 2 (2026-12-08):", progress)
        self.assertEqual(len(self.snapshots()), 2)

    def test_only_the_last_four_weeks_are_listed_oldest_first(self):
        for day in ("2026-11-03", "2026-11-10", "2026-11-17", "2026-11-24", "2026-12-01"):
            self.run_check("--weekly", str(self.project), today=day)
        _, out, _ = self.run_check("--weekly", str(self.project), today="2026-12-08")
        weeks = re.findall(r"Week (\d) \((\S+)\)", out)
        self.assertEqual(weeks, [("1", "2026-11-17"), ("2", "2026-11-24"), ("3", "2026-12-01"), ("4", "2026-12-08")])

    def test_daily_runs_are_one_week_each_with_the_latest_in_the_week(self):
        for day in range(1, 7):  # Tuesday 1 Dec to Sunday 6 Dec, all in one ISO week
            self.run_check("--weekly", str(self.project), today="2026-12-0%d" % day)
        _, out, _ = self.run_check("--weekly", str(self.project), today="2026-12-08")
        self.assertEqual(re.findall(r"Week (\d) \((\S+)\)", out), [("1", "2026-12-06"), ("2", "2026-12-08")])

    def test_another_name_or_folder_is_not_compared(self):
        self.run_check("--weekly", "--name", "bo", str(self.project), today="2026-12-01")
        _, out, _ = self.run_check("--weekly", "--name", "ana", str(self.project), today="2026-12-08")
        self.assertIn("first snapshot", out)

    def test_weekly_dir_can_be_chosen(self):
        target = self.root / "mine"
        self.run_check("--weekly", "--weekly-dir", str(target), str(self.project))
        self.assertTrue((target / ("%s-2026-12-01.json" % self.sid(self.project))).is_file())
        self.assertFalse(self.weeks.exists())

    def test_the_default_folder_is_outside_the_claude_folder(self):
        self.run_check("--weekly", str(self.project))
        self.assertNotIn(".claude" + os.sep, str(self.weeks).replace(".claude-hygiene", ""))
        self.assertFalse((self.home / ".claude").exists())

    def test_a_run_without_weekly_writes_no_snapshot(self):
        self.run_check(str(self.project))
        self.assertFalse(self.weeks.exists())

    def test_names_are_checked(self):
        for bad in ("a/b", "a b", "..\\x", "é", "", "a;b", "x" * 65):
            code, _, err = self.run_check("--weekly", "--name", bad, str(self.project))
            self.assertEqual(code, 2, bad)
            self.assertIn("letters, digits", err)
        self.assertFalse(self.weeks.exists())
        for good in ("ana", "A-b_c.d", "x1"):
            self.assertEqual(self.run_check("--weekly", "--name", good, str(self.project))[0], 0)

    def test_a_snapshot_is_not_written_through_a_link(self):
        self.weeks.mkdir(parents=True)
        victim = self.root / "victim.txt"
        victim.write_text("keep")
        os.symlink(victim, self.weeks / ("%s-2026-12-01.json" % self.sid(self.project)))
        code, _, err = self.run_check("--weekly", str(self.project))
        self.assertEqual(code, 2)
        self.assertIn("link", err)
        self.assertEqual(victim.read_text(), "keep")

    def test_a_linked_folder_is_refused(self):
        real = self.root / "real"
        real.mkdir()
        os.symlink(real, self.root / "link")
        code, _, err = self.run_check("--weekly", "--weekly-dir", str(self.root / "link"), str(self.project))
        self.assertEqual(code, 2)
        self.assertEqual(list(real.iterdir()), [])


    def test_a_folder_inside_the_claude_folder_is_refused(self):
        for target in (self.home / ".claude" / "weeks", self.home / ".claude"):
            code, _, err = self.run_check("--weekly", "--weekly-dir", str(target), str(self.project))
            self.assertEqual(code, 2)
            self.assertIn("outside your Claude setup folder", err)
        self.assertFalse((self.home / ".claude" / "weeks").exists())

    def test_a_linked_parent_that_points_into_the_claude_folder_is_refused(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        os.symlink(self.home / ".claude", self.home / ".claude-hygiene")
        code, _, err = self.run_check("--weekly", str(self.project))
        self.assertEqual(code, 2)
        self.assertIn("outside your Claude setup folder", err)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])

    def test_a_folder_that_only_starts_with_the_same_letters_is_allowed(self):
        code, _, _ = self.run_check("--weekly", "--weekly-dir", str(self.home / ".claude-other"), str(self.project))
        self.assertEqual(code, 0)


class NudgeTests(JourneyCase):
    def test_the_nudge_is_short_and_saves_no_pdf(self):
        code, out, _ = self.run_check("--nudge", str(self.project))
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertLess(len(lines), 12)
        self.assertIn("3 of 6 checks passed", lines[0])
        fixes = [l for l in lines if l.startswith("- ")]
        self.assertEqual(len(fixes), 3)
        self.assertIn("(Instructions)", fixes[0])
        self.assertIn("(Safety settings)", fixes[1])
        self.assertIn("run the check", lines[-1])
        self.assertFalse((self.root / "r.pdf").exists())
        self.assertNotIn(str(self.project), out)

    def test_the_score_line_says_check_for_one(self):
        results = [dict(r, outcome="passed") for r in self.results()][:1]
        self.assertIn("1 of 1 check passed.", hc.nudge_lines(results)[0])

    def test_at_most_three_fixes(self):
        results = [dict(r, outcome="failed") for r in self.results()]
        lines = hc.nudge_lines(results)
        self.assertEqual(len([l for l in lines if l.startswith("- ")]), 3)

    def test_with_weekly_it_says_what_was_fixed(self):
        self.run_check("--weekly", str(self.project), today="2026-12-01")
        self.write(self.project / "CLAUDE.md", "Run npm test.\n")
        code, out, _ = self.run_check("--nudge", "--weekly", str(self.project), today="2026-12-08")
        self.assertIn("Fixed since 2026-12-01: an instructions file loads", out)
        self.assertLess(len(out.splitlines()), 12)
        self.assertEqual(len(self.snapshots()), 2)


class TeamTests(JourneyCase):
    def snap(self, folder, name, date, outcomes, file_name=None, setup="/p"):
        results = [dict(r, outcome=outcomes.get(r["number"], "passed")) for r in self.results()]
        data = hc.make_snapshot([setup], results, None, date, name)
        self.write(Path(folder) / (file_name or "%s-%s.json" % (setup.strip("/"), date)), json.dumps(data))

    def team(self, directory, today="2026-12-08"):
        out, err = io.StringIO(), io.StringIO()
        code = hc.main(["--team", str(directory)], home=self.home, out=out, err=err, today=today)
        return code, out.getvalue(), err.getvalue()

    def test_an_empty_folder_is_handled_calmly(self):
        empty = self.root / "team"
        empty.mkdir()
        code, out, err = self.team(empty)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("No snapshots found", out)

    def test_not_a_folder_is_refused(self):
        self.assertEqual(self.team(self.root / "nope")[0], 2)

    def test_the_team_view(self):
        team = self.root / "team"
        self.snap(team / "ana", "ana", "2026-12-01", {5: "failed", 8: "failed", 13: "not_counted"})
        self.snap(team / "ana", "ana", "2026-12-08", {8: "failed", 13: "not_counted"})
        self.snap(team / "bo", "bo", "2026-12-07", {5: "failed", 8: "failed", 1: "failed"})
        self.snap(team / "cy", "", "2026-12-06", {8: "failed"})
        self.write(team / "bad.json", "{not json")
        self.write(team / "other.json", json.dumps({"schema": 2}))
        self.write(team / "notes.txt", "x")
        code, out, _ = self.team(team)
        self.assertEqual(code, 0)
        for row in ("ana", "bo", "cy"):
            self.assertRegex(out, r"(?m)^%s\s" % row)
        self.assertRegex(out, r"(?m)^ana\s+2026-12-08\s+")  # the latest one
        self.assertNotIn("2026-12-01 ", out.split("Most common")[0])
        self.assertIn("2 .json file(s) were not snapshots", out)
        common = out[out.index("Most common fixes") : out.index("Improved")]
        self.assertIn("3 of 3 people: The sandbox is on for shell commands (Safety settings)", common)
        self.assertIn("1 of 3 people", common)
        improved = out[out.index("Improved") : out.index("Message for team chat")]
        self.assertIn("ana: fixed secrets files are denied", improved)
        self.assertNotIn("bo", improved)
        chat = out[out.index("Message for team chat") :]
        self.assertIn("Team setup check: 3 people.", chat)
        self.assertEqual(len(re.findall(r"(?m)^  - ", chat)), 3)

    def test_the_team_view_writes_nothing_and_needs_no_project_folder(self):
        team = self.root / "team"
        self.snap(team / "ana", "ana", "2026-12-01", {})
        before = sorted(str(p) for p in self.root.rglob("*"))
        code, out, _ = self.team(team)
        self.assertEqual(code, 0)
        self.assertIn("No check is failing for anyone.", out)
        self.assertEqual(before, sorted(str(p) for p in self.root.rglob("*")))

    def test_a_person_without_a_name_is_named_by_the_parent_folder(self):
        team = self.root / "team"
        self.snap(team / "dee", "", "2026-12-01", {8: "failed"})
        self.assertRegex(self.team(team)[1], r"(?m)^dee\s")

    def test_one_person_with_two_setups_gets_two_rows_and_counts_once(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-01", {8: "failed"}, setup="/one")
        self.snap(team, "ana", "2026-12-07", {8: "failed", 5: "failed"}, setup="/two")
        self.snap(team, "bo", "2026-12-07", {8: "failed"})
        out = self.team(team)[1]
        rows = re.findall(r"(?m)^(ana(?: \(2\))?)\s+(\S+)", out)
        self.assertEqual(len(rows), 2)
        self.assertEqual(sorted(label for label, _ in rows), ["ana", "ana (2)"])
        self.assertEqual(rows, [("ana", "2026-12-01"), ("ana (2)", "2026-12-07")] if rows[0][1] < rows[1][1] else rows)
        common = out[out.index("Most common fixes") : out.index("Improved")]
        self.assertIn("2 of 2 people: The sandbox", common)
        self.assertIn("1 of 2 people: Settings deny reading", common)
        self.assertIn("Team setup check: 2 people.", out)
        # Two setups are never compared with each other.
        self.assertIn("No one has fixed something", out)

    def test_a_person_with_one_setup_is_not_numbered(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-01", {})
        self.snap(team, "ana", "2026-12-07", {})
        out = self.team(team)[1]
        self.assertNotIn("(2)", out)
        self.assertEqual(len(re.findall(r"(?m)^ana\s", out)), 1)

    def test_one_person_is_one_person(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-07", {8: "failed"})
        out = self.team(team)[1]
        self.assertIn("1 of 1 person: The sandbox", out)
        self.assertIn("Team setup check: 1 person.", out)

    def test_old_snapshots_are_listed_and_not_counted(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-07", {8: "failed"})
        self.snap(team, "old", "2026-11-23", {5: "failed", 8: "failed"})
        self.snap(team, "edge", "2026-11-24", {})
        out = self.team(team, today="2026-12-08")[1]
        self.assertNotRegex(out, r"(?m)^old\s")
        self.assertRegex(out, r"(?m)^edge\s")  # exactly 14 days before is still counted
        self.assertIn("Not counted, older than 14 days: old (2026-11-23)", out)
        self.assertIn("Team setup check: 2 people.", out)
        self.assertNotIn("Settings deny reading", out)
        # The real date decides, not the newest snapshot: a week later ana is old too.
        later = self.team(team, today="2026-12-22")[1]
        self.assertIn("No snapshot is from the last 14 days.", later)
        self.assertIn("ana (2026-12-07)", later)

    def test_control_characters_in_a_name_are_shown_not_sent(self):
        team = self.root / "team"
        self.snap(team / "x", "a\x1b[31mb", "2026-12-01", {})
        self.assertNotIn("\x1b", self.team(team)[1])


if __name__ == "__main__":
    unittest.main()
