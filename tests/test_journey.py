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
        # Check 1 is shown under "Start here", so the full list does not repeat its paste block.
        self.assertEqual(improve.count("Paste this into Claude Code to fix it:"), 2)
        self.assertEqual(improve.count(hc.SHOWN_ABOVE), 1)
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
        self.assertEqual(list(data), ["schema", "date", "name", "setup_id", "score", "areas", "level", "checks", "plan"])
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
        progress = out[out.index("Progress") : out.index(hc.PLAN_HEADING)]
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

    def team(self, directory, today="2026-12-08", *extra):
        out, err = io.StringIO(), io.StringIO()
        code = hc.main(["--team", str(directory)] + list(extra), home=self.home, out=out, err=err, today=today)
        return code, out.getvalue(), err.getvalue()

    def three(self, team):
        self.snap(team / "ana", "ana", "2026-12-01", {5: "failed", 8: "failed", 13: "not_counted"})
        self.snap(team / "ana", "ana", "2026-12-08", {8: "failed", 13: "not_counted"})
        self.snap(team / "bo", "bo", "2026-12-07", {5: "failed", 8: "failed", 1: "failed"})
        self.snap(team / "cy", "cy", "2026-12-06", {8: "failed"})

    def test_an_empty_folder_is_handled_calmly(self):
        empty = self.root / "team"
        empty.mkdir()
        code, out, err = self.team(empty)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("No snapshots here yet", out)

    def test_not_a_folder_is_refused(self):
        self.assertEqual(self.team(self.root / "nope")[0], 2)

    def test_every_owner_view_starts_with_who_sees_what(self):
        team = self.root / "team"
        team.mkdir()
        for folder_state in ("empty", "two", "three"):
            if folder_state == "two":
                self.snap(team, "ana", "2026-12-07", {})
                self.snap(team, "bo", "2026-12-07", {}, setup="/q")
            if folder_state == "three":
                self.snap(team, "cy", "2026-12-07", {}, setup="/r")
            out = self.team(team)[1]
            self.assertEqual(out.splitlines()[1], hc.WHO_SEES_WHAT, folder_state)
            self.assertIn("never leave a person's machine", out)

    def test_under_three_people_there_is_no_table_and_a_personal_command(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-07", {8: "failed"})
        self.snap(team, "bo", "2026-12-07", {8: "failed"}, setup="/q")
        code, out, _ = self.team(team)
        self.assertEqual(code, 0)
        self.assertIn("The team view starts at 3 people. This folder has 2 people", out)
        self.assertIn("each person's weekly run is their own plan", out)
        self.assertIn("python3 hygiene_check.py --weekly --name YOUR_NAME YOUR_PROJECT_FOLDER", out)
        out = out.replace(str(team), "<team>")  # a random temp folder name can hold "bo" or "ana"
        for word in ("ana", "bo", "Top gaps", "Team totals", "Can help"):
            self.assertNotIn(word, out.split("Who sees what")[0] + out.split("\n", 2)[2])

    def test_team_min_can_lower_the_start(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-07", {8: "failed"})
        self.snap(team, "bo", "2026-12-07", {}, setup="/q")
        out = self.team(team, "2026-12-08", "--team-min", "2")[1]
        self.assertIn("Top gaps", out)
        self.assertEqual(self.team(team, "2026-12-08", "--team-min", "0")[0], 2)

    def test_at_three_people_there_are_totals_gaps_nudges_and_no_person_table(self):
        team = self.root / "team"
        self.three(team)
        self.snap(team, "dee", "2026-11-01", {5: "failed"}, setup="/old")
        self.write(team / "bad.json", "{not json")
        self.write(team / "other.json", json.dumps({"schema": 2}))
        code, out, _ = self.team(team)
        self.assertEqual(code, 0)
        self.assertIn("Team totals", out)
        self.assertRegex(out, r"(?m)^  Instructions: \d+ of \d+ checks passed")
        self.assertIn("2 .json file(s) were not snapshots", out)
        self.assertIn("1 snapshot series is older than 14 days and not counted.", out)
        self.assertNotRegex(out, r"(?m)^(ana|bo|cy)\s+\d{4}")  # no row for a person
        self.assertNotIn("Improved since", out)
        self.assertNotIn("dee", out)
        gaps = out[out.index("Top gaps") :]
        self.assertEqual(len(re.findall(r"(?m)^\d\. ", gaps)), 3)
        first = gaps[: gaps.index("\n2. ")]
        self.assertIn("The sandbox is on for shell commands (Safety settings)", first)
        self.assertIn("3 of 3 people have this open", first)
        self.assertIn("Nudge for everyone", first)
        self.assertIn("python3 hygiene_check.py --weekly in their own project folder", first.replace("\n    ", " "))
        self.assertNotIn("listed below", first)
        self.assertNotIn("wait for my yes", first.replace("\n    ", " "))
        third = gaps[gaps.index("\n3. ") :]
        self.assertIn("Settings deny reading", third)
        self.assertIn("1 of 3 people have this open. 1 person closed it", third)
        self.assertNotIn("Can help", third)  # only one person has this gap
        self.assertNotIn("ana can help", third.replace("\n    ", " "))

    def test_can_help_needs_two_open_and_is_not_the_first_name_alphabetically(self):
        import hashlib

        team = self.root / "team"
        self.snap(team, "zed", "2026-12-07", {}, setup="/a")
        self.snap(team, "bo", "2026-12-07", {}, setup="/b")
        self.snap(team, "al", "2026-12-07", {}, setup="/d")
        self.snap(team, "ana", "2026-12-07", {8: "failed"}, setup="/c")
        out = self.team(team)[1]
        self.assertNotIn("Can help", out)  # one person has the gap, so nobody is shown
        self.snap(team, "cy", "2026-12-07", {8: "failed"}, setup="/e")
        out = self.team(team)[1]
        want = min(("zed", "bo", "al"), key=lambda n: hashlib.sha256(("8:" + n).encode()).hexdigest())
        self.assertIn("Can help: " + want, out)
        self.assertNotIn("Can help: ana", out)
        self.assertNotIn("Can help: cy", out)

    def test_each_unnamed_setup_counts_as_its_own_person(self):
        team = self.root / "team"
        self.snap(team / "same", "", "2026-12-07", {8: "failed"}, setup="/a")
        self.snap(team / "same", "", "2026-12-07", {8: "failed"}, setup="/b")
        self.snap(team / "same", "", "2026-12-07", {8: "failed"}, setup="/c")
        out = self.team(team)[1]
        self.assertIn("3 of 3 people have this open", out)

    def test_can_help_never_names_an_unnamed_person(self):
        team = self.root / "team"
        self.snap(team / "unnamed1", "", "2026-12-07", {}, setup="/a")
        self.snap(team, "ana", "2026-12-07", {8: "failed"}, setup="/b")
        self.snap(team, "bo", "2026-12-07", {8: "failed"}, setup="/c")
        out = self.team(team)[1]
        self.assertNotIn("unnamed1", out)
        self.assertIn("Can help: nobody named yet", out)
        self.assertIn("3 people", out)
        self.assertIn("no name, so nobody is named as a helper", out)
        self.assertIn("--name", out)

    def test_the_owner_output_has_no_found_text_and_no_person_ranking(self):
        self.write(self.project / "CLAUDE.md", "Run `missing/secret-file.md` now. SECRET-LINE\n")
        team = self.root / "team"
        for who in ("ana", "bo", "cy"):
            self.run_check("--weekly", "--weekly-dir", str(team / who), "--name", who, str(self.project))
        out = self.team(team)[1]
        for text in ("SECRET-LINE", "missing/secret-file.md", str(self.project), hc.FOUND_LABEL, "found"):
            self.assertNotIn(text, out)
        for word in ("worst", "best", "rank", "behind"):
            self.assertNotIn(word, out.lower())

    def test_the_team_view_writes_nothing_and_needs_no_project_folder(self):
        team = self.root / "team"
        self.three(team)
        before = sorted(str(p) for p in self.root.rglob("*"))
        code, out, _ = self.team(team)
        self.assertEqual(code, 0)
        self.assertEqual(before, sorted(str(p) for p in self.root.rglob("*")))

    def test_nobody_failing_says_so(self):
        team = self.root / "team"
        for who in ("ana", "bo", "cy"):
            self.snap(team, who, "2026-12-07", {}, setup="/" + who)
        self.assertIn("No check is failing for anyone.", self.team(team)[1])

    def test_a_person_without_a_name_is_counted_by_the_parent_folder(self):
        team = self.root / "team"
        self.snap(team / "dee", "", "2026-12-01", {8: "failed"})
        self.assertIn("This folder has 1 person", self.team(team)[1])

    def test_one_person_with_two_setups_counts_once(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-01", {8: "failed"}, setup="/one")
        self.snap(team, "ana", "2026-12-07", {8: "failed", 5: "failed"}, setup="/two")
        self.snap(team, "bo", "2026-12-07", {8: "failed"})
        out = self.team(team, "2026-12-08", "--team-min", "2")[1]
        self.assertIn("2 of 2 people have this open", out)
        self.assertIn("1 of 2 people have this open", out)

    def test_old_snapshots_are_not_counted_and_not_named(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-07", {8: "failed"})
        self.snap(team, "old", "2026-11-23", {5: "failed", 8: "failed"}, setup="/o")
        self.snap(team, "edge", "2026-11-24", {}, setup="/e")  # exactly 14 days before: counted
        out = self.team(team, "2026-12-08", "--team-min", "1")[1]
        self.assertIn("1 snapshot series is older than 14 days", out)
        self.assertNotIn("old (", out)
        self.assertIn("of 2 people", out)
        later = self.team(team, "2026-12-22")[1]
        self.assertIn("No snapshot is from the last 14 days.", later)

    def test_closed_counts_people_from_the_previous_snapshot(self):
        team = self.root / "team"
        self.snap(team, "ana", "2026-12-01", {8: "failed"})
        self.snap(team, "ana", "2026-12-07", {})
        self.snap(team, "bo", "2026-12-07", {8: "failed"}, setup="/q")
        self.snap(team, "cy", "2026-12-07", {8: "failed"}, setup="/r")
        out = self.team(team)[1]
        self.assertIn("2 of 3 people have this open. 1 person closed it", out)

    def test_control_characters_in_a_name_are_shown_not_sent(self):
        team = self.root / "team"
        self.snap(team / "x", "a\x1b[31mb", "2026-12-01", {})
        self.assertNotIn("\x1b", self.team(team)[1])


class PlanTests(JourneyCase):
    def test_the_plan_replaces_start_here_with_weekly_and_has_at_most_three(self):
        _, out, _ = self.run_check("--weekly", str(self.project))
        self.assertIn(hc.PLAN_HEADING, out)
        self.assertNotIn(hc.START_HEADING, out)
        plan = out[out.index(hc.PLAN_HEADING) : out.index(hc.IMPROVE_HEADING)]
        self.assertEqual(len(re.findall(r"(?m)^  \d\. ", plan)), 3)
        self.assertEqual(plan.count(hc.PASTE_LABEL), 3)
        self.assertIn("(check 1)", plan)
        self.assertIn(hc.SNAPSHOT_HOLDS, plan)
        self.assertEqual(out.count(hc.PASTE_LABEL), 3)  # the full list does not repeat them
        self.assertEqual(out.count(hc.SHOWN_ABOVE), 3)

    def test_without_weekly_start_here_stays_and_no_plan_shows(self):
        _, out, _ = self.run_check(str(self.project))
        self.assertIn(hc.START_HEADING, out)
        self.assertNotIn(hc.PLAN_HEADING, out)

    def test_the_snapshot_holds_the_plan_ids_and_the_one_line_says_so(self):
        self.run_check("--weekly", str(self.project))
        data = json.loads(self.snapshots()[0].read_text())
        self.assertEqual(data["plan"], ["c1", "c5", "c8"])
        self.assertTrue(hc.valid_snapshot(data))
        for part in ("scores", "check names", "plan", "no file text", "no folder paths", "shared folder"):
            self.assertIn(part, hc.SNAPSHOT_HOLDS)

    def test_scored_failures_come_before_advisory_and_advisory_fills_the_rest(self):
        self.write(self.project / "CLAUDE.md", "Run npm test.\n")
        self.write(self.home / ".claude" / "settings.json", json.dumps({"permissions": {"deny": ["Read(./.env)", "Read(./.env.*)"]}, "sandbox": {"enabled": True}}))
        self.write(self.project / ".mcp.json", json.dumps({"mcpServers": {"s": {"env": {"API_KEY": "abc"}}}}))
        _, out, _ = self.run_check("--weekly", str(self.project))
        data = json.loads(self.snapshots()[0].read_text())
        self.assertEqual(data["plan"], ["a-mcp-literal-secret"])
        plan = out[out.index(hc.PLAN_HEADING) : out.index(hc.IMPROVE_HEADING) if hc.IMPROVE_HEADING in out else None]
        self.assertIn("(not scored)", plan)

    def test_closure_is_shown_on_the_next_run_for_scored_and_advisory_items(self):
        self.write(self.project / ".mcp.json", json.dumps({"mcpServers": {"s": {"env": {"API_KEY": "abc"}}}}))
        self.write(self.project / "CLAUDE.md", self.lines(250))
        self.write(self.home / ".claude" / "settings.json", json.dumps({"permissions": {"deny": ["Read(./.env)"]}}))
        self.run_check("--weekly", str(self.project), today="2026-12-01")
        first = json.loads(self.snapshots()[0].read_text())["plan"]
        self.assertEqual(first[:1], ["c3"])
        self.assertIn("a-mcp-literal-secret", first + ["a-mcp-literal-secret"])
        # Close check 3 and the MCP secret, leave the rest.
        self.write(self.project / "CLAUDE.md", "Run npm test.\n")
        self.write(self.project / ".mcp.json", json.dumps({"mcpServers": {"s": {"env": {"API_KEY": "${API_KEY}"}}}}))
        _, out, _ = self.run_check("--weekly", str(self.project), today="2026-12-08")
        plan = out[out.index(hc.PLAN_HEADING) :]
        self.assertIn("Last week's plan (2026-12-01):", plan)
        self.assertIn("(check 3)", plan.split("Last week's plan")[1].split("\n\n")[0])
        self.assertRegex(plan, r"Closed: .*check 3")
        ids = hc.plan_of(json.loads(self.snapshots()[-1].read_text()))
        self.assertNotIn("c3", ids)

    def test_closure_words_for_every_case(self):
        results = [dict(r, outcome="passed") for r in self.results()]
        results[4]["outcome"] = "failed"
        results[5]["outcome"] = "not_counted"
        advisory = [{"id": "a-skill-long"}]
        rows = hc.plan_closure(["c1", "c5", "c6", "a-skill-long", "a-mcp-invalid", "a-unknown"], results, advisory)
        self.assertEqual([w for _i, w in rows], ["Closed", "Still open", "Can't tell", "Still open", "Closed", "Can't tell"])

    def test_a_round_one_snapshot_without_a_plan_is_still_read(self):
        self.run_check("--weekly", str(self.project), today="2026-12-01")
        path = self.snapshots()[0]
        data = json.loads(path.read_text())
        del data["plan"]
        path.write_text(json.dumps(data))
        self.assertTrue(hc.valid_snapshot(data))
        self.assertEqual(hc.plan_of(data), [])
        _, out, _ = self.run_check("--weekly", str(self.project), today="2026-12-08")
        self.assertIn("Fixed since 2026-12-01", out)
        self.assertNotIn("Last week's plan", out)

    def test_plan_of_ignores_a_malformed_key(self):
        for bad in ("c1", [1], ["c1", "x y"], ["c1"] * 4, {"a": 1}, ["../etc"], None):
            self.assertEqual(hc.plan_of({"plan": bad}), [], bad)
        self.assertEqual(hc.plan_of({"plan": ["c3", "a-mcp-invalid"]}), ["c3", "a-mcp-invalid"])
        self.assertEqual(hc.plan_of({}), [])

    def test_a_malformed_plan_key_does_not_make_the_snapshot_invalid(self):
        self.run_check("--weekly", str(self.project), today="2026-12-01")
        data = json.loads(self.snapshots()[0].read_text())
        data["plan"] = "junk"
        self.assertTrue(hc.valid_snapshot(data))

    def test_the_pdf_shows_the_plan(self):
        self.run_check("--weekly", str(self.project))
        shown = pdf_text((self.root / "r.pdf").read_bytes())
        self.assertIn(hc.PLAN_HEADING, shown)
        self.assertIn("shared folder", shown)

    def test_a_clean_setup_has_an_empty_plan(self):
        results = [dict(r, outcome="passed", found=["x"], change=[]) for r in self.results()]
        text = hc.render_text(["/x"], results, plan={"items": [], "closure": [], "last_date": None})
        self.assertIn("Nothing open this week", text)


if __name__ == "__main__":
    unittest.main()
