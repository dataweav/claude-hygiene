import ast
import io
import json
import os
import re
from pathlib import Path

from support import SetupCase, hc
from test_report import pdf_text


class StructureCase(SetupCase):
    def run_check(self, *args):
        out = io.StringIO()
        code = hc.main(list(args) + ["--pdf", str(self.root / "r.pdf")], home=self.home, out=out, today="2026-12-10")
        self.assertEqual(code, 0)
        return out.getvalue()

    def report(self):
        return self.run_check(str(self.project))

    def structure(self, *folders):
        return hc.structure_map(self.home, self.found(*folders))

    def agent(self, folder, file_name, name=None):
        text = "---\nname: %s\ndescription: x\n---\nDo things.\n" % name if name else "Do things.\n"
        return self.write(folder / ".claude" / "agents" / file_name, text)


class AgentTests(StructureCase):
    def test_agents_are_found_in_the_user_folder_and_in_the_project_folder(self):
        self.agent(self.home, "helper.md")
        self.agent(self.project, "reviewer.md")
        self.assertEqual(self.structure()["agents"], ["helper", "reviewer"])
        self.assertIn("3. Agents (a helper with its own instructions and tools): 2 - helper, reviewer", self.report())

    def test_no_agents_folder_gives_zero_and_no_error(self):
        self.assertEqual(hc.read_agents(self.home / ".claude" / "agents"), [])
        self.assertEqual(self.structure()["agents"], [])
        self.assertIn("3. Agents (a helper with its own instructions and tools): 0\n", self.report())

    def test_an_agent_is_named_by_its_frontmatter_name_else_by_its_file_name(self):
        self.agent(self.project, "a-file.md", name="code-reviewer")
        self.agent(self.project, "plain.md")
        self.write(self.project / ".claude" / "agents" / "notes.txt")
        self.write(self.project / ".claude" / "agents" / "deeper" / "inner.md")
        found = hc.read_agents(self.project / ".claude" / "agents")
        self.assertEqual([a["name"] for a in found], ["code-reviewer", "plain"])

    def test_an_agent_found_twice_is_listed_once(self):
        self.agent(self.home, "helper.md")
        self.assertEqual(self.structure(self.project, self.home)["agents"], ["helper"])


class SettingsCountTests(StructureCase):
    CANARY = "pelican"

    def test_hooks_and_plugins_are_counted_and_nothing_from_settings_is_shown(self):
        hook = [{"matcher": self.CANARY, "hooks": [{"type": "command", "command": "echo " + self.CANARY}]}]
        self.write(
            self.home / ".claude" / "settings.json",
            json.dumps({"hooks": {"Stop": hook, "Notification": hook, "Empty": []}, "enabledPlugins": {self.CANARY + "@x": True}}),
        )
        self.write(
            self.project / ".claude" / "settings.json",
            json.dumps({"hooks": {"Stop": hook}, "enabledPlugins": {"other@x": True, "off@x": False}}),
        )
        structure = self.structure()
        self.assertEqual((structure["hooks"], structure["plugins"]), (2, 2))
        self.assertEqual(hc.count_hooks({"hooks": {"Stop": hook, "Empty": []}}), 1)
        self.assertEqual(hc.count_plugins({"enabledPlugins": {"a@x": True, "b@x": False}}), 1)
        text = self.report()
        self.assertIn("Also: hooks are set for 2 event(s). 2 plugins are turned on.", text)
        shown = pdf_text((self.root / "r.pdf").read_bytes())
        for output in (text, shown):
            for word in (self.CANARY, "Stop", "Notification", "other@x", "enabledPlugins", "matcher"):
                self.assertNotIn(word, output)

    def test_settings_that_are_not_valid_json_give_not_read_and_the_run_still_scores(self):
        self.write(self.home / ".claude" / "settings.json", "{broken")
        self.assertEqual(self.structure()["settings_not_read"], 1)
        text = self.report()
        self.assertIn("Hooks and plugins in 1 settings file(s) that could not be read: not read.", text)
        self.assertRegex(text, r"Score: \d+ of \d+ checks passed")

    def test_odd_shapes_count_as_zero(self):
        for data in ({}, {"hooks": []}, {"hooks": {"Stop": "x"}}, {"enabledPlugins": ["a"]}, {"enabledPlugins": {"a": "yes"}}):
            self.assertEqual(hc.count_hooks(data) + hc.count_plugins(data), 0)


class ReportTests(StructureCase):
    def section(self, text):
        return text[text.index(hc.MAP_HEADING) : text.index("Evidence behind each check")]

    def test_the_map_adds_nothing_to_the_score(self):
        score = re.compile(r"^Score: .*$", re.M)
        empty = score.search(self.report()).group(0)
        self.assertEqual(empty, "Score: 3 of 6 checks passed")
        self.agent(self.project, "helper.md")
        self.agent(self.home, "second.md")
        self.assertEqual(score.search(self.report()).group(0), empty)

    def test_the_two_sections_sit_after_passed_and_before_the_evidence(self):
        text = self.report()
        passed = text.index("\nPassed: ")
        level, upward, evidence = (text.index(s) for s in (hc.MAP_HEADING, "\nNext level\n", "Evidence behind each check"))
        self.assertLess(passed, level)
        self.assertLess(level, upward)
        self.assertLess(upward, evidence)

    def test_the_level_line_follows_the_highest_level_found(self):
        self.assertIn("You are not on a level yet", self.report())
        self.write(self.project / "CLAUDE.md")
        self.assertIn("You are on level 1: instructions, and no skills or agents yet.", self.report())
        self.write(self.project / ".claude" / "skills" / "deploy" / "SKILL.md", "---\ndescription: x\n---\n")
        self.assertIn("You are on level 2: skills, and no agents yet.", self.report())
        self.agent(self.home, "helper.md")
        self.assertIn("You are on level 3: agents.", self.report())

    def test_instructions_count_the_files_that_load_at_the_start(self):
        self.write(self.home / ".claude" / "CLAUDE.md", "See @extra.md\n")
        self.write(self.home / ".claude" / "extra.md")
        self.write(self.project / "CLAUDE.md")
        self.write(self.project / "sub" / "CLAUDE.md")
        self.assertEqual(self.structure()["instructions"], 3)
        self.assertIn("1. Instructions (what Claude reads at the start of each session): 3 file(s) load", self.report())

    def test_scheduled_work_is_always_not_read(self):
        self.write(self.project / ".claude" / "scheduled_tasks.json", "{}")
        self.assertIn("  4. Scheduled work: not read. This check cannot see it in your files.", self.report())

    def test_the_map_says_a_count_is_not_a_judgment_and_what_it_cannot_see(self):
        section = self.section(self.report())
        self.assertIn("A count, not a judgment", section)
        self.assertIn("It adds nothing to the score.", section)
        self.assertIn("Not read: skills and agents that come from plugins, MCP servers, slash commands.", section)

    def test_the_next_level_block_names_five_tools_with_a_link_and_a_date_in_ascii(self):
        section = self.section(self.report())
        block = section[section.index("\nNext level\n") :]
        self.assertIn("reads no chat history", block)
        steps = [line for line in block.splitlines() if line.startswith("  - ")]
        sources = [line for line in block.splitlines() if line.startswith("      Source: ")]
        self.assertEqual(len(steps), 5)
        self.assertEqual(len(sources), 5)
        for tool in ("/insights", "skill-creator", "subagent", "/schedule", "plugin"):
            self.assertTrue(any(tool in step for step in steps), tool)
        for line in sources:
            self.assertRegex(line, r"^      Source: Anthropic, [^,]+, https://\S+, read 20\d\d-\d\d-\d\d$")
        self.assertTrue(section.isascii())

    def test_the_pdf_shows_both_sections(self):
        self.agent(self.project, "helper.md")
        self.report()
        shown = " ".join(pdf_text((self.root / "r.pdf").read_bytes()).split())
        for part in (hc.MAP_HEADING, "You are on level 3: agents.", "Next level", "/insights", "https://code.claude.com/docs/en/routines"):
            self.assertIn(part, shown)
        self.assertLess(shown.index(hc.MAP_HEADING), shown.index("Evidence behind each check"))

    def test_json_keeps_exactly_its_keys(self):
        self.agent(self.project, "helper.md")
        data = json.loads(self.run_check("--json", str(self.project)))
        self.assertEqual(sorted(data), ["checks", "folders", "score"])
        self.assertNotIn(hc.MAP_HEADING, json.dumps(data))

    def test_render_text_and_render_pdf_without_a_structure_print_neither_section(self):
        results = hc.run_checks(self.found())
        text = hc.render_text(["/x"], results)
        shown = pdf_text(hc.render_pdf(["/x"], results, "2026-12-10"))
        for output in (text, shown):
            self.assertNotIn(hc.MAP_HEADING, output)
            self.assertNotIn(hc.NEXT_NOTE, output)
        structure = self.structure()
        self.assertIn(hc.MAP_HEADING, hc.render_text(["/x"], results, structure))

    def test_more_than_twenty_names_are_cut_with_a_count(self):
        for n in range(23):
            self.agent(self.project, "agent-%02d.md" % n)
        text = self.report()
        line = next(line for line in text.splitlines() if line.startswith("  3. Agents"))
        self.assertIn(": 23 - agent-00, ", line)
        self.assertIn("agent-19, and 3 more", line)
        self.assertNotIn("agent-20", line)


class SafetyTests(StructureCase):
    def listing(self):
        entries = []
        for current, _dirs, names in os.walk(self.root):
            for name in names:
                path = Path(current) / name
                info = path.stat()
                entries.append((str(path), info.st_size, info.st_mtime_ns))
        return sorted(entries)

    def test_a_run_with_an_agents_folder_changes_no_file(self):
        self.agent(self.home, "helper.md", name="helper")
        self.agent(self.project, "reviewer.md")
        self.write(self.home / ".claude" / "settings.json", json.dumps({"hooks": {"Stop": [{"hooks": []}]}}))
        before = self.listing()
        self.run_check(str(self.project))
        self.run_check("--json", str(self.project))
        report = str(self.root / "r.pdf")
        self.assertEqual([entry for entry in self.listing() if entry[0] != report], before)

    def test_the_script_parses_under_the_python_3_9_grammar(self):
        source = Path(hc.__file__).read_text(encoding="utf-8")
        ast.parse(source, feature_version=(3, 9))
        with self.assertRaises(SyntaxError):
            ast.parse("match x:\n    case 1:\n        pass\n", feature_version=(3, 9))
