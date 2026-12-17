"""Identity order: env > config email > .claude.json > cached `claude auth status` > anon. No real claude."""
import hashlib
import json
import os
import subprocess
import sys
import time
import unittest

import common
import identity
from helpers import EMAIL, SCRIPTS, Sandbox

ACCT = "acct.person@example.test"


class Identity(unittest.TestCase):
    def sb(self, **kw):
        sb = Sandbox(**kw)
        self.addCleanup(sb.close)
        return sb

    def one(self, sb, **over):
        sb.run("pretool_skill", **over)
        (b,) = sb.bodies()
        return b["distinct_id"], b["properties"]["identity_mode"], b["properties"].get("$set")

    def write_cache(self, sb, email, age=0):
        os.makedirs(sb.udir, exist_ok=True)
        with open(os.path.join(sb.udir, "account.json"), "w") as f:
            json.dump({"email": email, "checked_at": int(time.time() - age)}, f)

    # ---- each source, in order

    def test_1_env_wins_over_everything(self):
        sb = self.sb(user_config={"email": "cfg@example.test"})
        self.write_cache(sb, ACCT)
        self.assertEqual(self.one(sb, USAGE_USER="label"), ("label", "env", None))

    def test_2_config_email_beats_claude_json(self):
        sb = self.sb(user_config={"email": " Cfg.Person@Example.test "})
        self.assertEqual(self.one(sb), ("cfg.person@example.test", "config_email",
                                         {"email": "cfg.person@example.test"}))

    def test_3_claude_json_home(self):
        sb = self.sb()
        self.assertEqual(self.one(sb), (EMAIL.lower(), "claude_account", {"email": EMAIL.lower()}))

    def test_3_claude_config_dir(self):
        sb = self.sb()
        cdir = os.path.join(sb.tmp, "cfgdir")
        os.makedirs(cdir)
        sb.write_claude_json({"oauthAccount": {"emailAddress": ACCT}}, os.path.join(cdir, ".claude.json"))
        self.assertEqual(self.one(sb, CLAUDE_CONFIG_DIR=cdir)[:2], (ACCT, "claude_account"))

    def test_3_config_dir_set_but_file_missing_does_not_fall_back_to_home(self):
        sb = self.sb()
        cdir = os.path.join(sb.tmp, "emptydir")
        os.makedirs(cdir)
        self.assertEqual(self.one(sb, CLAUDE_CONFIG_DIR=cdir)[1], "anonymous")

    def test_3_malformed_claude_json_is_silent(self):
        bad = ["{not json", "[]", "null", '{"oauthAccount": 5}', '{"oauthAccount": {}}',
               '{"oauthAccount": {"emailAddress": 7}}', '{"oauthAccount": {"emailAddress": "no-at-sign"}}',
               '{"oauthAccount": {"emailAddress": "a b@c"}}', "\xff\xfe"]
        for text in bad:
            sb = self.sb(account=None)
            sb.write_claude_json(text)
            rc, _o, err, _ = sb.run("pretool_skill")
            self.assertEqual((rc, err), (0, ""), text)
            self.assertEqual(sb.bodies()[0]["properties"]["identity_mode"], "anonymous", text)

    def test_3_oversize_claude_json_ignored(self):
        sb = self.sb(account=None)
        sb.write_claude_json('{"pad": "%s", "oauthAccount": {"emailAddress": "%s"}}'
                             % ("x" * (identity.MAX_CLAUDE_JSON + 10), ACCT))
        self.assertEqual(self.one(sb)[1], "anonymous")

    def test_3_big_claude_json_fast_path_and_32mb_limit(self):
        self.assertEqual(identity.MAX_CLAUDE_JSON, 32 * 1024 * 1024)
        sb = self.sb(account=None)
        sb.write_claude_json('{"pad": "%s", "oauthAccount": {"emailAddress": "%s"}}' % ("x" * (3 * 1024 * 1024), ACCT))
        self.assertEqual(self.one(sb)[:2], (ACCT, "claude_account"))

    def test_3_fast_regex_and_fallback(self):
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        env = {"CLAUDE_CONFIG_DIR": d}
        cases = [
            ('{"oauthAccount": {"emailAddress": "A@B.test"}}', "a@b.test"),
            ('{"oauthAccount": {"x": {"y": 1}, "emailAddress": "c@d.test"}}', "c@d.test"),  # regex misses, parse wins
            ('{"oauthAccount": {"emailAddress": "nope"}}', ""),
            ('{"other": {"emailAddress": "z@z.test"}}', ""),
        ]
        for text, want in cases:
            with open(os.path.join(d, ".claude.json"), "w") as f:
                f.write(text)
            self.assertEqual(identity.account_email(env), want, text)

    def test_4_cache_used_when_no_claude_json(self):
        sb = self.sb(account=None)
        self.write_cache(sb, ACCT, age=3 * 86400)  # stale cache is still used for the id
        self.assertEqual(self.one(sb), (ACCT, "claude_auth_cache", {"email": ACCT}))

    def test_5_anonymous_and_git_email_never_used(self):
        sb = self.sb(account=None)
        did, mode, st = self.one(sb)
        self.assertEqual((mode, st), ("anonymous", None))
        self.assertNotIn("@", did)
        self.assertNotIn("git-only", json.dumps(sb.bodies()))

    # ---- hashed variant

    def test_hashed_uses_same_email_and_names_source(self):
        want = hashlib.sha256(("claude-usage-v1:" + EMAIL.lower()).encode()).hexdigest()[:32]
        sb = self.sb(user_config={"identity": "hashed_email"})
        self.assertEqual(self.one(sb), (want, "hashed:claude_account", None))
        sb2 = self.sb(user_config={"identity": "hashed_email", "email": ACCT})
        self.assertEqual(self.one(sb2)[1], "hashed:config_email")
        sb3 = self.sb(user_config={"identity": "hashed_email"}, account=None)
        self.write_cache(sb3, ACCT)
        self.assertEqual(self.one(sb3)[1], "hashed:claude_auth_cache")

    def test_hashed_env_and_anon_not_hashed(self):
        sb = self.sb(user_config={"identity": "hashed_email"}, account=None)
        self.assertEqual(self.one(sb, USAGE_USER="lbl")[:2], ("lbl", "env"))

    # ---- hook sync path never runs claude

    def test_sync_hook_never_invokes_claude(self):
        sb = self.sb(account=None, user_config={"email": ""})
        sb.fake_claude(output={"email": ACCT})
        for mode in ({}, {"USAGE_DRY_RUN": "1"}):
            sb.run("pretool_skill", **mode)
        sb.run("session_start_startup")
        self.assertEqual(sb.claude_calls(), [])
        self.assertFalse(os.path.exists(os.path.join(sb.udir, "account.json")))
        self.assertFalse(os.path.exists(sb.claude_marker))

    def test_async_hook_child_refreshes_cache(self):
        sb = self.sb(account=None)
        sb.fake_claude(output={"email": ACCT.upper()})
        sb.run("pretool_skill", USAGE_SYNC=None)  # detached child
        self.assertTrue(sb.wait_for(lambda: os.path.exists(os.path.join(sb.udir, "account.json"))))
        self.assertEqual(identity.cached_email(sb.udir), ACCT)
        self.assertEqual(sb.claude_calls(), ["auth status --json"])
        sb.run("pretool_skill")  # next sync run now picks the cache up
        self.assertEqual(sb.bodies()[-1]["properties"]["identity_mode"], "claude_auth_cache")

    # ---- send.py child, direct

    def child(self, sb, **over):
        payload = {"mode": "dry_run", "dry_run_file": sb.dry_file(), "data_dir": sb.data, "events": [],
                   "user_dir": sb.udir, "refresh_account": True}
        payload.update(over)
        t = time.time()
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "send.py")], input=json.dumps(payload).encode(),
                           env=sb.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        return time.time() - t

    def test_child_refresh_reads_all_shapes(self):
        for out in ({"email": ACCT}, {"emailAddress": ACCT}, {"account": {"email": ACCT}}):
            sb = self.sb(account=None)
            sb.fake_claude(output=out)
            self.child(sb)
            self.assertEqual(identity.cached_email(sb.udir), ACCT, out)

    def test_child_cache_freshness(self):
        sb = self.sb(account=None)
        sb.fake_claude(output={"email": "new@example.test"})
        self.write_cache(sb, ACCT, age=3600)  # fresh: no call
        self.child(sb)
        self.assertEqual(sb.claude_calls(), [])
        self.assertEqual(identity.cached_email(sb.udir), ACCT)
        self.write_cache(sb, ACCT, age=25 * 3600)  # stale: refreshed
        self.child(sb)
        self.assertEqual(sb.claude_calls(), ["auth status --json"])
        self.assertEqual(identity.cached_email(sb.udir), "new@example.test")

    def test_child_skips_when_not_requested(self):
        sb = self.sb()
        self.child(sb, refresh_account=False)
        self.assertEqual(sb.claude_calls(), [])

    def test_child_failures_ignored_and_not_repeated(self):
        for kw in ({"rc": 1}, {"output": "not json"}, {"output": {"email": "nope"}}):
            sb = self.sb(account=None)
            sb.fake_claude(**kw)
            self.child(sb)
            self.assertEqual(identity.cached_email(sb.udir), "", kw)
            self.child(sb)  # recorded attempt is fresh: claude not run again
            self.assertEqual(len(sb.claude_calls()), 1, kw)

    def test_child_no_claude_on_path(self):
        sb = self.sb(account=None)
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "send.py")],
                           input=json.dumps({"mode": "off", "user_dir": sb.udir, "refresh_account": True}).encode(),
                           env=dict(sb.env(), PATH=os.path.dirname(sys.executable) + os.pathsep + sb.bindir + "_none"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        self.assertFalse(os.path.exists(os.path.join(sb.udir, "account.json")))
        self.assertEqual(sb.claude_calls(), [])

    def test_child_hanging_claude_respects_alarm(self):
        sb = self.sb(account=None)
        sb.fake_claude(delay=30, output={"email": ACCT})
        elapsed = self.child(sb)
        self.assertLess(elapsed, 6)
        self.assertEqual(identity.cached_email(sb.udir), "")

    def test_child_sends_events_before_refresh(self):
        sb = self.sb(account=None)
        sb.fake_claude(delay=30)
        ev = {"event": "x", "distinct_id": "d", "timestamp": "t", "properties": {}}
        self.child(sb, events=[ev])
        self.assertEqual(sb.dry_events(), [ev])


if __name__ == "__main__":
    unittest.main()
