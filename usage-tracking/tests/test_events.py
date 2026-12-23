import hashlib
import json
import os
import sys
import unittest

from helpers import Sandbox, fixture

DISTINCT = hashlib.sha256(b"claude-usage-v1:canary.person@example.test").hexdigest()[:32]
OS = "darwin" if sys.platform == "darwin" else "linux" if sys.platform.startswith("linux") else "other"


def h12(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def common(**over):
    d = {"team": "platform", "project": "billing-api", "session_id": "sess-0001",
         "identity_mode": "hashed:config_email", "plugin_version": "0.4.0", "os": OS, "remote": False,
         "in_subagent": False, "$lib": "claude-usage-tracking", "$geoip_disable": True}
    d.update(over)
    return d


class Events(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(user_config={"identity": "hashed_email"})  # hashed stays an option; email is the default
        self.addCleanup(self.sb.close)

    def events(self, name, **over):
        if os.path.exists(self.sb.dry_file()):
            os.remove(self.sb.dry_file())
        self.sb.run(name, USAGE_DRY_RUN="1", **over)
        out = self.sb.dry_events()
        for e in out:
            self.assertEqual(e["distinct_id"], DISTINCT)
            self.assertRegex(e["timestamp"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
            self.assertIn("event_id", e["properties"])
            e["properties"].pop("event_id")
        return out

    def test_session_start(self):
        s1 = self.sb.write_skill("user", "alpha", "A")
        self.sb.write_skill("project", "beta", "B")
        ev = self.events("session_start_startup")
        self.assertEqual([e["event"] for e in ev], ["session_started", "skills_loaded"])
        self.assertEqual(ev[0]["properties"], common(source="startup", model="claude-sonnet-4-6"))
        skills = [{"name": "alpha", "hash": h12("A"), "source": "user", "skill_origin": "personal"},
                  {"name": "beta", "hash": h12("B"), "source": "project", "skill_origin": "company"}]
        self.assertEqual(ev[1]["properties"], common(
            skill_count=2, skills=skills, skill_names=["alpha", "beta"],
            skill_versions=["alpha@" + h12("A"), "beta@" + h12("B")]))

    def test_model_goes_through_the_model_rule(self):
        arn = "arn:aws:bedrock:us-east-1:123456789012:inference-profile/us.anthropic.claude-sonnet-4-6"
        for given, want in ((arn, "other"), ("Claude Opus", "other"), ("claude-opus-4-6", "claude-opus-4-6"),
                            ("claude-opus-5-5[1m]", "claude-opus-5-5"),
                            ("us.anthropic.claude-sonnet-5-5-v1:0", "claude-sonnet-5-5"),
                            ("claude-opus-4-6\n", "other")):
            f = fixture("session_start_startup")
            f["model"] = given
            if os.path.exists(self.sb.dry_file()):
                os.remove(self.sb.dry_file())
            self.sb.run("", stdin=json.dumps(f), USAGE_DRY_RUN="1")
            self.assertEqual(self.sb.dry_events()[0]["properties"]["model"], want)
            self.assertNotIn("123456789012", json.dumps(self.sb.dry_events()))

    def test_resume_and_compact(self):
        self.assertEqual([e["event"] for e in self.events("session_start_resume")],
                         ["session_started", "skills_loaded"])
        self.assertEqual(self.events("session_start_compact"), [])

    def test_no_event_fixtures(self):
        for f in ("expansion_mcp_prompt", "pretool_bash"):
            self.assertEqual(self.events(f), [], f)

    def test_user_skill(self):
        self.sb.write_skill("project", "my-skill", "BODY")
        (e,) = self.events("expansion_skill_user")
        self.assertEqual(e["event"], "skill_used")
        self.assertEqual(e["properties"], common(skill="my-skill", trigger="user", source="projectSettings",
                                                 skill_hash=h12("BODY"), skill_found=True,
                                                 skill_origin="company"))

    def test_unknown_skill(self):
        (e,) = self.events("expansion_skill_plugin")
        self.assertEqual(e["properties"], common(skill="my-plugin:example-skill", trigger="user",
                                                 source="plugin", skill_hash=None, skill_found=False,
                                                 skill_origin="unknown"))

    def test_plugin_skill_found(self):
        ip = os.path.join(self.sb.tmp, "plug")
        self.sb.write_skill(os.path.join(ip, "skills"), "example-skill", "PL")
        pdir = os.path.join(self.sb.home, ".claude", "plugins")
        os.makedirs(pdir)
        with open(os.path.join(pdir, "installed_plugins.json"), "w") as f:
            json.dump({"plugins": {"my-plugin@mk": [{"installPath": ip}]}}, f)
        (e,) = self.events("expansion_skill_plugin")
        self.assertEqual(e["properties"]["skill_hash"], h12("PL"))
        self.assertTrue(e["properties"]["skill_found"])

    def test_claude_skill(self):
        self.sb.write_skill("user", "my-skill", "U")
        (e,) = self.events("pretool_skill")
        self.assertEqual(e["properties"], common(skill="my-skill", trigger="claude", source="user",
                                                 skill_hash=h12("U"), skill_found=True,
                                                 skill_origin="personal"))
        self.sb.write_skill("project", "my-skill", "P")  # project wins, and edits are seen at once
        (e,) = self.events("pretool_skill")
        self.assertEqual((e["properties"]["source"], e["properties"]["skill_hash"]), ("project", h12("P")))

    def test_claude_skill_unknown(self):
        (e,) = self.events("pretool_skill")
        self.assertEqual((e["properties"]["source"], e["properties"]["skill_hash"],
                          e["properties"]["skill_found"]), ("unknown", None, False))

    def test_skill_without_name(self):
        f = fixture("pretool_skill")
        f["tool_input"] = {"args": "x"}
        self.sb.run("", stdin=json.dumps(f), USAGE_DRY_RUN="1")
        self.assertEqual(self.sb.dry_events(), [])

    def test_subagents(self):
        for name in ("pretool_agent", "pretool_task_legacy"):
            (e,) = self.events(name)
            self.assertEqual(e["event"], "subagent_used")
            self.assertEqual(e["properties"], common(subagent="code-reviewer"))
            os.remove(self.sb.dry_file())

    def test_subagent_default(self):
        f = fixture("pretool_agent")
        f["tool_input"] = {"prompt": "x"}
        self.sb.run("", stdin=json.dumps(f), USAGE_DRY_RUN="1")
        self.assertEqual(self.sb.dry_events()[0]["properties"]["subagent"], "default")

    def test_in_subagent(self):
        (e,) = self.events("pretool_agent_in_subagent")
        self.assertEqual(e["properties"], common(subagent="code-reviewer", in_subagent=True,
                                                 agent_type="general-purpose"))

    def test_mcp_names(self):
        (e,) = self.events("pretool_mcp")
        self.assertEqual(e["properties"], common(mcp_server="github", mcp_tool="create_issue",
                                                 mcp_server_source="unknown"))
        os.remove(self.sb.dry_file())
        (e,) = self.events("pretool_mcp_with_server_object")
        self.assertEqual(e["properties"], common(mcp_server="github", mcp_tool="create_issue",
                                                 mcp_server_source="user"))
        os.remove(self.sb.dry_file())
        (e,) = self.events("pretool_mcp_plugin_server")
        self.assertEqual(e["properties"], common(mcp_server="plugin_acme_tools", mcp_tool="lookup",
                                                 mcp_server_source="plugin"))

    def test_session_end(self):
        (e,) = self.events("session_end")
        self.assertEqual(e["event"], "session_ended")
        self.assertEqual(e["properties"], common(reason="other"))

    def test_remote_flag(self):
        (e,) = self.events("session_end", CLAUDE_CODE_REMOTE="true")
        self.assertTrue(e["properties"]["remote"])


if __name__ == "__main__":
    unittest.main()
