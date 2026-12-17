import glob
import json
import os
import unittest

import common
from helpers import CANARIES, EMAIL, FIXTURES, Sandbox, fixture


def all_fixtures():
    return sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(FIXTURES, "*.json")))


class Privacy(unittest.TestCase):
    def blob(self, sb, out):
        parts = [out]
        parts += [r["raw"].decode() for r in sb.requests]
        for f in sb.all_files():
            if os.path.basename(f) not in ("notice.json", "config.json"):  # config.json holds the canary email by design
                with open(f, errors="replace") as fh:
                    parts.append(fh.read())
        return "\n".join(parts)

    def check(self, sb, out, allow_email=False):
        text = self.blob(sb, out).lower()
        for c in CANARIES:
            if allow_email and c.endswith("example.test"):
                continue
            self.assertNotIn(c.lower(), text, c)

    def test_all_fixtures_both_modes(self):
        for name in all_fixtures():
            for mode in ("send", "dry"):
                sb = Sandbox(user_config={"identity": "hashed_email"})
                try:
                    extra = {"USAGE_DRY_RUN": "1"} if mode == "dry" else {}
                    sb.run(name, USAGE_DEBUG="1", **extra)
                    self.check(sb, "")
                    bodies = sb.bodies() if mode == "send" else sb.dry_events()
                    for b in bodies:
                        keys = set(b["properties"])
                        self.assertLessEqual(keys, set(common.ALLOWED_PROPS[b["event"]]), (name, mode))
                        self.assertEqual(set(b) - {"api_key"}, {"event", "distinct_id", "timestamp", "properties"})
                    if mode == "send":
                        self.assertTrue(all(b["api_key"] == "phc_test" for b in bodies))
                    else:
                        self.assertTrue(all("api_key" not in b for b in bodies))
                finally:
                    sb.close()

    def test_bad_garbage_inputs(self):
        for name in ("garbage", "empty", "truncated"):
            sb = Sandbox()
            try:
                rc, out, err, _ = sb.run(name)
                self.assertEqual((rc, out, err), (0, "", ""))
                self.assertEqual(sb.requests, [])
            finally:
                sb.close()

    def test_unclean_names_become_invalid(self):
        sb = Sandbox(usage={"team": "my team", "project": "x;rm -rf"}, user_config={"identity": "hashed_email"})
        self.addCleanup(sb.close)
        f = fixture("pretool_skill")
        f["tool_input"]["skill"] = "bad name; $(CANARY_ARGS)"
        sb.run("", stdin=json.dumps(f))
        (b,) = sb.bodies()
        self.assertEqual(b["properties"]["skill"], "invalid")
        self.assertEqual((b["properties"]["team"], b["properties"]["project"]), ("invalid", "invalid"))
        self.check(sb, "")

    def test_session_id_and_agent_type_cleaned(self):
        sb = Sandbox()
        self.addCleanup(sb.close)
        f = fixture("pretool_agent_in_subagent")
        f["agent_type"] = "CANARY_ARGS with spaces"
        f["session_id"] = "sess-0002"
        sb.run("", stdin=json.dumps(f))
        self.assertEqual(sb.bodies()[0]["properties"]["agent_type"], "invalid")

    def test_email_mode(self):
        sb = Sandbox(user_config={"identity": "email"})
        self.addCleanup(sb.close)
        for name in ("pretool_skill", "pretool_mcp", "session_start_startup"):
            sb.run(name)
        self.assertTrue(sb.bodies())
        self.assertEqual(json.load(open(os.path.join(sb.udir, "config.json")))["email"].lower(), EMAIL.lower())
        for b in sb.bodies():
            self.assertEqual(b["distinct_id"], EMAIL.lower())
            self.assertEqual(b["properties"]["$set"], {"email": EMAIL.lower()})
            self.assertEqual(b["properties"]["identity_mode"], "config_email")
            rest = dict(b)
            rest.pop("distinct_id")
            rest["properties"] = {k: v for k, v in b["properties"].items() if k != "$set"}
            self.assertNotIn("example.test", json.dumps(rest).lower())
        self.check(sb, "", allow_email=True)

    def test_default_is_plain_email(self):
        sb = Sandbox()
        self.addCleanup(sb.close)
        sb.run("pretool_skill")
        (b,) = sb.bodies()
        self.assertEqual(b["distinct_id"], EMAIL.lower())
        self.assertEqual(b["properties"]["$set"], {"email": EMAIL.lower()})
        self.assertEqual(b["properties"]["identity_mode"], "config_email")

    def test_hashed_mode_has_no_set(self):
        sb = Sandbox(user_config={"identity": "hashed_email"})
        self.addCleanup(sb.close)
        sb.run("pretool_skill")
        self.assertNotIn("$set", sb.bodies()[0]["properties"])
        self.assertEqual(len(sb.bodies()[0]["distinct_id"]), 32)

    def test_usage_json_extra_keys_ignored(self):
        sb = Sandbox(usage={"team": "t", "project": "p", "identity": "hashed_email", "distinct_id": "CANARY_ARGS",
                            "properties": {"x": 1}})
        self.addCleanup(sb.close)
        sb.run("pretool_skill")
        (b,) = sb.bodies()
        self.assertEqual(b["properties"]["identity_mode"], "config_email")  # repo file cannot change identity
        self.assertNotIn("x", b["properties"])

    def test_claude_account_email_never_sent(self):
        sb = Sandbox(user_config={"identity": "hashed_email"})  # decoy .claude.json holds another address
        self.addCleanup(sb.close)
        for name in ("pretool_skill", "session_start_startup"):
            sb.run(name)
        self.assertTrue(sb.bodies())
        self.check(sb, json.dumps(sb.bodies()))
        self.assertNotIn("decoy.account", json.dumps(sb.bodies()))


if __name__ == "__main__":
    unittest.main()
