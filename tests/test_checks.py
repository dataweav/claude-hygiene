import json
import os
import unittest
from unittest import mock

from support import SetupCase, hc


class ChecksCase(SetupCase):
    def user_settings(self, data):
        text = data if isinstance(data, str) else json.dumps(data)
        return self.write(self.home / ".claude" / "settings.json", text)

    def said(self, result):
        return "\n".join(result["found"] + result["change"])


class InstructionFileChecks(ChecksCase):
    def test_1_passes_with_a_loaded_file(self):
        self.write(self.project / "CLAUDE.md")
        self.assertEqual(self.check(1)["outcome"], "passed")

    def test_1_fails_and_names_the_folder_with_none(self):
        result = self.check(1)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(self.project), self.said(result))

    def test_1_names_only_the_folder_that_has_none(self):
        other = self.root / "elsewhere" / "tool"
        self.write(other / "CLAUDE.md")
        result = self.check(1, self.project, other)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(self.project), "\n".join(result["found"]))
        self.assertNotIn(str(other), "\n".join(result["found"]))

    def test_1_does_not_pass_on_the_user_level_file_alone(self):
        self.write(self.home / ".claude" / "CLAUDE.md")
        self.assertEqual(self.check(1)["outcome"], "failed")

    def test_2_fails_on_an_overridden_agents_md(self):
        self.write(self.project / "CLAUDE.md", "Use tabs.\n")
        agents = self.write(self.project / "AGENTS.md")
        result = self.check(2)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(agents), "\n".join(result["found"]))
        change = "\n".join(result["change"])
        self.assertIn("@", change)
        self.assertIn("remove", change)

    def test_2_fails_on_a_sibling_file_and_says_where_it_should_go(self):
        sibling = self.write(self.work / "other" / "CLAUDE.md")
        result = self.check(2)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(sibling), "\n".join(result["found"]))
        self.assertIn(str(self.project / "CLAUDE.md"), "\n".join(result["change"]))

    def test_2_fails_on_a_misnamed_file_and_gives_the_right_name(self):
        self.write(self.project / "CLAUDE.md.txt")
        result = self.check(2)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn("CLAUDE.md", "\n".join(result["change"]))

    def test_2_passes_with_no_stray_file(self):
        self.write(self.project / "CLAUDE.md")
        self.assertEqual(self.check(2)["outcome"], "passed")

    def test_3_fails_a_600_line_file_with_its_line_count(self):
        path = self.write(self.project / "CLAUDE.md", self.lines(600))
        result = self.check(3)
        self.assertEqual(result["outcome"], "failed")
        found = "\n".join(result["found"])
        self.assertIn(str(path), found)
        self.assertIn("600", found)
        self.assertIn("skill", "\n".join(result["change"]))

    def test_3_passes_at_199_lines_and_fails_at_200(self):
        self.write(self.project / "CLAUDE.md", self.lines(199))
        self.assertEqual(self.check(3)["outcome"], "passed")
        self.write(self.project / "CLAUDE.md", self.lines(200))
        self.assertEqual(self.check(3)["outcome"], "failed")

    def test_3_is_not_counted_with_no_loaded_file(self):
        result = self.check(3)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertTrue(result["reason"])

    def test_3_ignores_a_long_file_that_is_not_loaded(self):
        self.write(self.project / "CLAUDE.md", "Use tabs.\n")
        self.write(self.project / "AGENTS.md", self.lines(600))
        self.assertEqual(self.check(3)["outcome"], "passed")


class SettingsChecks(ChecksCase):
    def test_5_passes_with_a_user_deny_rule_for_env_files(self):
        self.user_settings({"permissions": {"deny": ["Read(./.env)", "Read(./.env.*)"]}})
        self.assertEqual(self.check(5)["outcome"], "passed")

    def test_5_passes_with_a_project_deny_rule(self):
        self.write(
            self.project / ".claude" / "settings.json",
            json.dumps({"permissions": {"deny": ["Read(**/.env)"]}}),
        )
        self.assertEqual(self.check(5)["outcome"], "passed")

    def test_5_fails_with_no_deny_rules(self):
        self.user_settings({"permissions": {"allow": ["Bash(npm test)"]}})
        self.assertEqual(self.check(5)["outcome"], "failed")

    def test_5_fails_when_the_deny_rules_do_not_cover_env_files(self):
        self.user_settings({"permissions": {"deny": ["Bash(rm -rf *)", "Edit(./.env)"]}})
        self.assertEqual(self.check(5)["outcome"], "failed")

    def test_5_fails_when_a_rule_only_looks_like_the_env_file(self):
        for rule in ("Read(./.envrc)", "Read(./.env.example)", "Read(./config.environment.json)", "Read(./.env.*)"):
            self.user_settings({"permissions": {"deny": [rule]}})
            self.assertEqual(self.check(5)["outcome"], "failed", rule)

    def test_5_passes_on_other_ways_to_deny_the_env_file(self):
        for rule in ("Read(.env)", "Read(*.env)", "Read(**/.env*)", "Read(//Users/me/app/.env)"):
            self.user_settings({"permissions": {"deny": [rule]}})
            self.assertEqual(self.check(5)["outcome"], "passed", rule)

    def test_5_is_not_counted_when_settings_hold_a_list(self):
        path = self.user_settings("[1, 2]")
        result = self.check(5)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertIn(str(path), result["reason"])

    def test_5_fails_with_no_settings_file(self):
        self.assertEqual(self.check(5)["outcome"], "failed")

    def test_5_is_not_counted_when_settings_cannot_be_read(self):
        path = self.user_settings('{"permissions": ')
        result = self.check(5)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertIn(str(path), result["reason"])

    def test_6_fails_with_bypass_as_the_user_default(self):
        self.user_settings({"permissions": {"defaultMode": "bypassPermissions"}})
        self.assertEqual(self.check(6)["outcome"], "failed")

    def test_6_passes_when_only_project_settings_set_bypass(self):
        self.write(
            self.project / ".claude" / "settings.json",
            json.dumps({"permissions": {"defaultMode": "bypassPermissions"}}),
        )
        self.assertEqual(self.check(6)["outcome"], "passed")

    def test_6_passes_with_no_settings_file(self):
        self.assertEqual(self.check(6)["outcome"], "passed")

    def test_6_passes_with_another_default_mode(self):
        self.user_settings({"permissions": {"defaultMode": "acceptEdits"}})
        self.assertEqual(self.check(6)["outcome"], "passed")

    def test_6_is_not_counted_when_user_settings_cannot_be_read(self):
        self.user_settings("{nope")
        self.assertEqual(self.check(6)["outcome"], "not_counted")


class SettingsFileChecks(ChecksCase):
    def project_settings(self, data, name="settings.json"):
        text = data if isinstance(data, str) else json.dumps(data)
        return self.write(self.project / ".claude" / name, text)

    def test_4_is_not_counted_when_no_settings_file_exists(self):
        result = self.check(4)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertIn("no settings file", result["reason"])

    def test_4_passes_when_every_settings_file_is_valid(self):
        user = self.user_settings({"permissions": {}})
        local = self.project_settings({}, "settings.local.json")
        result = self.check(4)
        self.assertEqual(result["outcome"], "passed")
        self.assertIn(str(user), self.said(result))
        self.assertIn(str(local), self.said(result))
        self.assertNotIn(str(self.project / ".claude" / "settings.json"), self.said(result))

    def test_4_fails_on_a_user_file_that_is_not_valid_json(self):
        path = self.user_settings('{"permissions": ')
        result = self.check(4)
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual(len(result["found"]), 1)
        self.assertIn(str(path), result["found"][0])
        self.assertIn("claude doctor", self.said(result))

    def test_4_fails_on_a_project_file_that_holds_a_list_and_names_only_that_file(self):
        user = self.user_settings({})
        self.project_settings({})
        local = self.project_settings("[1, 2]", "settings.local.json")
        result = self.check(4)
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual(len(result["found"]), 1)
        self.assertIn(str(local), result["found"][0])
        self.assertNotIn(str(user), result["found"][0])

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs file permissions")
    def test_4_says_when_a_file_cannot_be_opened_instead_of_calling_it_bad_json(self):
        path = self.user_settings({})
        path.chmod(0)
        self.addCleanup(path.chmod, 0o600)
        result = self.check(4)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn("it cannot be opened", result["found"][0])
        self.assertNotIn("JSON", result["found"][0])

    def test_4_names_a_broken_user_file_once_for_two_folders(self):
        other = self.work / "other"
        other.mkdir()
        self.user_settings("{nope")
        self.assertEqual(len(self.check(4, self.project, other)["found"]), 1)

    def test_4_names_the_user_file_once_when_the_home_folder_is_checked(self):
        self.user_settings("{nope")
        self.assertEqual(len(self.check(4, self.home)["found"]), 1)

    def test_7_names_the_user_file_once_when_the_home_folder_is_checked(self):
        self.user_settings({"permissions": {"allow": ["Bash"]}})
        self.assertEqual(len(self.check(7, self.home)["found"]), 1)

    def test_7_fails_on_other_ways_to_write_every_command(self):
        for rule in ("Bash(**)", "Bash(:*)", "PowerShell(**)", "PowerShell(:*)"):
            self.user_settings({"permissions": {"allow": [rule]}})
            self.assertEqual(self.check(7)["outcome"], "failed", rule)

    def test_7_passes_on_rules_that_only_look_like_every_command(self):
        for rule in ("Bash(ls:*)", "Bash(*.sh)", "Bash(* *)", "Bash()", "Bash(*", "Bashful", "bash"):
            self.user_settings({"permissions": {"allow": [rule]}})
            self.assertEqual(self.check(7)["outcome"], "passed", rule)

    def test_7_says_which_files_it_read_when_it_passes(self):
        user = self.user_settings({"permissions": {"allow": ["Bash(npm test)"]}})
        local = self.project_settings({}, "settings.local.json")
        result = self.check(7)
        self.assertEqual(result["outcome"], "passed")
        self.assertIn(str(user), self.said(result))
        self.assertIn(str(local), self.said(result))
        self.assertNotIn(str(self.project / ".claude" / "settings.json"), self.said(result))

    def test_7_passes_with_no_settings_file(self):
        self.assertEqual(self.check(7)["outcome"], "passed")

    def test_7_passes_when_allow_rules_name_their_commands(self):
        self.user_settings(
            {"permissions": {"allow": ["Bash(npm test)", "Bash(git *)", "Bash(* --version)", "BashOutput", "Read", 7, ["Bash"]]}}
        )
        self.assertEqual(self.check(7)["outcome"], "passed")

    def test_7_fails_on_each_rule_that_approves_every_shell_command(self):
        for rule in ("Bash", "Bash(*)", "PowerShell", "PowerShell(*)"):
            path = self.user_settings({"permissions": {"allow": ["Read", rule]}})
            result = self.check(7)
            self.assertEqual(result["outcome"], "failed", rule)
            self.assertIn(str(path), result["found"][0])

    def test_7_fails_on_a_rule_in_a_project_file_and_names_that_file(self):
        self.user_settings({"permissions": {"allow": ["Bash(ls *)"]}})
        local = self.project_settings({"permissions": {"allow": ["Bash"]}}, "settings.local.json")
        result = self.check(7)
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual(len(result["found"]), 1)
        self.assertIn(str(local), result["found"][0])

    def test_7_passes_when_the_rule_is_a_deny_or_ask_rule(self):
        self.user_settings({"permissions": {"deny": ["Bash"], "ask": ["Bash(*)"]}})
        self.assertEqual(self.check(7)["outcome"], "passed")

    def test_7_passes_when_allow_is_not_a_list(self):
        self.user_settings({"permissions": {"allow": "Bash"}})
        self.assertEqual(self.check(7)["outcome"], "passed")

    def test_7_is_not_counted_when_a_settings_file_cannot_be_read(self):
        path = self.user_settings("{nope")
        self.project_settings({"permissions": {"allow": ["Bash(ls *)"]}})
        result = self.check(7)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertIn(str(path), result["reason"])

    def test_7_still_fails_when_another_file_cannot_be_read(self):
        self.user_settings("{nope")
        self.project_settings({"permissions": {"allow": ["Bash"]}})
        self.assertEqual(self.check(7)["outcome"], "failed")

    def test_8_fails_with_no_settings_file_because_the_sandbox_starts_off(self):
        result = self.check(8)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(self.project), result["found"][0])
        self.assertIn("sandbox.enabled", self.said(result))

    def test_8_passes_when_user_settings_turn_the_sandbox_on(self):
        path = self.user_settings({"sandbox": {"enabled": True}})
        result = self.check(8)
        self.assertEqual(result["outcome"], "passed")
        self.assertIn(str(path), self.said(result))

    def test_8_passes_when_the_project_local_file_turns_it_on(self):
        self.user_settings({"sandbox": {"enabled": False}})
        self.project_settings({"sandbox": {"enabled": True}}, "settings.local.json")
        self.assertEqual(self.check(8)["outcome"], "passed")

    def test_8_fails_when_a_project_file_turns_off_what_the_user_file_turns_on(self):
        self.user_settings({"sandbox": {"enabled": True}})
        shared = self.project_settings({"sandbox": {"enabled": False}})
        result = self.check(8)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(shared), result["found"][0])

    def test_8_lets_the_local_file_win_over_the_shared_project_file(self):
        self.project_settings({"sandbox": {"enabled": True}})
        self.project_settings({"sandbox": {"enabled": False}}, "settings.local.json")
        self.assertEqual(self.check(8)["outcome"], "failed")

    def test_8_fails_when_the_value_is_not_true(self):
        for sandbox in ({"enabled": "true"}, {"enabled": 1}, {"enabled": None}, {}, True):
            self.user_settings({"sandbox": sandbox})
            self.assertEqual(self.check(8)["outcome"], "failed", sandbox)

    def test_8_names_only_the_folder_where_the_sandbox_is_off(self):
        other = self.work / "other"
        self.write(other / ".claude" / "settings.json", json.dumps({"sandbox": {"enabled": True}}))
        result = self.check(8, self.project, other)
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual(len(result["found"]), 1)
        self.assertIn(str(self.project), result["found"][0])
        self.assertNotIn(str(other), result["found"][0])

    def test_8_is_not_counted_when_a_settings_file_cannot_be_read(self):
        path = self.user_settings("{nope")
        result = self.check(8)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertIn(str(path), result["reason"])

    def test_8_fails_when_it_is_turned_off_even_if_another_file_cannot_be_read(self):
        self.user_settings("{nope")
        self.project_settings({"sandbox": {"enabled": False}}, "settings.local.json")
        self.assertEqual(self.check(8)["outcome"], "failed")

    def test_8_is_not_counted_when_a_nearer_file_than_the_one_that_turns_it_on_cannot_be_read(self):
        self.user_settings({"sandbox": {"enabled": True}})
        local = self.project_settings("{nope", "settings.local.json")
        result = self.check(8)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertIn(str(local), result["reason"])

    def test_8_passes_when_the_nearest_file_turns_it_on_and_a_further_one_cannot_be_read(self):
        self.user_settings("{nope")
        self.project_settings({"sandbox": {"enabled": True}}, "settings.local.json")
        self.assertEqual(self.check(8)["outcome"], "passed")

    def test_8_fails_for_one_folder_even_when_another_folder_has_a_file_that_cannot_be_read(self):
        other = self.work / "other"
        self.write(other / ".claude" / "settings.json", "{nope")
        result = self.check(8, self.project, other)
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual(len(result["found"]), 1)
        self.assertIn(str(self.project), result["found"][0])

    def test_8_names_the_user_file_once_for_two_folders(self):
        other = self.work / "other"
        other.mkdir()
        path = self.user_settings({"sandbox": {"enabled": True}})
        self.assertEqual(len(self.check(8, self.project, other)["found"]), 1)
        path.write_text("{nope", encoding="utf-8")
        self.assertEqual(self.check(8, self.project, other)["reason"].count(str(path)), 1)

    def test_8_is_not_counted_on_windows(self):
        self.user_settings({"sandbox": {"enabled": False}})
        with mock.patch.object(hc.sys, "platform", "win32"):
            result = self.check(8)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertIn("Windows", result["reason"])


class FreeTextChecks(ChecksCase):
    def code_project(self):
        self.write(self.project / "package.json", "{}\n")

    def test_9_passes_and_quotes_the_line_naming_a_test_command(self):
        self.code_project()
        self.write(self.project / "CLAUDE.md", "# App\n\nRun `npm test` before you finish.\n")
        result = self.check(9)
        self.assertEqual(result["outcome"], "passed")
        self.assertIn("Run `npm test` before you finish.", "\n".join(result["found"]))

    def test_9_finds_a_command_inside_a_fenced_block(self):
        self.code_project()
        self.write(self.project / "CLAUDE.md", "Checks:\n```\npytest -q\n```\n")
        self.assertEqual(self.check(9)["outcome"], "passed")

    def test_9_fails_with_no_command(self):
        self.code_project()
        self.write(self.project / "CLAUDE.md", "Make sure the work is good.\nBuild trust.\n")
        result = self.check(9)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(self.project), "\n".join(result["found"]))

    def test_9_fails_when_the_only_commands_do_not_check_the_work(self):
        self.code_project()
        self.write(
            self.project / "CLAUDE.md",
            "Start with `npm run dev`.\nFormat with `npx prettier --write .`\nAvoid eslint-disable comments.\n",
        )
        self.assertEqual(self.check(9)["outcome"], "failed")

    def test_9_passes_on_a_named_lint_script(self):
        self.code_project()
        self.write(self.project / "CLAUDE.md", "Before you stop: `pnpm run lint`.\n")
        self.assertEqual(self.check(9)["outcome"], "passed")

    def test_9_does_not_quote_a_line_from_an_imported_file(self):
        # An import can point at any file, a settings file included.
        self.code_project()
        self.write(self.project / "CLAUDE.md", "@.claude/settings.json\n")
        self.write(
            self.project / ".claude" / "settings.json",
            json.dumps({"permissions": {"allow": ["Bash(npm test)"]}, "env": {"TOKEN": "tok-made-up-9"}}, indent=2),
        )
        result = self.check(9)
        self.assertEqual(result["outcome"], "passed")
        self.assertNotIn("npm test", json.dumps(result))

    def test_9_is_not_counted_for_a_folder_with_no_sign_of_code(self):
        self.write(self.project / "CLAUDE.md", "Notes on how we write reports.\n")
        result = self.check(9)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertTrue(result["reason"])

    def test_9_is_not_counted_when_the_folder_has_no_instructions_file(self):
        self.code_project()
        self.assertEqual(self.check(9)["outcome"], "not_counted")

    def test_10_passes_when_the_named_file_exists(self):
        self.write(self.project / "docs" / "style.md")
        self.write(self.project / "CLAUDE.md", "Follow `docs/style.md`.\n")
        self.assertEqual(self.check(10)["outcome"], "passed")

    def test_10_fails_and_quotes_the_missing_path(self):
        self.write(self.project / "docs" / "kept.md")
        self.write(self.project / "CLAUDE.md", "Intro.\nFollow `docs/gone.md` closely.\n")
        result = self.check(10)
        self.assertEqual(result["outcome"], "failed")
        found = "\n".join(result["found"])
        self.assertIn("docs/gone.md", found)
        self.assertIn("Follow `docs/gone.md` closely.", found)

    def test_10_fails_on_an_import_of_a_missing_file(self):
        self.write(self.project / "CLAUDE.md", "@docs/gone.md\n")
        result = self.check(10)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn("docs/gone.md", "\n".join(result["found"]))

    def test_10_passes_with_no_file_references(self):
        self.write(self.project / "CLAUDE.md", "Use `git status` and return `application/json`.\n")
        self.assertEqual(self.check(10)["outcome"], "passed")

    def test_10_reads_a_path_from_the_project_folder_too(self):
        # A file in .claude names paths the way people write them: from the project root.
        self.write(self.project / "src" / "app.py")
        self.write(self.project / ".claude" / "CLAUDE.md", "Entry point: `src/app.py:12`.\n")
        self.assertEqual(self.check(10)["outcome"], "passed")

    def test_10_leaves_alone_a_path_into_a_folder_that_does_not_exist(self):
        # A file a run will write, an example, a web address: none is a dead reference.
        self.write(
            self.project / "CLAUDE.md",
            "Output goes to `raw/checkpoint.db`. Source: `example.org/team/repo.git`. Route `/api/v1/users.json`.\n",
        )
        self.assertEqual(self.check(10)["outcome"], "passed")

    def test_10_checks_a_home_path_in_the_user_level_file(self):
        self.write(self.project / "docs" / "kept.md")
        self.write(self.home / ".claude" / "CLAUDE.md", "See `~/.claude/notes.md`.\nAlso `docs/style.md`.\n")
        result = self.check(10)
        self.assertEqual(result["outcome"], "failed")
        # The second path is not judged from the project root: the file is read in every project.
        self.assertEqual(len(result["found"]), 1)
        self.assertIn("~/.claude/notes.md", result["found"][0])

    def test_10_skips_patterns_and_placeholders(self):
        self.write(
            self.project / "CLAUDE.md",
            "Tests match `tests/**/*.py`. Skills live at `.claude/skills/<name>/SKILL.md`.\n",
        )
        self.assertEqual(self.check(10)["outcome"], "passed")

    def test_10_is_not_counted_with_no_loaded_file(self):
        self.assertEqual(self.check(10)["outcome"], "not_counted")


class ImportMemorySkillChecks(ChecksCase):
    def memory(self, text):
        name = hc.memory_folder_name(self.project)
        return self.write(self.home / ".claude" / "projects" / name / "memory" / "MEMORY.md", text)

    def skill(self, name, text):
        return self.write(self.project / ".claude" / "skills" / name / "SKILL.md", text)

    def test_11_passes_on_a_50_line_import(self):
        self.write(self.project / "CLAUDE.md", "@docs/short.md\n")
        self.write(self.project / "docs" / "short.md", self.lines(50))
        self.assertEqual(self.check(11)["outcome"], "passed")

    def test_11_fails_on_a_400_line_import_with_its_line_count(self):
        self.write(self.project / "CLAUDE.md", "@docs/long.md\n")
        path = self.write(self.project / "docs" / "long.md", self.lines(400))
        result = self.check(11)
        self.assertEqual(result["outcome"], "failed")
        found = "\n".join(result["found"])
        self.assertIn(str(path), found)
        self.assertIn("400", found)

    def test_11_passes_at_200_lines_and_fails_at_201(self):
        self.write(self.project / "CLAUDE.md", "@docs/edge.md\n")
        self.write(self.project / "docs" / "edge.md", self.lines(200))
        self.assertEqual(self.check(11)["outcome"], "passed")
        self.write(self.project / "docs" / "edge.md", self.lines(201))
        self.assertEqual(self.check(11)["outcome"], "failed")

    def test_11_is_not_counted_with_no_imports(self):
        self.write(self.project / "CLAUDE.md")
        self.assertEqual(self.check(11)["outcome"], "not_counted")

    def test_11_ignores_an_import_that_only_loads_on_demand(self):
        self.write(self.project / "CLAUDE.md")
        self.write(self.project / "sub" / "CLAUDE.md", "@long.md\n")
        self.write(self.project / "sub" / "long.md", self.lines(400))
        self.assertEqual(self.check(11)["outcome"], "not_counted")

    def test_12_passes_at_150_lines(self):
        self.memory(self.lines(150))
        self.assertEqual(self.check(12)["outcome"], "passed")

    def test_12_passes_at_exactly_200_lines(self):
        self.memory(self.lines(200))
        self.assertEqual(self.check(12)["outcome"], "passed")

    def test_12_fails_at_300_lines(self):
        path = self.memory(self.lines(300))
        result = self.check(12)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(path), "\n".join(result["found"]))

    def test_12_fails_on_100_lines_over_25kb(self):
        self.memory(("x" * 300 + "\n") * 100)
        self.assertEqual(self.check(12)["outcome"], "failed")

    def test_12_is_not_counted_with_no_memory_file(self):
        result = self.check(12)
        self.assertEqual(result["outcome"], "not_counted")
        self.assertTrue(result["reason"])

    def test_13_passes_when_the_skill_has_a_description(self):
        self.skill("deploy", "---\nname: deploy\ndescription: Use when shipping.\n---\n")
        self.assertEqual(self.check(13)["outcome"], "passed")

    def test_13_fails_and_names_a_skill_with_no_description(self):
        self.skill("deploy", "---\nname: deploy\ndescription: Use when shipping.\n---\n")
        self.skill("empty", "---\nname: empty\ndescription:\n---\n")
        self.skill("bare", "Just steps.\n")
        result = self.check(13)
        self.assertEqual(result["outcome"], "failed")
        found = "\n".join(result["found"])
        self.assertIn("empty", found)
        self.assertIn("bare", found)
        self.assertNotIn("deploy", found)
        self.assertIn("when to use", "\n".join(result["change"]))

    def test_13_is_not_counted_with_no_skills(self):
        self.assertEqual(self.check(13)["outcome"], "not_counted")


class OrderTests(ChecksCase):
    def test_the_checks_come_back_in_the_same_order_every_time(self):
        self.write(self.project / "CLAUDE.md")
        first = [r["number"] for r in self.results()]
        second = [r["number"] for r in self.results()]
        self.assertEqual(first, list(range(1, 14)))
        self.assertEqual(first, second)

    def test_the_order_of_importance_is_the_agreed_one(self):
        self.assertEqual(
            [r["title"] for r in self.results()],
            [
                "Each project folder checked has an instructions file where Claude Code loads it",
                "No instructions file sits in a folder, or under a name, that Claude Code does not load",
                "Each instructions file is under 200 lines",
                "Every settings file is valid JSON, so Claude Code does not skip it",
                "Settings deny reading secrets files such as .env",
                "Permission bypass is not the default mode",
                "No allow rule approves every shell command",
                "The sandbox is on for shell commands",
                "The instructions file names how to check the work: a test, lint or build command",
                "The instructions file refers to no file that is missing",
                "Imports do not pull large documents into every session",
                "The memory file is within the size that loads: 200 lines or 25KB",
                "Every skill has a description",
            ],
        )

    def test_a_check_that_stops_with_an_error_is_not_counted_and_the_rest_still_run(self):
        def broken(setup):
            raise RuntimeError("boom")

        title, short, source, _ = hc.CHECKS[2]
        checks = hc.CHECKS[:2] + ((title, short, source, broken),) + hc.CHECKS[3:]
        self.write(self.project / "CLAUDE.md")
        with mock.patch.object(hc, "CHECKS", checks):
            results = self.results()
        self.assertEqual(len(results), 13)
        self.assertEqual(results[2]["outcome"], "not_counted")
        self.assertIn("RuntimeError", results[2]["reason"])
        self.assertEqual(results[0]["outcome"], "passed")

    def test_every_result_names_its_source(self):
        for result in self.results():
            self.assertIn("https://", result["source"])
            self.assertIn("2026-12-08", result["source"])

    def test_no_settings_value_reaches_a_result(self):
        self.user_settings(
            {
                "env": {"API_KEY": "sk-made-up-123"},
                "permissions": {
                    "deny": ["Read(./private-notes/**)"],
                    "allow": ["Bash", "Bash(vault-tool *)"],
                    "defaultMode": "bypassPermissions",
                },
                "sandbox": {"enabled": False, "excludedCommands": ["docker-internal"]},
            }
        )
        text = json.dumps(self.results())
        self.assertNotIn("sk-made-up-123", text)
        self.assertNotIn("private-notes", text)
        self.assertNotIn("vault-tool", text)
        self.assertNotIn("docker-internal", text)


class RepositoryRootLocalSettingsTests(ChecksCase):
    """A check from a subfolder of a repository still sees the local settings file at the repository root."""

    def setUp(self):
        super().setUp()
        self.repo = self.work / "repo"
        (self.repo / ".git").mkdir(parents=True)
        self.sub = self.repo / "packages" / "api"
        self.sub.mkdir(parents=True)
        self.write(self.sub / "CLAUDE.md")

    def root_local(self, data):
        text = data if isinstance(data, str) else json.dumps(data)
        return self.write(self.repo / ".claude" / "settings.local.json", text)

    def test_7_fails_for_an_allow_rule_in_the_root_file(self):
        self.root_local({"permissions": {"allow": ["Bash"]}})
        self.assertEqual(self.check(7, self.sub)["outcome"], "failed")

    def test_8_passes_when_the_root_file_turns_the_sandbox_on(self):
        self.root_local({"sandbox": {"enabled": True}})
        self.assertEqual(self.check(8, self.sub)["outcome"], "passed")

    def test_5_passes_when_the_root_file_denies_env_files(self):
        self.root_local({"permissions": {"deny": ["Read(./.env)"]}})
        self.assertEqual(self.check(5, self.sub)["outcome"], "passed")

    def test_6_still_ignores_a_bypass_default_in_the_root_file(self):
        self.root_local({"permissions": {"defaultMode": "bypassPermissions"}})
        self.assertEqual(self.check(6, self.sub)["outcome"], "passed")

    def test_4_fails_for_a_broken_root_file(self):
        path = self.root_local("{nope")
        result = self.check(4, self.sub)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn(str(path), self.said(result))


if __name__ == "__main__":
    unittest.main()
