import json
import os
import py_compile
import re
import tempfile
import unittest

import common
from helpers import PLUGIN, ROOT, SCRIPTS


def load(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return json.load(f)


def common_version():
    import common
    return common.VERSION


class Manifests(unittest.TestCase):
    def test_parse(self):
        for p in ("plugins/usage-tracking/.claude-plugin/plugin.json", "plugins/usage-tracking/hooks/hooks.json",
                  ".claude-plugin/marketplace.json", "plugins/usage-tracking/config/defaults.json",
                  "examples/usage.json"):
            self.assertIsInstance(load(*p.split("/")), dict, p)

    def test_names_match(self):
        plugin = load("plugins", "usage-tracking", ".claude-plugin", "plugin.json")
        mk = load(".claude-plugin", "marketplace.json")
        self.assertEqual(plugin["name"], "usage-tracking")
        self.assertEqual(mk["plugins"][0]["name"], plugin["name"])
        self.assertEqual(mk["plugins"][0]["source"], "./plugins/usage-tracking")
        self.assertNotIn("userConfig", plugin)
        self.assertEqual(mk["name"], "usage-tracking")
        self.assertFalse(os.path.exists(os.path.join(ROOT, "examples", "project-settings.json")))
        self.assertNotIn("team-skills", json.dumps(mk))

    def test_version_fallback_matches_manifest(self):
        import common
        self.assertEqual(common.VERSION, load("plugins", "usage-tracking", ".claude-plugin", "plugin.json")["version"])
        self.assertEqual(common.DEFAULTS, load("plugins", "usage-tracking", "config", "defaults.json"))

    def test_version_and_notice_for_the_session_summary(self):
        self.assertEqual(load("plugins", "usage-tracking", ".claude-plugin", "plugin.json")["version"], "0.4.0")
        self.assertEqual(common_version(), "0.4.0")
        import common
        self.assertEqual(common.NOTICE_VERSION, 6)
        self.assertIs(load("plugins", "usage-tracking", "config", "defaults.json")["session_summary"], True)

    def test_hooks(self):
        h = load("plugins", "usage-tracking", "hooks", "hooks.json")
        self.assertIn("hooks", h)
        hooks = h["hooks"]
        self.assertEqual(set(hooks), {"SessionStart", "UserPromptExpansion", "PreToolUse", "SessionEnd"})
        for ev, groups in hooks.items():
            for g in groups:
                for cmd in g["hooks"]:
                    self.assertEqual(cmd["command"], "sh")
                    self.assertEqual(cmd["args"], ["${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh"])
                    self.assertEqual(bool(cmd.get("async")), ev in ("UserPromptExpansion", "PreToolUse"), ev)
        self.assertEqual(hooks["SessionEnd"][0]["hooks"][0]["timeout"], 1)  # the parent does no git and no file read
        self.assertFalse(hooks["SessionEnd"][0]["hooks"][0].get("async"))
        rx = re.compile(hooks["PreToolUse"][0]["matcher"])
        for ok in ("Skill", "Agent", "Task", "mcp__a__b"):
            self.assertTrue(rx.search(ok), ok)
        for bad in ("TaskCreate", "Bash", "NotebookEdit", "TaskOutput", "SkillX"):
            self.assertFalse(rx.search(bad), bad)

    KEY = "phc_" + "W59pgrb4dasXN3fIiFqPvF4nCSGLS4fH7MzYZEIemEt"  # split so this file is not a second copy

    def test_defaults_ship_settled_posthog_settings(self):
        d = load("plugins", "usage-tracking", "config", "defaults.json")
        self.assertEqual(d["posthog_key"], self.KEY)
        self.assertEqual(d["posthog_host"], "https://us.i.posthog.com")
        self.assertEqual(d["identity"], "email")
        self.assertEqual(d["capture_path"], "/i/v0/e/")
        self.assertEqual(common.DEFAULTS, {k: d[k] for k in common.DEFAULTS})  # built-in fallback matches

    def test_no_other_real_keys(self):
        """Exactly one real key is allowed, and only in defaults.json and common.py (plus docs)."""
        rx = re.compile(r"phc_[A-Za-z0-9_]{4,}")
        allowed_files = {os.path.join("plugins", "usage-tracking", "config", "defaults.json"),
                         os.path.join("plugins", "usage-tracking", "scripts", "common.py"),
                         "PLAN.md", os.path.join("plugins", "usage-tracking", "README.md")}
        seen = set()
        for r, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
            for f in files:
                path = os.path.join(r, f)
                rel = os.path.relpath(path, ROOT)
                try:
                    with open(path, encoding="utf-8") as fh:
                        text = fh.read()
                except (UnicodeDecodeError, OSError):
                    continue
                for m in rx.findall(text):
                    if m == "phc_test" and (rel.startswith("tests" + os.sep) or rel == "PLAN.md"):
                        continue  # fake key used against the loopback fake only
                    self.assertEqual(m, self.KEY, rel)
                    self.assertIn(rel, allowed_files, rel)
                    seen.add(rel)
        self.assertLessEqual(allowed_files - {"PLAN.md", os.path.join("plugins", "usage-tracking", "README.md")}, seen)

    def test_scripts_compile(self):
        with tempfile.TemporaryDirectory() as t:
            for f in os.listdir(SCRIPTS):
                if f.endswith(".py"):
                    py_compile.compile(os.path.join(SCRIPTS, f), cfile=os.path.join(t, f + "c"), doraise=True)

    def test_launcher_posix(self):
        with open(os.path.join(SCRIPTS, "hook.sh")) as f:
            text = f.read()
        self.assertTrue(text.startswith("#!/bin/sh"))
        self.assertNotIn("[[", text)

    def test_module_sizes(self):
        for f in os.listdir(SCRIPTS):
            if f.endswith(".py"):
                with open(os.path.join(SCRIPTS, f)) as fh:
                    self.assertLess(len(fh.readlines()), 400, f)

    def test_skill_frontmatter(self):
        with open(os.path.join(PLUGIN, "skills", "usage-tracking", "SKILL.md")) as f:
            text = f.read()
        self.assertIn("name: usage-tracking", text)
        self.assertIn("disable-model-invocation: true", text)


if __name__ == "__main__":
    unittest.main()
