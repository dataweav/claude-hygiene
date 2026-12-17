"""Identity order: env > config.json email > anonymous. Claude's own account is never read or asked."""
import hashlib
import json
import os
import subprocess
import sys
import unittest

import common
import identity
from helpers import EMAIL, SCRIPTS, Sandbox

DECOY = "decoy.account@example.test"
CFG = "cfg.person@example.test"


class Identity(unittest.TestCase):
    def sb(self, **kw):
        sb = Sandbox(**kw)
        self.addCleanup(sb.close)
        return sb

    def one(self, sb, **over):
        sb.run("pretool_skill", **over)
        (b,) = sb.bodies()
        return b["distinct_id"], b["properties"]["identity_mode"], b["properties"].get("$set")

    def test_1_env_wins_over_config(self):
        sb = self.sb(user_config={"email": CFG})
        self.assertEqual(self.one(sb, USAGE_USER="label"), ("label", "env", None))

    def test_2_config_email(self):
        sb = self.sb(user_config={"email": " Cfg.Person@Example.test "})
        self.assertEqual(self.one(sb), (CFG, "config_email", {"email": CFG}))

    def test_3_anonymous_when_no_config_email(self):
        for cfg in ({"team": "t"}, {"email": ""}, {"email": "no-at-sign"}, {"email": 7}):
            sb = self.sb(user_config=cfg, email=None)
            did, mode, st = self.one(sb)
            self.assertEqual((mode, st), ("anonymous", None), cfg)
            self.assertNotIn("@", did)
        self.assertNotIn("git-only", json.dumps(sb.bodies()))

    def test_claude_json_and_claude_cli_never_used(self):
        # .claude.json holds an oauthAccount email, a fake `claude` would answer with another one.
        sb = self.sb(email=None, user_config={"team": "t"})
        sb.fake_claude(output={"email": "cli.person@example.test"})
        cdir = os.path.join(sb.tmp, "cfgdir")
        os.makedirs(cdir)
        sb.write_claude_json({"oauthAccount": {"emailAddress": "dir.person@example.test"}},
                             os.path.join(cdir, ".claude.json"))
        os.makedirs(sb.udir, exist_ok=True)
        with open(os.path.join(sb.udir, "account.json"), "w") as f:  # an old cache must be ignored too
            json.dump({"email": "cache.person@example.test", "checked_at": 4102444800}, f)
        for over in ({}, {"CLAUDE_CONFIG_DIR": cdir}, {"USAGE_DRY_RUN": "1"}):
            sb.run("pretool_skill", **over)
        sb.run("session_start_startup")
        for b in sb.bodies():
            self.assertEqual(b["properties"]["identity_mode"], "anonymous")
            self.assertNotIn("@", b["distinct_id"])
        blob = json.dumps(sb.bodies()) + json.dumps(sb.dry_events())
        for bad in (DECOY, "cli.person", "dir.person", "cache.person"):
            self.assertNotIn(bad, blob)
        self.assertEqual(sb.claude_calls(), [])
        self.assertFalse(os.path.exists(sb.claude_marker))
        self.assertFalse(os.path.exists(os.path.join(sb.udir, "account.json.new")))

    def test_claude_json_ignored_even_with_config_email(self):
        sb = self.sb(user_config={"email": CFG})
        self.assertEqual(self.one(sb)[:2], (CFG, "config_email"))
        self.assertNotIn(DECOY, json.dumps(sb.bodies()))
        self.assertEqual(sb.claude_calls(), [])

    def test_no_account_code_left(self):
        for name in ("account_email", "claude_json_path", "refresh_cache", "cached_email", "cache_stale"):
            self.assertFalse(hasattr(identity, name), name)
        with open(os.path.join(SCRIPTS, "send.py")) as f:
            self.assertNotIn("refresh", f.read())

    def test_send_ignores_refresh_flag(self):
        sb = self.sb(email=None)
        sb.fake_claude(output={"email": "cli.person@example.test"})
        ev = {"event": "x", "distinct_id": "d", "timestamp": "t", "properties": {}}
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "send.py")],
                           input=json.dumps({"mode": "dry_run", "dry_run_file": sb.dry_file(), "events": [ev],
                                             "user_dir": sb.udir, "refresh_account": True}).encode(),
                           env=sb.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        self.assertEqual(sb.dry_events(), [ev])
        self.assertEqual(sb.claude_calls(), [])

    # ---- hashed variant

    def test_hashed_config_email(self):
        want = hashlib.sha256(("claude-usage-v1:" + EMAIL.lower()).encode()).hexdigest()[:32]
        sb = self.sb(user_config={"identity": "hashed_email"})
        self.assertEqual(self.one(sb), (want, "hashed:config_email", None))
        self.assertNotIn(EMAIL.lower(), json.dumps(sb.bodies()))

    def test_hashed_env_and_anon_not_hashed(self):
        sb = self.sb(user_config={"identity": "hashed_email"}, email=None)
        self.assertEqual(self.one(sb, USAGE_USER="lbl")[:2], ("lbl", "env"))
        sb2 = self.sb(user_config={"identity": "hashed_email"}, email=None)
        self.assertEqual(self.one(sb2)[1], "anonymous")


if __name__ == "__main__":
    unittest.main()
