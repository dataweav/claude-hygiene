import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

from fake_posthog import closed_port
from helpers import HOOK, Sandbox
import common  # noqa: E402  (helpers puts the scripts folder on sys.path)


class Modes(unittest.TestCase):
    def sb(self, **kw):
        sb = Sandbox(**kw)
        self.addCleanup(sb.close)
        return sb

    def snapshot(self, sb):
        out = set()
        for r, _d, fs in os.walk(sb.tmp):
            out |= {os.path.join(r, f) for f in fs}
        return out

    def test_opt_outs_do_nothing(self):
        cases = [{"USAGE_TRACKING": "0"}, {"DO_NOT_TRACK": "1"}, {"CI": "true"}, "off_file"]
        for case in cases:
            for dry in (None, "1"):
                sb = self.sb()
                over = {} if case == "off_file" else case
                if case == "off_file":
                    open(os.path.join(sb.udir, "off"), "w").close()
                before = self.snapshot(sb)
                for f in ("session_start_startup", "pretool_skill"):
                    sb.run(f, USAGE_DRY_RUN=dry, **over)
                self.assertEqual(sb.requests, [], case)
                self.assertEqual(self.snapshot(sb), before, case)

    def test_ci_override(self):
        sb = self.sb()
        sb.run("pretool_skill", CI="true", USAGE_TRACKING="1")
        self.assertEqual(len(sb.requests), 1)

    def test_no_usage_json_still_sends(self):
        sb = self.sb(usage=False)
        sb.run("pretool_skill")
        self.assertEqual(len(sb.requests), 1)
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(len(sb.dry_events()), 1)

    def test_usage_json_disabled_or_invalid_stops(self):
        for kw in ({"usage": {"enabled": False, "team": "t"}}, {"usage": "{not json"}, {"usage": "[1]"}):
            sb = self.sb(**kw)
            sb.run("pretool_skill")
            sb.run("pretool_skill", USAGE_DRY_RUN="1")
            self.assertEqual(sb.requests, [], kw)
            self.assertFalse(os.path.exists(sb.dry_file()))

    def test_enabled_true_sends(self):
        sb = self.sb(usage={"enabled": True})
        sb.run("pretool_skill")
        self.assertEqual(len(sb.requests), 1)

    def test_team_precedence(self):
        sb = self.sb(usage=False)
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(sb.dry_events()[-1]["properties"]["team"], "unknown")
        os.makedirs(sb.udir, exist_ok=True)
        with open(os.path.join(sb.udir, "config.json"), "w") as f:
            json.dump({"team": "from-config"}, f)
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(sb.dry_events()[-1]["properties"]["team"], "from-config")
        sb.write_usage({"team": "from-repo"})
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(sb.dry_events()[-1]["properties"]["team"], "from-repo")
        sb.write_usage({"project": "p-only"})  # no team in the repo file: config team applies
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(sb.dry_events()[-1]["properties"]["team"], "from-config")

    def test_project_precedence(self):
        sb = self.sb(usage={"project": "from-file"})
        sb.git("remote", "add", "origin", "git@github.com:org/remote-name.git")
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(sb.dry_events()[-1]["properties"]["project"], "from-file")
        sb.write_usage({})
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(sb.dry_events()[-1]["properties"]["project"], "remote-name")

    def test_usage_json_found_in_parent(self):
        sb = self.sb()
        sub = os.path.join(sb.proj, "pkg", "x")
        os.makedirs(sub)
        sb.run("pretool_skill", CLAUDE_PROJECT_DIR=sub)
        self.assertEqual(len(sb.requests), 1)

    def test_walk_stops_at_git_root(self):
        sb = self.sb(usage=False)
        os.makedirs(os.path.join(sb.tmp, ".claude"))
        with open(os.path.join(sb.tmp, ".claude", "usage.json"), "w") as f:
            f.write('{"enabled": false, "team": "above-git-root"}')
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(len(sb.dry_events()), 1)  # file above the git root is ignored
        self.assertEqual(sb.dry_events()[0]["properties"]["team"], "unknown")

    def test_repo_cannot_set_destination(self):
        sb = self.sb(usage={"team": "t", "project": "p", "posthog_host": "http://127.0.0.1:%d" % closed_port(),
                            "posthog_key": "other_key", "dry_run": True})
        sb.run("pretool_skill")
        self.assertEqual(len(sb.requests), 1)
        self.assertEqual(sb.bodies()[0]["api_key"], "phc_test")
        self.assertFalse(os.path.exists(sb.dry_file()))

    def test_no_key(self):
        sb = self.sb()
        sb.run("pretool_skill", USAGE_POSTHOG_KEY="")  # set-but-empty means no key
        self.assertEqual(sb.requests, [])
        self.assertFalse(os.path.exists(sb.dry_file()))

    def test_defaults_only_never_reach_real_host(self):
        """Shipped defaults point at the real PostHog host. With the host env var removed, the guard must refuse
        a send run, and a dry run must only record events locally (the host shows up as config, never as traffic)."""
        sb = self.sb()
        with self.assertRaises(AssertionError):
            sb.run("pretool_skill", USAGE_POSTHOG_HOST=None)  # mode send, host = shipped default: refused by guard
        self.assertEqual(sb.requests, [])
        cfg = common.resolve_config(sb.env(USAGE_POSTHOG_HOST=None, USAGE_POSTHOG_KEY=None))
        self.assertEqual((cfg["host"], cfg["identity"], cfg["mode"]), ("https://us.i.posthog.com", "email", "send"))
        self.assertTrue(cfg["key"].startswith("phc_"))
        sb.run("pretool_skill", USAGE_POSTHOG_HOST=None, USAGE_POSTHOG_KEY=None, USAGE_DRY_RUN="1")
        self.assertEqual(sb.requests, [])
        self.assertEqual(len(sb.dry_events()), 1)
        self.assertNotIn("api_key", sb.dry_events()[0])

    def test_empty_env_key_and_host_override_defaults(self):
        cfg = common.resolve_config({"HOME": "/nonexistent", "USAGE_POSTHOG_KEY": ""})
        self.assertEqual((cfg["key"], cfg["mode"]), ("", "off"))

    def test_dry_run(self):
        for key in ("phc_test", ""):
            sb = self.sb()
            sb.run("session_start_startup", USAGE_DRY_RUN="1", USAGE_POSTHOG_KEY=key)
            self.assertEqual(sb.requests, [])
            with open(sb.dry_file()) as f:
                lines = f.read().splitlines()
            self.assertEqual([json.loads(l)["event"] for l in lines], ["session_started", "skills_loaded"])

    def test_dry_run_file_env(self):
        sb = self.sb()
        p = os.path.join(sb.tmp, "elsewhere", "out.jsonl")
        sb.run("pretool_skill", USAGE_DRY_RUN="1", USAGE_DRY_RUN_FILE=p)
        self.assertEqual(len(sb.dry_events(p)), 1)
        self.assertFalse(os.path.exists(sb.dry_file()))

    def test_rotation(self):
        sb = self.sb()
        os.makedirs(sb.data, exist_ok=True)
        with open(sb.dry_file(), "w") as f:
            f.write("x" * (5 * 1024 * 1024 + 1))
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(os.path.getsize(sb.dry_file() + ".1"), 5 * 1024 * 1024 + 1)
        self.assertEqual(len(sb.dry_events()), 1)

    def test_precedence(self):
        sb = self.sb(server=True)
        os.makedirs(sb.udir, exist_ok=True)
        dead = "http://127.0.0.1:%d" % closed_port()
        with open(os.path.join(sb.udir, "config.json"), "w") as f:
            json.dump({"posthog_key": "phc_test", "posthog_host": dead}, f)
        sb.run("pretool_skill", USAGE_POSTHOG_KEY=None, USAGE_POSTHOG_HOST=None)  # user config wins over defaults
        self.assertEqual(sb.requests, [])
        self.assertEqual(json.loads(sb.read("last_send.json"))["ok"], False)  # tried the dead host
        sb.run("pretool_skill")  # env wins over user config
        self.assertEqual(len(sb.requests), 1)
        with open(os.path.join(sb.udir, "config.json"), "w") as f:
            json.dump({"dry_run": True}, f)
        sb.run("pretool_skill", USAGE_DRY_RUN="0")  # env beats user config
        self.assertEqual(len(sb.requests), 2)
        sb.run("pretool_skill")
        self.assertEqual(len(sb.requests), 2)
        self.assertEqual(len(sb.dry_events()), 1)

    def test_tags(self):
        sb = self.sb(usage={})
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        p = sb.dry_events()[0]["properties"]
        self.assertEqual((p["team"], p["project"]), ("unknown", os.path.basename(sb.proj)))
        sb.git("remote", "add", "origin", "git@github.com:org/my-repo.git")
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(sb.dry_events()[1]["properties"]["project"], "my-repo")
        sb.git("remote", "set-url", "origin", "https://example.test/org/other.git")
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(sb.dry_events()[2]["properties"]["project"], "other")

    def test_project_folder_name_without_git(self):
        sb = self.sb(usage={"team": "t"}, git=False, account=None, email=None)
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        p = sb.dry_events()[0]["properties"]
        self.assertEqual(p["project"], "proj")
        self.assertEqual(p["identity_mode"], "anonymous")

    def test_identity_env_and_anon(self):
        sb = self.sb()
        sb.run("pretool_skill", USAGE_USER="alice-label")
        self.assertEqual((sb.bodies()[0]["distinct_id"], sb.bodies()[0]["properties"]["identity_mode"]),
                         ("alice-label", "env"))
        sb2 = self.sb(git=False, account=None, email=None)
        sb2.run("pretool_skill")
        sb2.run("pretool_skill")
        a, b = sb2.bodies()
        self.assertEqual(a["distinct_id"], b["distinct_id"])
        self.assertEqual(a["properties"]["identity_mode"], "anonymous")

    # ---- robustness: exit 0, empty stderr

    def test_robustness(self):
        sb = self.sb()
        for name in ("garbage", "empty", "truncated"):
            self.assertEqual(sb.run(name)[:3], (0, "", ""))
        blocker = os.path.join(sb.tmp, "file")
        open(blocker, "w").close()
        r = sb.run("pretool_skill", CLAUDE_PLUGIN_DATA=os.path.join(blocker, "sub"))
        self.assertEqual(r[:3], (0, "", ""))
        r = sb.run("pretool_skill", CLAUDE_PLUGIN_DATA=os.path.join(blocker, "sub"), USAGE_DRY_RUN="1")
        self.assertEqual(r[:3], (0, "", ""))
        r = sb.run("session_start_startup", HOME="/nonexistent/home")
        self.assertEqual(r[0:1] + r[2:3], (0, ""))

    def test_missing_git(self):
        sb = self.sb(account=None, email=None)
        bindir = os.path.join(sb.tmp, "bin")
        os.makedirs(bindir)
        for tool in ("python3", "dirname", "uname"):
            os.symlink(shutil.which(tool), os.path.join(bindir, tool))
        r = sb.run("pretool_skill", PATH=bindir)
        self.assertEqual(r[:3], (0, "", ""))
        self.assertEqual(len(sb.requests), 1)
        self.assertEqual(sb.bodies()[0]["properties"]["identity_mode"], "anonymous")

    # ---- launcher

    def test_no_python3(self):
        sb = self.sb()
        empty = os.path.join(sb.tmp, "empty")
        os.makedirs(empty)
        r = subprocess.run([shutil.which("sh"), HOOK], input=b"{}", env={"PATH": empty, "USAGE_POSTHOG_HOST": "http://127.0.0.1:9"},
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))

    def test_launcher_exits_before_python(self):
        sb = self.sb()
        bindir = os.path.join(sb.tmp, "fakebin")
        os.makedirs(bindir)
        marker = os.path.join(sb.tmp, "marker")
        fake = os.path.join(bindir, "python3")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\ntouch '%s'\n" % marker)
        os.chmod(fake, 0o755)
        path = bindir + os.pathsep + os.environ["PATH"]
        sb.run("pretool_skill", PATH=path, USAGE_TRACKING="0")
        self.assertFalse(os.path.exists(marker))
        sb.run("pretool_skill", PATH=path)
        self.assertTrue(os.path.exists(marker))


if __name__ == "__main__":
    unittest.main()
