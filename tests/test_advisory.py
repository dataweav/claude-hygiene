"""Tests for the advisory items: found, clean, never scored, never a secret value."""
import io
import json
import unittest

from support import SetupCase, hc
from test_report import pdf_text

SECRET = "sk-live-VERY-SECRET-0123456789"
SKILL = "---\nname: %s\ndescription: %s\n---\n%s"


class AdvisoryCase(SetupCase):
    def items(self, *folders):
        return {item["id"]: item for item in hc.advisory_items(self.found(*folders))}

    def skill(self, base, name, description="Does it.", body="Text.\n", extra=""):
        text = SKILL % (name, description, body)
        if extra:
            text = text.replace("\n---\n", "\n" + extra + "\n---\n", 1)
        return self.write(base / "skills" / name / "SKILL.md", text)

    def mcp(self, data):
        self.write(self.project / ".mcp.json", data if isinstance(data, str) else json.dumps(data))

    def run_check(self, *args):
        out, err = io.StringIO(), io.StringIO()
        code = hc.main(list(args) + ["--pdf", str(self.root / "r.pdf")], home=self.home, out=out, err=err, today="2026-12-01")
        return code, out.getvalue(), err.getvalue()


class SkillAdvisoryTests(AdvisoryCase):
    def test_a_skill_over_500_lines_is_found_at_user_and_project_level(self):
        self.skill(self.project / ".claude", "big", body=self.lines(600))
        self.skill(self.home / ".claude", "huge", body=self.lines(501))
        found = self.items()["a-skill-long"]["found"]
        self.assertEqual(len(found), 2)
        self.assertTrue(any(line.startswith("big: ") for line in found))
        self.assertTrue(any(line.startswith("huge: ") for line in found))

    def test_a_skill_of_500_lines_or_less_is_clean(self):
        self.write(self.project / ".claude" / "skills" / "ok" / "SKILL.md", "---\nname: ok\ndescription: d\n---\n" + self.lines(496))
        self.assertEqual(self.items(), {})

    def test_description_plus_when_to_use_over_1536_is_found(self):
        self.skill(self.project / ".claude", "wordy", description="a" * 1000, extra="when_to_use: " + "b" * 600)
        item = self.items()["a-skill-desc-long"]
        self.assertIn("1600 characters", item["found"][0])

    def test_description_alone_over_the_limit_is_found_and_under_is_clean(self):
        self.skill(self.project / ".claude", "long", description="a" * 1537)
        self.skill(self.project / ".claude", "fine", description="a" * 1000, extra="when_to_use: " + "b" * 536)
        found = self.items()["a-skill-desc-long"]["found"]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("long: "))

    def test_a_folded_when_to_use_is_counted(self):
        self.write(
            self.project / ".claude" / "skills" / "f" / "SKILL.md",
            "---\nname: f\ndescription: d\nwhen_to_use: >\n  %s\n  %s\n---\n" % ("a" * 800, "b" * 800),
        )
        self.assertIn("a-skill-desc-long", self.items())


class PromptingAdvisoryTests(AdvisoryCase):
    """From Anthropic's guidance for its newest models: plain rules, no blanket tool or re-check lines."""

    def claude_md(self, text):
        return self.write(self.project / "CLAUDE.md", "# Project\n\nRun `pytest -q` to verify.\n" + text)

    def test_five_all_caps_rule_words_are_found(self):
        self.claude_md("You MUST do a.\nNEVER do b.\nALWAYS c.\nIMPORTANT: d.\nDO NOT e.\n")
        found = self.items()["a-shouting"]["found"]
        self.assertEqual(len(found), 1)
        self.assertIn("5 all-caps rule words", found[0])

    def test_four_or_lower_case_or_inside_code_is_clean(self):
        self.claude_md("You MUST do a.\nNEVER b.\nAlways c. Never d. Must e.\n```\nMUST NEVER ALWAYS CRITICAL\n```\nIMPORTANT: f.\n")
        self.assertNotIn("a-shouting", self.items())

    def test_a_shouting_skill_is_found(self):
        self.skill(self.project / ".claude", "loud", body="MUST a. MUST b. NEVER c. ALWAYS d. CRITICAL e.\n")
        found = self.items()["a-shouting"]["found"]
        self.assertTrue(found[0].startswith(str(self.project / ".claude" / "skills" / "loud" / "SKILL.md")))
        self.assertIn("such as MUST", found[0])

    def test_blanket_tool_and_recheck_lines_are_found_with_line_numbers(self):
        self.claude_md(
            "If in doubt, use the search tool.\n"
            "Default to using subagents.\n"
            "Always double-check your work before you answer.\n"
            "Use a subagent to verify your changes.\n"
        )
        found = self.items()["a-overprompt"]["found"]
        self.assertEqual(len(found), 4)
        self.assertIn("line 4:", found[0])
        self.assertIn("If in doubt", found[0])

    def test_a_named_test_command_is_not_overprompting(self):
        self.claude_md("Before a commit, run `make test` and `ruff check .`.\nCheck the logs when CI fails.\n")
        self.assertEqual(self.items(), {})

    def test_the_new_items_never_change_the_score(self):
        self.claude_md("Do a. Do b. Skip c. Do d. Keep e.\nUse grep for text search.\n")
        before = hc.score(hc.run_checks(self.found()))
        self.claude_md("MUST a. MUST b. NEVER c. ALWAYS d. CRITICAL e.\nIf in doubt, use grep.\n")
        self.assertIn("a-shouting", self.items())
        self.assertIn("a-overprompt", self.items())
        self.assertEqual(before, hc.score(hc.run_checks(self.found())))


class AgentAdvisoryTests(AdvisoryCase):
    def agent(self, base, rel, text):
        return self.write(base / ".claude" / "agents" / rel, text)

    def test_missing_name_or_description_is_found(self):
        self.agent(self.project, "a.md", "---\ndescription: d\n---\nBody\n")
        self.agent(self.project, "sub/b.md", "---\nname: b\n---\nBody\n")
        self.agent(self.home, "c.md", "no frontmatter\n")
        found = self.items()["a-agent-frontmatter"]["found"]
        self.assertEqual(len(found), 3)
        joined = "\n".join(found)
        self.assertIn("no name", joined)
        self.assertIn("no description", joined)
        self.assertIn("sub", joined)  # the walk is recursive

    def test_bad_names_are_found(self):
        self.agent(self.project, "a.md", "---\nname: -dash\ndescription: d\n---\n")
        self.agent(self.project, "b.md", "---\nname: with:colon\ndescription: d\n---\n")
        self.agent(self.project, "c.md", "---\nname: %s\ndescription: d\n---\n" % ("n" * 257))
        found = self.items()["a-agent-frontmatter"]["found"]
        self.assertEqual(len(found), 3)

    def test_good_agents_are_clean(self):
        self.agent(self.project, "a.md", "---\nname: helper\ndescription: Helps.\n---\n")
        self.agent(self.home, "deep/b.md", "---\nname: other\ndescription: Helps too.\n---\n")
        self.assertEqual(self.items(), {})

    def test_two_files_with_one_name_are_found_and_name_is_shown(self):
        self.agent(self.project, "a.md", "---\nname: same\ndescription: d\n---\n")
        self.agent(self.home, "x/b.md", "---\nname: same\ndescription: d\n---\n")
        found = self.items()["a-agent-dup-name"]["found"]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("same: "))
        self.assertNotIn("a-agent-frontmatter", self.items())

    def test_the_scored_agent_reader_is_not_changed(self):
        self.agent(self.project, "sub/deep.md", "---\nname: deep\ndescription: d\n---\n")
        self.assertEqual(hc.read_agents(self.project / ".claude" / "agents"), [])


class McpAdvisoryTests(AdvisoryCase):
    def test_invalid_json_is_found(self):
        self.mcp('{"mcpServers": {')
        self.assertIn("a-mcp-invalid", self.items())
        self.mcp("[1, 2]")
        self.assertIn("a-mcp-invalid", self.items())

    def test_a_literal_secret_is_found_by_server_and_key_name_only(self):
        self.mcp({"mcpServers": {"git": {"env": {"GITHUB_TOKEN": SECRET, "REGION": "eu"}}, "web": {"headers": {"Authorization": "Bearer " + SECRET}}}})
        found = self.items()["a-mcp-literal-secret"]["found"]
        self.assertEqual(len(found), 2)
        self.assertTrue(any("server git, env key GITHUB_TOKEN" in line for line in found))
        self.assertTrue(any("server web, headers key Authorization" in line for line in found))
        self.assertNotIn(SECRET, json.dumps(self.items()))
        self.assertNotIn("eu", " ".join(found).replace("server", "").replace("headers", ""))  # REGION is not secret-like

    def test_variables_and_empty_values_are_clean(self):
        self.mcp({"mcpServers": {"git": {"env": {"GITHUB_TOKEN": "${GITHUB_TOKEN}", "API_KEY": "", "OTHER_SECRET": "${X:-default}"}, "headers": {"Authorization": "Bearer ${TOKEN}"}}}})
        self.assertEqual(self.items(), {})

    def test_mixed_literals_numbers_and_nested_values_are_flagged(self):
        self.mcp({"mcpServers": {"a": {"env": {"API_KEY": "sk-${X}LITERAL"}}, "b": {"env": {"TOKEN": 12345}},
                                 "c": {"env": {"SECRETS": {"inner": "abc"}}}, "d": {"headers": {"Authorization": ["Basic zzz"]}},
                                 "e": {"headers": {"Authorization": "Basic ${P}"}, "env": {"API_KEY": " ${A}${B} "}}}})
        found = " | ".join(self.items()["a-mcp-literal-secret"]["found"])
        for name in ("server a, env key API_KEY", "server b, env key TOKEN", "server c, env key inner", "server d, headers key Authorization"):
            self.assertIn(name, found)
        self.assertNotIn("server e", found)
        self.assertNotIn("LITERAL", found)

    def test_no_mcp_file_or_odd_shapes_are_clean(self):
        self.assertEqual(self.items(), {})
        self.mcp({"mcpServers": {"a": "text", "b": {"env": ["TOKEN"]}, "c": {"env": {"TOKEN": True}}}})
        self.assertEqual(self.items(), {})
        self.mcp({"other": 1})
        self.assertEqual(self.items(), {})

    def test_the_secret_never_appears_in_any_output(self):
        self.mcp({"mcpServers": {"git": {"env": {"GITHUB_TOKEN": SECRET}}}})
        outputs = []
        for args in ([], ["--weekly"], ["--nudge"], ["--weekly", "--nudge"], ["--json"]):
            code, out, err = self.run_check(*args, str(self.project))
            self.assertEqual(code, 0)
            outputs += [out, err]
        outputs.append(pdf_text((self.root / "r.pdf").read_bytes()))
        outputs += [path.read_text() for path in (self.home / ".claude-hygiene" / "weeks").glob("*.json")]
        for text in outputs:
            self.assertNotIn(SECRET, text)
            self.assertNotIn(SECRET[:12], text)
        self.assertIn("GITHUB_TOKEN", self.run_check(str(self.project))[1])

    def test_the_prompt_says_to_use_a_variable_and_never_print_the_value(self):
        prompt = dict((i[0], i[3]) for i in hc.ADVISORY_INFO)["a-mcp-literal-secret"]
        self.assertIn("environment variable", prompt)
        self.assertIn("${VAR}", prompt)
        self.assertIn("Never print the value", prompt)


class ShapeTests(AdvisoryCase):
    def test_every_advisory_has_an_id_title_prompt_and_the_source_words(self):
        self.assertEqual(
            hc.ADVISORY_IDS,
            (
                "a-skill-long",
                "a-skill-desc-long",
                "a-agent-frontmatter",
                "a-agent-dup-name",
                "a-mcp-invalid",
                "a-mcp-literal-secret",
                "a-shouting",
                "a-overprompt",
            ),
        )
        for item_id, title, source, prompt in hc.ADVISORY_INFO:
            self.assertRegex(item_id, hc._PLAN_ID.pattern)
            self.assertTrue(title)
            self.assertTrue(source.startswith("Anthropic"))
            self.assertIn("wait for my yes", prompt)
            self.assertIn("Change nothing else", prompt)
            self.assertLess(len(prompt.split()), 100)

    def hits(self):
        self.skill(self.project / ".claude", "big", body=self.lines(600))
        self.write(self.project / ".claude" / "agents" / "a.md", "no frontmatter\n")
        self.mcp({"mcpServers": {"git": {"env": {"GITHUB_TOKEN": SECRET}}}})

    def test_the_report_has_the_section_after_the_scored_section_with_its_source(self):
        self.hits()
        _, out, _ = self.run_check(str(self.project))
        self.assertIn(hc.ADVISORY_HEADING, out)
        self.assertLess(out.index("Passed: ") if "Passed: " in out else out.index(hc.IMPROVE_HEADING), out.index(hc.ADVISORY_HEADING))
        section = out[out.index(hc.ADVISORY_HEADING) :]
        self.assertEqual(section.count("from Anthropic's docs, not checked by us"), 3)
        self.assertEqual(section.count(hc.PASTE_LABEL), 3)
        self.assertIn("Score: ", out.split(hc.ADVISORY_HEADING)[0])
        shown = pdf_text((self.root / "r.pdf").read_bytes())
        self.assertIn("Also worth a look", shown)

    def test_a_clean_setup_has_no_section(self):
        _, out, _ = self.run_check(str(self.project))
        self.assertNotIn(hc.ADVISORY_HEADING, out)

    def test_the_score_and_the_json_do_not_change_and_data_and_evidence_are_identical(self):
        # The same folders exist in both runs; only the advisory hits differ.
        self.skill(self.project / ".claude", "big", body="Short.\n")
        self.write(self.project / ".claude" / "agents" / "a.md", "---\nname: a\ndescription: d\n---\n")
        self.write(self.project / ".mcp.json", "{}")
        clean = [self.run_check(flag, str(self.project))[1] for flag in ("--json",)]
        clean += [self.run_check(flag)[1] for flag in ("--data", "--evidence")]
        self.assertEqual(self.items(), {})
        self.skill(self.project / ".claude", "big", body=self.lines(600))
        self.write(self.project / ".claude" / "agents" / "a.md", "no frontmatter\n")
        self.write(self.project / ".claude" / "agents" / "sub" / "b.md", "no frontmatter\n")
        self.mcp({"mcpServers": {"git": {"env": {"GITHUB_TOKEN": SECRET}}}})
        self.assertEqual(sorted(self.items()), ["a-agent-frontmatter", "a-mcp-literal-secret", "a-skill-long"])
        hit = [self.run_check(flag, str(self.project))[1] for flag in ("--json",)]
        hit += [self.run_check(flag)[1] for flag in ("--data", "--evidence")]
        self.assertEqual(clean, hit)
        for item_id in hc.ADVISORY_IDS:
            self.assertNotIn(item_id, hit[0])
        self.assertNotIn("advisory", hit[0].lower())


class PlanClosureTests(AdvisoryCase):
    def passing_setup(self):
        self.write(self.project / "CLAUDE.md", "Run npm test.\n")
        self.write(
            self.home / ".claude" / "settings.json",
            json.dumps({"permissions": {"deny": ["Read(./.env)", "Read(./.env.*)"]}, "sandbox": {"enabled": True}}),
        )

    def test_an_advisory_item_is_stored_in_the_plan_and_closure_shows_on_the_next_run(self):
        self.passing_setup()
        self.mcp({"mcpServers": {"git": {"env": {"GITHUB_TOKEN": SECRET}}}})
        self.skill(self.project / ".claude", "big", body=self.lines(600))
        _, first, _ = self.run_check("--weekly", str(self.project))
        weeks = self.home / ".claude-hygiene" / "weeks"
        saved = json.loads(next(weeks.glob("*.json")).read_text())
        self.assertEqual(saved["plan"], ["a-skill-long", "a-mcp-literal-secret"])
        self.assertNotIn("Last week's plan", first)
        # Next week: the secret moved to a variable, the long skill is still long.
        self.mcp({"mcpServers": {"git": {"env": {"GITHUB_TOKEN": "${GITHUB_TOKEN}"}}}})
        out, err = io.StringIO(), io.StringIO()
        hc.main(["--weekly", "--pdf", str(self.root / "r.pdf"), str(self.project)], home=self.home, out=out, err=err, today="2026-12-08")
        text = out.getvalue()
        self.assertIn("Last week's plan (2026-12-01):", text)
        self.assertIn("Still open: A SKILL.md is over 500 lines (not scored)", text)
        self.assertIn("Closed: A .mcp.json file holds a secret as plain text (not scored)", text)
        self.assertNotIn(SECRET, text)
        plan = text[text.index(hc.PLAN_HEADING) : text.index(hc.ADVISORY_HEADING)]
        self.assertEqual(plan.count(hc.PASTE_LABEL), 1)
        self.assertEqual(text.count(hc.PASTE_LABEL), 1)  # the advisory section does not repeat it


if __name__ == "__main__":
    unittest.main()
