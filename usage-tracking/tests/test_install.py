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
TOOLS = ("python3", "dirname", "basename", "cp", "mkdir", "rm", "cat", "sh", "uname", "touch")
FOREIGN = {"type": "command", "command": "echo", "args": ["mine"]}


class Env:
    def __init__(self, claude="ok"):
        self.tmp = tempfile.mkdtemp(prefix="installtest-")
        self.home = os.path.join(self.tmp, "home")
        self.bin = os.path.join(self.tmp, "bin")
        self.calls = os.path.join(self.tmp, "claude-calls.txt")
        self.installed = os.path.join(self.tmp, "plugin-installed")  # the fake claude's "installed" state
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
                        "echo --- >> '%s'\n"
                        "case \"$1 $2\" in\n"
                        "  'plugin install') [ %d = 0 ] && touch '%s' ;;\n"
                        "  'plugin uninstall') rm -f '%s' ;;\n"
                        "esac\nexit %d\n" % (self.calls, self.calls, 0 if claude == "ok" else 1,
                                              self.installed, self.installed, 0 if claude == "ok" else 1))
            os.chmod(fake, 0o755)
        self.udir = os.path.join(self.home, ".claude", "usage-tracking")
        self.settings = os.path.join(self.home, ".claude", "settings.json")

    def run_tty(self, *args, answer=b"\n", noemail=True):
        """Run with a pseudo-terminal as stdin, answering the team prompt."""
        import pty
        m, sl = pty.openpty()
        env = {"PATH": self.bin, "HOME": self.home, "USAGE_POSTHOG_HOST": "http://127.0.0.1:%d" % closed_port()}
        assert_safe_env(env)
        if "--email" not in args and not noemail:
            args = ("--email", "test.user@example.test") + tuple(args)
        os.write(m, answer)
        try:
            r = subprocess.run([SH, INSTALL] + list(args), env=env, stdin=sl,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        finally:
            os.close(m)
            os.close(sl)
        return r.returncode, r.stdout.decode(), r.stderr.decode()

    def run(self, *args, noemail=False):
        if "--email" not in args and not noemail:
            args = ("--email", "test.user@example.test") + tuple(args)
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

    def test_company_marketplace_repeatable_and_saved(self):
        e = self.env()
        rc, _out, err = e.run("--team", "t", "--company-marketplace", "acme", "--company-marketplace", "acme-tools", "--dry-run")
        self.assertEqual(rc, 0, err)
        self.assertEqual(e.config()["company_marketplaces"], ["acme", "acme-tools"])
        rc, _out, err = e.run("--team", "t", "--dry-run")  # not given again: the saved list stays
        self.assertEqual(e.config()["company_marketplaces"], ["acme", "acme-tools"])
        rc, _out, err = e.run("--team", "t", "--company-marketplace", "bad name")
        self.assertEqual(rc, 1)
        self.assertIn("--company-marketplace", err)
        self.assertEqual(e.config()["company_marketplaces"], ["acme", "acme-tools"])

    def test_default_host_us_and_dry_run(self):
        e = self.env()
        rc, out, _err = e.run("--team", "t")  # no flags: defaults only, mode send
        self.assertEqual(rc, 0)
        self.assertEqual(e.config(), {"team": "t", "dry_run": False, "email": "test.user@example.test"})
        self.assertIn("PostHog US (https://us.i.posthog.com)", out)
        self.assertNotIn("phc_", out)
        rc, out, _err = e.run("--team", "t", "--dry-run")
        self.assertEqual(rc, 0)
        self.assertIn("local dry-run file only", out)
        cfg = e.config()
        self.assertEqual(cfg, {"team": "t", "dry_run": True, "email": "test.user@example.test"})  # overrides only; defaults are not copied
        self.assertIn("the email you gave at install (test.user@example.test), unhashed", out)

    def test_email_flag_stored_and_validated(self):
        e = self.env()
        rc, _out, _err = e.run("--team", "t", "--email", "Me@Example.test")
        self.assertEqual(rc, 0)
        self.assertEqual(e.config(), {"team": "t", "dry_run": False, "email": "me@example.test"})
        e2 = self.env()
        rc, _o, err = e2.run("--team", "t", "--email", "not-an-email")
        self.assertNotEqual(rc, 0)
        self.assertIn("--email", err)
        self.assertFalse(os.path.exists(os.path.join(e2.udir, "config.json")))

    def test_no_flags_non_tty_email_missing_fails(self):
        e = self.env()
        rc, out, err = e.run(noemail=True)
        self.assertNotEqual(rc, 0)
        self.assertIn("--email", err)
        self.assertFalse(os.path.exists(os.path.join(e.udir, "config.json")))
        self.assertEqual(e.claude_calls(), [])
        self.assertFalse(os.path.exists(e.installed))

    def test_non_tty_team_unknown_with_email(self):
        e = self.env()
        rc, out, err = e.run()
        self.assertEqual(rc, 0, err)
        self.assertEqual(e.config()["team"], "unknown")
        self.assertIn("Done.", out)
        self.assertIn("Route:      plugin", out)
        self.assertIn("Team:       unknown", out)
        self.assertIn("Email:      test.user@example.test", out)
        self.assertIn("USAGE_TRACKING=0", out)
        self.assertIn("--uninstall", out)
        self.assertTrue(os.path.exists(e.installed))

    def test_done_block_ignores_claude_json(self):
        e = self.env()
        with open(os.path.join(e.home, ".claude.json"), "w") as f:
            json.dump({"oauthAccount": {"emailAddress": "Acct@Example.test"}}, f)
        rc, out, err = e.run("--team", "qa", "--email", "Me@Example.test")
        self.assertEqual(rc, 0, err)
        self.assertIn("Email:      me@example.test", out)
        self.assertNotIn("acct@example.test", out.lower())
        self.assertIn("Team:       qa", out)
        rc, out, err = e.run("--team", "qa", noemail=True)  # saved email reused, no question
        self.assertEqual(rc, 0, err)
        self.assertEqual(e.config()["email"], "me@example.test")

    def test_tty_asks_email_once_validates_and_retries(self):
        e = self.env()
        rc, out, err = e.run_tty("--team", "qa", answer=b"nope\na@b\nMe@Example.test\n")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.count("Email to tag your usage with (your work email):"), 3)
        self.assertEqual(e.config()["email"], "me@example.test")
        e2 = self.env()
        rc, out, err = e2.run_tty("--team", "qa", answer=b"x\ny\nz\n")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.count("Email to tag your usage with"), 3)
        self.assertIn("--email", err)
        self.assertFalse(os.path.exists(os.path.join(e2.udir, "config.json")))

    def test_existing_team_kept_without_asking(self):
        e = self.env()
        self.assertEqual(e.run("--team", "scraping")[0], 0)
        rc, out, _err = e.run_tty(answer=b"other\n")
        self.assertEqual(rc, 0)
        self.assertNotIn("Team name", out)
        self.assertEqual(e.config()["team"], "scraping")
        self.assertEqual(e.run()[0], 0)
        self.assertEqual(e.config()["team"], "scraping")

    def test_tty_asks_once_and_blank_is_unknown(self):
        e = self.env()
        rc, out, err = e.run_tty(answer=b"platform\nme@example.test\n")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.count("Team name (e.g. platform, scraping, qa):"), 1)
        self.assertEqual(e.config()["team"], "platform")
        e2 = self.env()
        rc, out, _err = e2.run_tty(answer=b"\nme@example.test\n")
        self.assertEqual(rc, 0)
        self.assertEqual(e2.config()["team"], "unknown")

    def test_team_flag_skips_prompt_on_tty(self):
        e = self.env()
        rc, out, _err = e.run_tty("--team", "qa", "--email", "a@b.test")
        self.assertEqual(rc, 0)
        self.assertNotIn("Team name", out)

    def test_bad_values_refused(self):
        for args in (["--host", "http://evil.example"], ["--host", "ftp://x"], ["--key", "secret"],
                     ["--identity", "name"], ["--bogus"]):
            e = self.env()
            rc, _o, _e = e.run("--team", "t", *args)
            self.assertNotEqual(rc, 0, args)
            self.assertFalse(os.path.exists(os.path.join(e.udir, "config.json")), args)

    def test_claude_missing_or_failing_falls_back_to_hooks(self):
        for claude in (None, "fail"):
            e = self.env(claude=claude)
            rc, out, err = e.run("--team", "t", "--key", "phc_test")
            self.assertEqual(rc, 0, err)
            self.assertIn("using the hooks route instead", out)
            self.assertIn("Route:      hooks", out)
            self.assertEqual(e.config()["team"], "t")
            self.assertTrue(os.path.exists(os.path.join(e.udir, "bin", "hook.sh")))
            self.assertEqual(len(e.read_settings()["hooks"]), 4)
            self.assertFalse(os.path.exists(e.installed), "no plugin may stay installed on fallback")
            if claude:
                self.assertEqual(e.claude_calls()[-1][:2], ["plugin", "uninstall"])

    def test_fallback_with_invalid_settings_refuses(self):
        e = self.env(claude=None)
        e.write_settings("{not json")
        rc, _o, err = e.run("--team", "t")
        self.assertNotEqual(rc, 0)
        self.assertFalse(os.path.exists(os.path.join(e.udir, "bin")))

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
