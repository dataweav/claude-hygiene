"""install.sh against a temp HOME. A fake `claude` on PATH records its args; the real one is never run."""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

from fake_posthog import closed_port
from helpers import PLUGIN, ROOT, SH, assert_safe_env

INSTALL = os.path.join(ROOT, "install.sh")
TOOLS = ("python3", "dirname", "basename", "cp", "mkdir", "rm", "cat", "sh", "uname")
FOREIGN = {"type": "command", "command": "echo", "args": ["mine"]}


class Env:
    def __init__(self, claude="ok"):
        self.tmp = tempfile.mkdtemp(prefix="installtest-")
        self.home = os.path.join(self.tmp, "home")
        self.bin = os.path.join(self.tmp, "bin")
        self.calls = os.path.join(self.tmp, "claude-calls.txt")
        os.makedirs(self.home)
        os.makedirs(self.bin)
        for t in TOOLS:
            p = shutil.which(t, path="/usr/bin:/bin") or shutil.which(t)
            if p:
                os.symlink(p, os.path.join(self.bin, t))
        if claude:
            fake = os.path.join(self.bin, "claude")
            with open(fake, "w") as f:
                f.write("#!/bin/sh\nfor a in \"$@\"; do printf '%%s\\n' \"$a\"; done >> '%s'\n"
                        "echo --- >> '%s'\nexit %d\n" % (self.calls, self.calls, 0 if claude == "ok" else 1))
            os.chmod(fake, 0o755)
        self.udir = os.path.join(self.home, ".claude", "usage-tracking")
        self.settings = os.path.join(self.home, ".claude", "settings.json")

    def run(self, *args):
        env = {"PATH": self.bin, "HOME": self.home, "USAGE_POSTHOG_HOST": "http://127.0.0.1:%d" % closed_port()}
        assert_safe_env(env)
        r = subprocess.run([SH, INSTALL] + list(args), env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        return r.returncode, r.stdout.decode(), r.stderr.decode()

    def claude_calls(self):
        try:
            with open(self.calls) as f:
                return [c.strip().split("\n") for c in f.read().split("---\n") if c.strip()]
        except FileNotFoundError:
            return []

    def config(self):
        with open(os.path.join(self.udir, "config.json")) as f:
            return json.load(f)

    def write_settings(self, obj):
        os.makedirs(os.path.dirname(self.settings), exist_ok=True)
        with open(self.settings, "w") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj, indent=2))

    def read_settings(self):
        with open(self.settings) as f:
            return json.load(f)

    def backups(self):
        d = os.path.dirname(self.settings)
        return sorted(f for f in os.listdir(d) if f.startswith("settings.json.bak")) if os.path.isdir(d) else []

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class InstallBase(unittest.TestCase):
    def env(self, **kw):
        e = Env(**kw)
        self.addCleanup(e.close)
        return e


class PluginRoute(InstallBase):
    def test_runs_claude_install_and_writes_config(self):
        e = self.env()
        rc, out, err = e.run("--team", "platform", "--key", "phc_test", "--host", "eu", "--identity", "email")
        self.assertEqual(rc, 0, err)
        self.assertEqual(e.claude_calls(), [["plugin", "install", "usage-tracking", "--marketplace", ROOT,
                                             "--scope", "user"]])
        cfg = e.config()
        self.assertEqual((cfg["team"], cfg["posthog_key"], cfg["posthog_host"], cfg["identity"]),
                         ("platform", "phc_test", "https://eu.i.posthog.com", "email"))
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(e.udir, "config.json")).st_mode), 0o600)
        self.assertIn("team: platform", out)
        self.assertIn("USAGE_TRACKING=0", out)
        self.assertIn("https://eu.i.posthog.com", out)
        self.assertNotIn("phc_test", out)
        self.assertFalse(os.path.exists(e.settings))
        self.assertFalse(os.path.exists(os.path.join(e.udir, "bin")))
        self.assertFalse(os.path.exists(os.path.join(e.udir, "notice.json")))  # installer shows, hook records

    def test_default_host_us_and_dry_run(self):
        e = self.env()
        rc, out, _err = e.run("--team", "t")  # no flags: defaults only, mode send
        self.assertEqual(rc, 0)
        self.assertEqual(e.config(), {"team": "t", "dry_run": False})
        self.assertIn("PostHog US (https://us.i.posthog.com)", out)
        self.assertNotIn("phc_", out)
        rc, out, _err = e.run("--team", "t", "--dry-run")
        self.assertEqual(rc, 0)
        self.assertIn("local dry-run file only", out)
        cfg = e.config()
        self.assertEqual(cfg, {"team": "t", "dry_run": True})  # overrides only; defaults are not copied
        self.assertIn("PostHog US", out)
        self.assertIn("your git email, unhashed", out)

    def test_team_required(self):
        e = self.env()
        rc, _o, err = e.run("--key", "phc_test")
        self.assertNotEqual(rc, 0)
        self.assertIn("--team", err)
        self.assertEqual(e.claude_calls(), [])

    def test_bad_values_refused(self):
        for args in (["--host", "http://evil.example"], ["--host", "ftp://x"], ["--key", "secret"],
                     ["--identity", "name"], ["--bogus"]):
            e = self.env()
            rc, _o, _e = e.run("--team", "t", *args)
            self.assertNotEqual(rc, 0, args)
            self.assertFalse(os.path.exists(os.path.join(e.udir, "config.json")), args)

    def test_claude_missing_or_failing_writes_nothing(self):
        for claude in (None, "fail"):
            e = self.env(claude=claude)
            rc, _o, err = e.run("--team", "t", "--key", "phc_test")
            self.assertNotEqual(rc, 0)
            self.assertIn("--hooks-only", err)
            self.assertFalse(os.path.exists(os.path.join(e.udir, "config.json")))

    def test_switch_key_rewrites_only_config(self):
        e = self.env()
        e.run("--team", "t", "--key", "phc_test", "--identity", "email", "--dry-run")
        e.write_settings({"theme": "dark"})
        before = open(e.settings).read()
        self.assertEqual(e.run("--team", "t2", "--key", "phc_test", "--host", "eu")[0], 0)
        cfg = e.config()
        self.assertEqual((cfg["team"], cfg["posthog_key"], cfg["posthog_host"], cfg["identity"]),
                         ("t2", "phc_test", "https://eu.i.posthog.com", "email"))
        self.assertEqual(open(e.settings).read(), before)


class HooksOnly(InstallBase):
    def hook_path(self, e):
        return os.path.join(e.udir, "bin", "hook.sh")

    def ours(self, settings, hook):
        n = 0
        for groups in settings.get("hooks", {}).values():
            for g in groups:
                n += sum(1 for h in g["hooks"] if h.get("args") == [hook])
        return n

    def test_merge_keeps_existing_and_backs_up(self):
        e = self.env()
        original = {"theme": "dark", "permissions": {"allow": ["Bash(ls)"]},
                    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [FOREIGN]}],
                              "Stop": [{"hooks": [FOREIGN]}]}}
        e.write_settings(original)
        raw = open(e.settings).read()
        rc, out, err = e.run("--hooks-only", "--team", "t", "--key", "phc_test")
        self.assertEqual(rc, 0, err)
        self.assertEqual(e.claude_calls(), [])
        s, hook = e.read_settings(), self.hook_path(e)
        self.assertEqual((s["theme"], s["permissions"]), ("dark", {"allow": ["Bash(ls)"]}))
        self.assertEqual(s["hooks"]["Stop"], original["hooks"]["Stop"])
        self.assertEqual(s["hooks"]["PreToolUse"][0], original["hooks"]["PreToolUse"][0])
        self.assertEqual(set(s["hooks"]), {"SessionStart", "UserPromptExpansion", "PreToolUse", "SessionEnd", "Stop"})
        self.assertEqual(self.ours(s, hook), 4)
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", json.dumps(s))
        self.assertEqual(len(e.backups()), 1)
        with open(os.path.join(os.path.dirname(e.settings), e.backups()[0])) as f:
            self.assertEqual(f.read(), raw)
        self.assertEqual(e.config()["team"], "t")
        self.assertIn("team: t", out)

    def test_copies_scripts(self):
        e = self.env()
        self.assertEqual(e.run("--hooks-only", "--team", "t")[0], 0)
        got = set(os.listdir(os.path.join(e.udir, "bin")))
        self.assertLessEqual({"hook.sh", "track.py", "send.py", "common.py", "skills.py", "usagectl.py"}, got)
        self.assertNotIn("installer.py", got)
        self.assertFalse(any(g.startswith("__") for g in got))

    def test_creates_settings_and_is_idempotent(self):
        e = self.env()
        e.run("--hooks-only", "--team", "t")
        first = open(e.settings).read()
        self.assertEqual(e.backups(), [])  # nothing to back up the first time
        rc, out, _e = e.run("--hooks-only", "--team", "t")
        self.assertEqual(rc, 0)
        self.assertEqual(open(e.settings).read(), first)
        self.assertEqual(self.ours(e.read_settings(), self.hook_path(e)), 4)
        self.assertEqual(e.backups(), [])

    def test_idempotent_with_existing_file(self):
        e = self.env()
        e.write_settings({"hooks": {"SessionEnd": [{"hooks": [FOREIGN]}]}})
        e.run("--hooks-only", "--team", "t")
        after_first = open(e.settings).read()
        nb = len(e.backups())
        e.run("--hooks-only", "--team", "t")
        self.assertEqual(open(e.settings).read(), after_first)
        self.assertEqual(len(e.backups()), nb)
        self.assertEqual(len(e.read_settings()["hooks"]["SessionEnd"]), 2)

    def test_invalid_json_refused(self):
        for bad in ("{not json", "[1, 2]", '{"hooks": []}', '{"hooks": {"Stop": {}}}'):
            e = self.env()
            e.write_settings(bad)
            rc, _o, err = e.run("--hooks-only", "--team", "t", "--key", "phc_test")
            self.assertNotEqual(rc, 0, bad)
            self.assertEqual(open(e.settings).read(), bad)
            self.assertEqual(e.backups(), [])
            self.assertFalse(os.path.exists(os.path.join(e.udir, "bin")), bad)
            self.assertFalse(os.path.exists(os.path.join(e.udir, "config.json")), bad)


class Uninstall(InstallBase):
    def test_removes_only_ours(self):
        e = self.env()
        original = {"theme": "dark", "hooks": {"SessionEnd": [{"hooks": [FOREIGN]}],
                                                "Stop": [{"hooks": [FOREIGN]}]}}
        e.write_settings(original)
        e.run("--hooks-only", "--team", "t", "--key", "phc_test")
        os.makedirs(e.udir, exist_ok=True)
        open(os.path.join(e.udir, "off"), "w").close()
        rc, out, err = e.run("--uninstall")
        self.assertEqual(rc, 0, err)
        self.assertEqual(e.read_settings(), original)
        self.assertEqual(e.claude_calls(), [["plugin", "uninstall", "usage-tracking@usage-tracking"]])
        self.assertTrue(os.path.exists(os.path.join(e.udir, "config.json")))
        self.assertTrue(os.path.exists(os.path.join(e.udir, "off")))
        self.assertFalse(os.path.exists(os.path.join(e.udir, "bin")))
        self.assertGreaterEqual(len(e.backups()), 2)

    def test_uninstall_with_nothing_installed(self):
        e = self.env(claude=None)
        self.assertEqual(e.run("--uninstall")[0], 0)
        self.assertFalse(os.path.exists(e.settings))

    def test_uninstall_drops_hooks_section_when_only_ours(self):
        e = self.env()
        e.write_settings({"theme": "dark"})
        e.run("--hooks-only", "--team", "t")
        e.run("--uninstall")
        self.assertEqual(e.read_settings(), {"theme": "dark"})

    def test_uninstall_leaves_invalid_settings_alone(self):
        e = self.env()
        e.write_settings("{broken")
        rc, _o, _e = e.run("--uninstall")
        self.assertNotEqual(rc, 0)
        self.assertEqual(open(e.settings).read(), "{broken")


if __name__ == "__main__":
    unittest.main()
