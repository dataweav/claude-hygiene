import json
import os
import subprocess
import sys
import unittest

import common
from helpers import SCRIPTS, Sandbox, fixture


class Notice(unittest.TestCase):
    def sb(self, **kw):
        sb = Sandbox(**kw)
        self.addCleanup(sb.close)
        return sb

    def notice(self, sb):
        with open(os.path.join(sb.udir, "notice.json")) as f:
            return json.load(f)

    def test_first_session_shows_notice(self):
        sb = self.sb(seed_notice=False)
        rc, out, err, _ = sb.run("session_start_startup")
        msg = json.loads(out)
        self.assertEqual(list(msg), ["systemMessage"])
        text = msg["systemMessage"]
        for s in ("team: platform", "project: billing-api", "USAGE_TRACKING=0",
                  "/usage-tracking:usage-tracking off", sb.server.url, "the email you gave at install (canary.person@example.test), unhashed", "PostHog"):
            self.assertIn(s, text)
        self.assertLess(len(text), 1400)
        for s in ("my-usage.jsonl", "USAGE_SUMMARY=0", "transcript", "Never sent or stored"):
            self.assertIn(s, text)
        self.assertNotIn("in this repo", text)
        self.assertNotIn("Claude account", text)
        n = self.notice(sb)
        self.assertEqual((n["version"], n["session_id"]), (common.NOTICE_VERSION, "sess-0001"))
        self.assertEqual(sb.requests, [])

    def test_same_session_sends_nothing(self):
        sb = self.sb(seed_notice=False)
        sb.run("session_start_startup")
        for f in ("pretool_skill", "pretool_mcp", "session_end"):
            self.assertEqual(sb.run(f)[1], "")
        self.assertEqual(sb.requests, [])

    def test_new_session_sends(self):
        sb = self.sb(seed_notice=False)
        sb.run("session_start_startup")
        f = fixture("session_start_startup")
        f["session_id"] = "sess-0002"
        rc, out, err, _ = sb.run("", stdin=json.dumps(f))
        self.assertEqual(out, "")
        self.assertEqual(len(sb.requests), 2)

    def test_no_notice_file_sends_nothing(self):
        sb = self.sb(seed_notice=False)
        sb.run("pretool_skill")
        self.assertEqual(sb.requests, [])

    def test_lower_version_shows_again(self):
        sb = self.sb(seed_notice=False)
        sb.seed_notice(version=common.NOTICE_VERSION - 1)
        sb.run("pretool_skill")
        self.assertEqual(sb.requests, [])  # old version: nothing sent
        out = sb.run("session_start_resume")[1]
        self.assertIn("systemMessage", out)
        self.assertEqual(self.notice(sb)["version"], common.NOTICE_VERSION)

    def test_shown_once(self):
        sb = self.sb()
        self.assertEqual(sb.run("session_start_startup")[1], "")

    def test_mode_off_no_notice(self):
        sb = self.sb(seed_notice=False)
        for over in ({"USAGE_TRACKING": "0"}, {"USAGE_POSTHOG_KEY": ""}, {"DO_NOT_TRACK": "1"}):
            self.assertEqual(sb.run("session_start_startup", **over)[1], "")
        self.assertFalse(os.path.exists(os.path.join(sb.udir, "notice.json")))

    def test_dry_run_notice_text(self):
        sb = self.sb(seed_notice=False)
        out = sb.run("session_start_startup", USAGE_DRY_RUN="1")[1]
        self.assertIn("local dry-run file only", json.loads(out)["systemMessage"])
        self.assertEqual(sb.dry_events(), [])

    def test_email_mode_notice(self):
        sb = self.sb(seed_notice=False)
        os.makedirs(sb.udir, exist_ok=True)
        with open(os.path.join(sb.udir, "config.json"), "w") as f:
            json.dump({"identity": "email", "email": "me@example.test"}, f)
        text = json.loads(sb.run("session_start_startup")[1])["systemMessage"]
        self.assertIn("identified by the email you gave at install (me@example.test)", text)
        sb2 = self.sb(seed_notice=False, user_config={"identity": "hashed_email", "email": "me@example.test"})
        text = json.loads(sb2.run("session_start_startup")[1])["systemMessage"]
        self.assertIn("a hash of the email you gave at install (me@example.test)", text)
        self.assertNotIn("Claude account", text)

    def ctl(self, sb, *args, **over):
        r = sb.run_py([os.path.join(SCRIPTS, "usagectl.py")] + list(args), **over)
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        return r.stdout.decode()

    def test_usagectl_off_on(self):
        sb = self.sb()
        self.ctl(sb, "off")
        self.assertTrue(os.path.exists(os.path.join(sb.udir, "off")))
        sb.run("pretool_skill")
        self.assertEqual(sb.requests, [])
        self.assertIn("opt-out file", self.ctl(sb, "status"))
        self.ctl(sb, "on")
        sb.run("pretool_skill")
        self.assertEqual(len(sb.requests), 1)

    def test_status_never_prints_key(self):
        sb = self.sb()
        sb.run("pretool_skill")
        out = self.ctl(sb, "status")
        self.assertNotIn("phc_test", out)
        for s in ("mode: send", "team: platform", "project: billing-api", "key set: yes", "last send:"):
            self.assertIn(s, out)
        self.assertIn("key set: no", self.ctl(sb, "status", USAGE_POSTHOG_KEY=""))

    def test_tail(self):
        sb = self.sb()
        for _ in range(3):
            sb.run("pretool_skill", USAGE_DRY_RUN="1")
        out = self.ctl(sb, "tail", "2", USAGE_DRY_RUN="1")
        self.assertEqual(len(out.strip().splitlines()), 2)
        self.assertIn("No dry-run file", self.ctl(sb, "tail", USAGE_DRY_RUN_FILE=os.path.join(sb.tmp, "none")))

    def test_usagectl_bad_args(self):
        sb = self.sb()
        self.assertIn("usage:", self.ctl(sb, "bogus"))


if __name__ == "__main__":
    unittest.main()
