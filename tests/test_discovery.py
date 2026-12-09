import os
import unittest
from unittest import mock

from support import SetupCase, hc


class LoadStatusTests(SetupCase):
    def test_claude_md_at_project_root_loads_at_launch(self):
        path = self.write(self.project / "CLAUDE.md")
        self.assertEqual(self.status(path), "launch")

    def test_claude_md_in_parent_folder_loads_at_launch(self):
        path = self.write(self.work / "CLAUDE.md")
        self.assertEqual(self.status(path), "launch")

    def test_dot_claude_claude_md_loads_at_launch(self):
        path = self.write(self.project / ".claude" / "CLAUDE.md")
        self.assertEqual(self.status(path), "launch")

    def test_claude_md_two_folders_down_loads_on_demand(self):
        path = self.write(self.project / "a" / "b" / "CLAUDE.md")
        self.assertEqual(self.status(path), "on_demand")

    def test_agents_md_alone_loads_at_launch(self):
        path = self.write(self.project / "AGENTS.md")
        self.assertEqual(self.status(path), "launch")

    def test_agents_md_beside_claude_md_is_not_loaded(self):
        self.write(self.project / "CLAUDE.md", "Use tabs.\n")
        path = self.write(self.project / "AGENTS.md")
        self.assertEqual(self.status(path), "not_loaded")

    def test_agents_md_imported_by_claude_md_is_loaded(self):
        self.write(self.project / "CLAUDE.md", "@AGENTS.md\n")
        path = self.write(self.project / "AGENTS.md")
        self.assertEqual(self.status(path), "launch")

    def test_agents_md_beside_claude_local_md_is_not_loaded(self):
        self.write(self.project / "CLAUDE.local.md")
        path = self.write(self.project / "AGENTS.md")
        self.assertEqual(self.status(path), "not_loaded")

    def test_agents_md_that_claude_md_links_to_is_loaded(self):
        path = self.write(self.project / "AGENTS.md")
        os.symlink(path, self.project / "CLAUDE.md")
        self.assertEqual(self.status(path), "launch")

    def test_sibling_folder_file_is_not_loaded_for_this_project(self):
        path = self.write(self.work / "other" / "CLAUDE.md")
        self.assertEqual(self.status(path), "not_loaded")

    def test_sibling_folder_is_not_searched_when_the_project_has_its_own_file(self):
        self.write(self.project / "CLAUDE.md")
        path = self.write(self.work / "other" / "CLAUDE.md")
        self.assertIsNone(self.status(path))

    def test_user_level_file_loads_at_launch(self):
        path = self.write(self.home / ".claude" / "CLAUDE.md")
        self.assertEqual(self.status(path), "launch")

    def test_user_level_file_does_not_stop_agents_md_loading(self):
        # The project sits under the home folder, so the walk upward passes it.
        project = self.home / "code" / "app"
        project.mkdir(parents=True)
        self.write(self.home / ".claude" / "CLAUDE.md")
        path = self.write(project / "AGENTS.md")
        self.assertEqual(self.status(path, self.found(project)), "launch")

    def test_file_saved_with_a_txt_ending_is_not_loaded(self):
        path = self.write(self.project / "CLAUDE.md.txt")
        self.assertEqual(self.status(path), "not_loaded")

    def test_a_local_file_inside_dot_claude_is_not_given_a_wrong_name(self):
        path = self.write(self.project / ".claude" / "CLAUDE.local.md.txt")
        self.assertIsNone(self.status(path))

    def test_lowercase_name_follows_the_disk(self):
        path = self.write(self.project / "claude.md")
        case_sensitive = not (self.project / "CLAUDE.md").exists()
        if case_sensitive:
            self.assertEqual(self.status(path), "not_loaded")
        else:
            self.assertEqual(self.status(self.project / "CLAUDE.md"), "launch")

    def test_node_modules_is_skipped(self):
        path = self.write(self.project / "node_modules" / "pkg" / "CLAUDE.md")
        self.assertIsNone(self.status(path))


class ImportTests(SetupCase):
    def imports(self):
        return {
            os.path.basename(entry["path"]): entry
            for entry in self.found()["projects"][0]["imports"]
        }

    def test_chain_is_followed_four_hops_and_no_further(self):
        self.write(self.project / "CLAUDE.md", "@f1.md\n")
        for n in range(1, 5):
            self.write(self.project / ("f%d.md" % n), "@f%d.md\n" % (n + 1))
        self.write(self.project / "f5.md", "the end\n")
        found = self.imports()
        self.assertEqual(sorted(found), ["f1.md", "f2.md", "f3.md", "f4.md"])
        self.assertEqual(found["f4.md"]["hop"], 4)

    def test_path_in_backticks_is_not_followed(self):
        self.write(self.project / "notes.md")
        for text in ("Do not import `@notes.md` here.\n", "Run `cat @notes.md first` to see it.\n"):
            self.write(self.project / "CLAUDE.md", text)
            self.assertEqual(self.imports(), {}, text)

    def test_path_in_a_fenced_block_is_not_followed(self):
        self.write(self.project / "CLAUDE.md", "```\n@notes.md\n```\n")
        self.write(self.project / "notes.md")
        self.assertEqual(self.imports(), {})

    def test_missing_target_is_recorded(self):
        self.write(self.project / "CLAUDE.md", "See @docs/gone.md for more.\n")
        found = self.imports()
        self.assertFalse(found["gone.md"]["exists"])

    def test_import_resolves_from_the_folder_of_the_file_that_names_it(self):
        self.write(self.project / "CLAUDE.md", "@docs/a.md\n")
        self.write(self.project / "docs" / "a.md", "@b.md\n")
        self.write(self.project / "docs" / "b.md", self.lines(7))
        found = self.imports()
        self.assertTrue(found["b.md"]["exists"])
        self.assertEqual(found["b.md"]["lines"], 7)

    def test_home_import_uses_the_home_folder_given(self):
        self.write(self.project / "CLAUDE.md", "@~/.claude/mine.md\n")
        self.write(self.home / ".claude" / "mine.md")
        self.assertTrue(self.imports()["mine.md"]["exists"])

    def test_a_file_imported_at_launch_and_on_demand_counts_as_launch(self):
        # The subfolder sorts first, so only the launch-first order gives this result.
        self.write(self.project / "a" / "CLAUDE.md", "@../shared.md\n")
        self.write(self.project / "CLAUDE.md", "@shared.md\n")
        self.write(self.project / "shared.md")
        self.assertTrue(self.imports()["shared.md"]["launch"])

    def test_an_import_at_the_end_of_a_sentence_is_followed(self):
        self.write(self.project / "CLAUDE.md", "Read @docs/big.md.\n")
        self.write(self.project / "docs" / "big.md", self.lines(3))
        self.assertTrue(self.imports()["big.md"]["exists"])

    def test_a_web_or_mail_handle_is_not_a_missing_file(self):
        self.write(self.project / "CLAUDE.md", "Twelve @example.ai accounts. Ask @sam.me or @acme.xyz first.\n")
        self.assertEqual(self.imports(), {})

    def test_a_missing_file_named_without_a_folder_is_still_recorded(self):
        self.write(self.project / "CLAUDE.md", "See @NOTES.md and @deploy.yaml\n")
        found = self.imports()
        self.assertEqual(sorted(found), ["NOTES.md", "deploy.yaml"])
        self.assertFalse(found["NOTES.md"]["exists"])

    def test_a_mention_that_is_not_a_file_is_ignored(self):
        self.write(self.project / "CLAUDE.md", "Ask @sam before merging.\n")
        self.assertEqual(self.imports(), {})


class SettingsSkillsMemoryTests(SetupCase):
    def test_settings_with_a_syntax_error_are_recorded_as_unreadable(self):
        self.write(self.home / ".claude" / "settings.json", '{"permissions": ')
        self.write(self.project / "CLAUDE.md")
        setup = self.found()
        self.assertIsNotNone(setup["user"]["settings"]["error"])
        self.assertIsNone(setup["user"]["settings"]["data"])
        self.assertEqual(self.status(self.project / "CLAUDE.md", setup), "launch")

    def test_project_and_local_settings_are_read(self):
        self.write(self.project / ".claude" / "settings.json", '{"a": 1}')
        self.write(self.project / ".claude" / "settings.local.json", '{"b": 2}')
        settings = self.found()["projects"][0]["settings"]
        self.assertEqual([s["data"] for s in settings], [{"a": 1}, {"b": 2}])

    def test_home_without_dot_claude_gives_an_empty_result(self):
        setup = self.found()
        self.assertEqual(setup["user"]["instructions"], [])
        self.assertEqual(setup["user"]["skills"], [])
        self.assertFalse(setup["user"]["settings"]["exists"])
        project = setup["projects"][0]
        self.assertEqual(project["instructions"], [])
        self.assertEqual(project["imports"], [])
        self.assertEqual(project["skills"], [])
        self.assertFalse(project["memory"]["exists"])

    def test_skills_are_listed_with_their_description(self):
        self.write(
            self.home / ".claude" / "skills" / "deploy" / "SKILL.md",
            "---\nname: deploy\ndescription: Use when shipping to staging.\n---\nSteps.\n",
        )
        self.write(
            self.project / ".claude" / "skills" / "bare" / "SKILL.md", "No frontmatter.\n"
        )
        setup = self.found()
        self.assertEqual(
            setup["user"]["skills"][0]["description"], "Use when shipping to staging."
        )
        self.assertIsNone(setup["projects"][0]["skills"][0]["description"])

    def test_description_written_over_several_lines_is_read(self):
        self.write(
            self.project / ".claude" / "skills" / "long" / "SKILL.md",
            "---\ndescription: >\n  Use when the build\n  is red.\nname: long\n---\n",
        )
        skill = self.found()["projects"][0]["skills"][0]
        self.assertEqual(skill["description"], "Use when the build is red.")

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs file permissions")
    def test_folders_that_cannot_be_read_do_not_stop_the_run(self):
        self.write(self.project / "CLAUDE.md", "@private/notes.md\n")
        locked = [
            self.write(self.project / "private" / "notes.md").parent,
            self.write(self.project / "sub" / ".claude" / "CLAUDE.md").parent,
            self.write(self.project / ".claude" / "skills" / "one" / "SKILL.md").parent.parent,
            self.write(self.home / ".claude" / "settings.json", "{}").parent,
        ]
        for folder in locked:
            os.chmod(folder, 0)
            self.addCleanup(os.chmod, folder, 0o700)
        setup = self.found()
        self.assertEqual(self.status(self.project / "CLAUDE.md", setup), "launch")
        self.assertEqual(setup["projects"][0]["skills"], [])
        self.assertEqual(len(hc.run_checks(setup)), 13)

    def test_memory_folder_name_replaces_every_other_character(self):
        self.assertEqual(hc.memory_folder_name("/tmp/x/my.proj"), "-tmp-x-my-proj")

    def test_memory_file_is_found_under_the_project_name(self):
        name = hc.memory_folder_name(self.project)
        path = self.write(
            self.home / ".claude" / "projects" / name / "memory" / "MEMORY.md",
            self.lines(12),
        )
        memory = self.found()["projects"][0]["memory"]
        self.assertEqual(memory["path"], str(path))
        self.assertTrue(memory["exists"])
        self.assertEqual(memory["lines"], 12)

    def test_subfolder_of_a_repository_uses_the_repository_root(self):
        (self.project / ".git").mkdir()
        sub = self.project / "services" / "api"
        sub.mkdir(parents=True)
        name = hc.memory_folder_name(self.project)
        path = self.write(self.home / ".claude" / "projects" / name / "memory" / "MEMORY.md")
        self.assertEqual(self.found(sub)["projects"][0]["memory"]["path"], str(path))

    def test_worktree_uses_its_main_repository(self):
        main = self.work / "main"
        tree = self.work / "tree"
        (main / ".git" / "worktrees" / "tree").mkdir(parents=True)
        self.write(tree / ".git", "gitdir: %s/.git/worktrees/tree\n" % main)
        name = hc.memory_folder_name(main)
        path = self.write(self.home / ".claude" / "projects" / name / "memory" / "MEMORY.md")
        self.assertEqual(self.found(tree)["projects"][0]["memory"]["path"], str(path))


class RepositoryRootSettingsTests(SetupCase):
    """Started in a subfolder of a git repository, Claude Code reads the local settings file at the repository root."""

    def repo(self):
        repo = self.work / "repo"
        (repo / ".git").mkdir(parents=True)
        sub = repo / "packages" / "api"
        sub.mkdir(parents=True)
        return repo, sub

    def paths(self, folder):
        return [s["path"] for s in self.found(folder)["projects"][0]["settings"]]

    def test_the_local_file_at_the_repository_root_is_read_from_a_subfolder(self):
        repo, sub = self.repo()
        root_file = self.write(repo / ".claude" / "settings.local.json", '{"a": 1}')
        settings = self.found(sub)["projects"][0]["settings"]
        self.assertEqual(settings[-1]["path"], str(root_file))
        self.assertEqual(settings[-1]["data"], {"a": 1})

    def test_the_file_an_older_version_left_in_the_subfolder_is_read_too_and_the_root_file_comes_last(self):
        repo, sub = self.repo()
        old = self.write(sub / ".claude" / "settings.local.json", '{"b": 2}')
        root_file = self.write(repo / ".claude" / "settings.local.json", '{"a": 1}')
        paths = self.paths(sub)
        self.assertIn(str(old), paths)
        self.assertEqual(paths[-1], str(root_file))

    def test_the_shared_file_is_still_read_only_from_the_folder_given(self):
        repo, sub = self.repo()
        self.write(repo / ".claude" / "settings.json", '{"a": 1}')
        self.assertNotIn(str(repo / ".claude" / "settings.json"), self.paths(sub))

    def test_a_check_from_the_repository_root_lists_the_local_file_once(self):
        repo, _ = self.repo()
        self.write(repo / ".claude" / "settings.local.json", "{}")
        self.assertEqual(self.paths(repo).count(str(repo / ".claude" / "settings.local.json")), 1)

    def test_outside_a_repository_there_is_no_root_file(self):
        sub = self.work / "plain" / "deep"
        sub.mkdir(parents=True)
        self.write(self.work / "plain" / ".claude" / "settings.local.json", "{}")
        self.assertNotIn(str(self.work / "plain" / ".claude" / "settings.local.json"), self.paths(sub))

    def test_a_repository_rooted_at_the_home_folder_keeps_the_file_in_the_folder(self):
        (self.home / ".git").mkdir()
        sub = self.home / "notes"
        sub.mkdir()
        self.write(self.home / ".claude" / "settings.local.json", "{}")
        self.assertNotIn(str(self.home / ".claude" / "settings.local.json"), self.paths(sub))

    def test_on_windows_the_file_stays_in_the_folder(self):
        repo, sub = self.repo()
        self.write(repo / ".claude" / "settings.local.json", "{}")
        with mock.patch.object(hc, "_is_windows", return_value=True):
            self.assertNotIn(str(repo / ".claude" / "settings.local.json"), self.paths(sub))

    def test_a_repository_the_user_does_not_own_keeps_the_file_in_the_folder(self):
        repo, sub = self.repo()
        self.write(repo / ".claude" / "settings.local.json", "{}")
        with mock.patch.object(hc, "_owned_by_user", return_value=False):
            self.assertNotIn(str(repo / ".claude" / "settings.local.json"), self.paths(sub))

    def test_one_entry_the_user_does_not_own_is_enough_to_keep_the_file_in_the_folder(self):
        for part in ("", ".git", ".claude"):
            with self.subTest(foreign=part or "repository root"):
                self.setUp()
                repo, sub = self.repo()
                self.write(repo / ".claude" / "settings.local.json", "{}")
                foreign = str(repo / part) if part else str(repo)
                with mock.patch.object(hc, "_owned_by_user", side_effect=lambda p: str(p) != foreign):
                    self.assertNotIn(str(repo / ".claude" / "settings.local.json"), self.paths(sub))

    def test_a_worktree_uses_the_file_at_the_main_checkout(self):
        main = self.work / "main"
        tree = self.work / "tree"
        (main / ".git" / "worktrees" / "tree").mkdir(parents=True)
        self.write(tree / ".git", "gitdir: %s/.git/worktrees/tree\n" % main)
        root_file = self.write(main / ".claude" / "settings.local.json", "{}")
        self.assertEqual(self.paths(tree)[-1], str(root_file))


if __name__ == "__main__":
    unittest.main()
