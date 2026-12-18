"""Tests for the advisory items from Anthropic's Dec 2026 best-practices post: found, clean, never scored."""
import json

from support import SetupCase, hc

SECRET = "sk-live-VERY-SECRET-0123456789"
SKILL = "---\nname: %s\ndescription: Use when checking.\n---\n%s"


class PracticeCase(SetupCase):
    def items(self, *folders):
        return {item["id"]: item for item in hc.advisory_items(self.found(*folders))}

    def claude_md(self, text):
        return self.write(self.project / "CLAUDE.md", "# Project\n\nRun `pytest -q` to verify.\n" + text)

    def settings(self, data, user=False):
        base = self.home if user else self.project
        return self.write(base / ".claude" / "settings.json", json.dumps(data))

    def code_project(self):
        self.write(self.project / "pyproject.toml", "[project]\nname = 'x'\n")


class CodebaseDescriptionTests(PracticeCase):
    def test_folder_lines_are_found(self):
        self.claude_md("- `src/` - the app\n- `tests/`: unit tests\n- docs/ - the docs\n")
        found = self.items()["a-codebase-description"]["found"]
        self.assertEqual(len(found), 1)
        self.assertIn("3 lines describe folders", found[0])

    def test_a_tree_in_a_fence_is_found(self):
        self.claude_md("```\nproj/\n├── src/\n│   └── app.py\n└── tests/\n```\n")
        self.assertIn("a-codebase-description", self.items())

    def test_a_layout_heading_with_one_line_is_found(self):
        self.claude_md("## Project structure\n\nThe api directory holds the handlers.\n")
        self.assertIn("a-codebase-description", self.items())

    def test_two_lines_or_gotchas_are_clean(self):
        self.claude_md("- `src/` - the app\n- `tests/`: unit tests\nThe build cache in /tmp goes stale: delete it.\n")
        self.assertNotIn("a-codebase-description", self.items())


class ThinkHardTests(PracticeCase):
    def test_think_hard_lines_are_found_in_instructions_and_skills(self):
        self.claude_md("Think hard before you change the schema.\nBe thorough.\nultrathink on bugs.\n")
        self.write(self.project / ".claude" / "skills" / "deep" / "SKILL.md", SKILL % ("deep", "Think step by step.\n"))
        found = self.items()["a-think-hard"]["found"]
        self.assertEqual(len(found), 4)
        self.assertIn("line 4:", found[0])

    def test_plain_words_and_code_are_clean(self):
        self.claude_md("I think the hard part is the cache.\n```\nthink hard\n```\nThoroughly test the parser.\n")
        self.assertNotIn("a-think-hard", self.items())


class ProcedureTests(PracticeCase):
    def test_five_numbered_steps_are_found_with_their_heading(self):
        self.claude_md("## Release\n\n1. Bump the version.\n2. Tag.\n   Use a signed tag.\n3. Build.\n4. Upload.\n5. Announce.\n")
        found = self.items()["a-procedure-in-instructions"]["found"]
        self.assertEqual(len(found), 1)
        self.assertIn("5 numbered steps", found[0])
        self.assertIn('"## Release"', found[0])

    def test_four_steps_or_a_broken_list_is_clean(self):
        self.claude_md("1. a\n2. b\n3. c\n4. d\n\nSome text.\n\n1. e\n2. f\n")
        self.assertNotIn("a-procedure-in-instructions", self.items())

    def test_steps_in_a_skill_are_fine(self):
        body = "1. a\n2. b\n3. c\n4. d\n5. e\n"
        self.write(self.project / ".claude" / "skills" / "release" / "SKILL.md", SKILL % ("release", body))
        self.assertNotIn("a-procedure-in-instructions", self.items())


class BroadAllowTests(PracticeCase):
    def test_wildcard_rules_on_risky_commands_are_found(self):
        self.settings({"permissions": {"allow": ["Bash(git push *)", "Bash(git:*)", "Bash(curl*)", "Bash(npm test)"]}})
        found = self.items()["a-broad-allow"]["found"]
        self.assertEqual(len(found), 3)
        self.assertIn("also allows git push", found[0])
        self.assertIn("git push, git reset, git clean and", found[1])

    def test_safe_or_exact_rules_are_clean(self):
        rules = ["Bash(git status)", "Bash(git diff *)", "Bash(npm run test *)", "Bash(git push origin main)", "Bash(*)", "Read(*)"]
        self.settings({"permissions": {"allow": rules}}, user=True)
        self.assertNotIn("a-broad-allow", self.items())

    def test_covered_commands(self):
        self.assertEqual(hc._risky_covered("Bash(gh pr merge *)"), ["gh pr merge"])
        self.assertIn("gh api", hc._risky_covered("Bash(gh *)"))
        self.assertEqual(hc._risky_covered("Bash(rmdir *)"), [])
        self.assertEqual(hc._risky_covered("Bash(sudo:*)"), ["sudo"])


class StopHookTests(PracticeCase):
    def stop(self, command, args=None, user=False):
        hook = {"type": "command", "command": command}
        if args:
            hook["args"] = args
        self.settings({"hooks": {"Stop": [{"hooks": [hook]}]}}, user=user)

    def test_a_script_that_exits_1_is_found(self):
        self.write(self.project / ".claude" / "hooks" / "on-stop.sh", "#!/bin/bash\nbash check.sh || exit 1\nexit 0\n")
        self.stop("bash", ["${CLAUDE_PROJECT_DIR}/.claude/hooks/on-stop.sh"])
        found = self.items()["a-stop-hook-exit-one"]["found"]
        self.assertEqual(len(found), 1)
        self.assertIn("on-stop.sh exits 1 and never 2", found[0])

    def test_an_inline_command_that_exits_1_is_found(self):
        self.stop("npm test || exit 1", user=True)
        self.assertIn("its command exits 1", self.items()["a-stop-hook-exit-one"]["found"][0])

    def test_exit_2_or_other_events_are_clean(self):
        self.write(self.project / "on-stop.sh", "#!/bin/bash\n[ -f x ] || exit 1\nbash check.sh || exit 2\n")
        self.stop("bash on-stop.sh")
        self.assertNotIn("a-stop-hook-exit-one", self.items())
        self.settings({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "exit 1"}]}]}})
        self.assertNotIn("a-stop-hook-exit-one", self.items())

    def test_the_script_text_is_never_shown(self):
        self.write(self.project / "on-stop.sh", "TOKEN=%s\nexit 1\n" % SECRET)
        self.stop("bash ./on-stop.sh")
        found = self.items()["a-stop-hook-exit-one"]["found"]
        self.assertNotIn(SECRET, "".join(found))


class VerifyAndReviewTests(PracticeCase):
    def test_a_code_project_without_them_is_listed(self):
        self.code_project()
        items = self.items()
        self.assertIn("a-no-verify-skill", items)
        self.assertIn("a-no-review-md", items)

    def test_a_verify_skill_and_review_md_close_them(self):
        self.code_project()
        self.write(self.project / ".claude" / "skills" / "verify" / "SKILL.md", SKILL % ("verify", "Run it.\n"))
        self.write(self.project / "REVIEW.md", "# Review\n")
        items = self.items()
        self.assertNotIn("a-no-verify-skill", items)
        self.assertNotIn("a-no-review-md", items)

    def test_review_md_at_the_repository_root_counts(self):
        self.write(self.work / ".git" / "HEAD", "ref: refs/heads/main\n")
        self.write(self.work / "REVIEW.md", "# Review\n")
        self.code_project()
        self.assertNotIn("a-no-review-md", self.items())

    def test_a_folder_without_code_is_not_listed(self):
        items = self.items()
        self.assertNotIn("a-no-verify-skill", items)
        self.assertNotIn("a-no-review-md", items)


class ShapeTests(PracticeCase):
    def test_ids_titles_sources_and_prompts(self):
        self.assertEqual(len(hc.PRACTICE_IDS), len(set(hc.PRACTICE_IDS)))
        self.assertFalse(set(hc.PRACTICE_IDS) & set(hc.ADVISORY_IDS))
        for item_id, title, source, prompt in hc.PRACTICE_INFO:
            self.assertRegex(item_id, hc._PLAN_ID.pattern)
            self.assertIn("claude.dev/blog/", source)
            self.assertTrue(prompt.endswith(hc._PLAN))
            self.assertTrue(title)
        self.assertEqual(set(hc.practice_hits(self.found())), set(hc.PRACTICE_IDS))

    def test_they_never_change_the_score_or_json(self):
        self.code_project()
        self.claude_md("Plan a.\n- a\n- b\n- c\n")
        self.settings({"permissions": {"allow": ["Bash(git status)"]}})
        before = hc.score(hc.run_checks(self.found()))
        self.claude_md("Think hard.\n- `src/` - a\n- `lib/` - b\n- `bin/` - c\n")
        self.settings({"permissions": {"allow": ["Bash(git push *)"]}})
        self.assertIn("a-think-hard", self.items())
        self.assertEqual(before, hc.score(hc.run_checks(self.found())))

    def test_a_planned_item_closes_next_week(self):
        self.assertEqual(hc._plan_title("a-think-hard"), "Instructions ask Claude to think hard or be thorough (not scored)")
        rows = hc.plan_closure(["a-think-hard", "a-no-review-md"], [], [{"id": "a-no-review-md"}])
        self.assertEqual(rows, [("a-think-hard", "Closed"), ("a-no-review-md", "Still open")])
