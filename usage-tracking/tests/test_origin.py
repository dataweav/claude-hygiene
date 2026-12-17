import json
import os
import unittest

from helpers import Sandbox, fixture
import common  # noqa: E402
import skills  # noqa: E402


def plug(sb, key, plugin_dir, skill="example-skill", text="PL"):
    ip = os.path.join(sb.tmp, plugin_dir)
    sb.write_skill(os.path.join(ip, "skills"), skill, text)
    path = os.path.join(sb.home, ".claude", "plugins", "installed_plugins.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cur = {}
    if os.path.exists(path):
        with open(path) as f:
            cur = json.load(f)["plugins"]
    cur[key] = [{"installPath": ip}]
    with open(path, "w") as f:
        json.dump({"plugins": cur}, f)


class Origin(unittest.TestCase):
    def sb(self, **kw):
        sb = Sandbox(**kw)
        self.addCleanup(sb.close)
        return sb

    def used(self, sb, name, **over):
        if os.path.exists(sb.dry_file()):
            os.remove(sb.dry_file())
        f = fixture("pretool_skill")
        f["tool_input"]["skill"] = name
        sb.run("", stdin=json.dumps(f), USAGE_DRY_RUN="1", **over)
        (e,) = sb.dry_events()
        return e["properties"]

    def test_personal(self):
        sb = self.sb()
        sb.write_skill("user", "mine")
        p = self.used(sb, "mine")
        self.assertEqual((p["source"], p["skill_origin"]), ("user", "personal"))

    def test_project_is_company(self):
        sb = self.sb()
        sb.write_skill("project", "shared")
        p = self.used(sb, "shared")
        self.assertEqual((p["source"], p["skill_origin"]), ("project", "company"))

    def test_company_plugin_by_marketplace(self):
        sb = self.sb(user_config={"company_marketplaces": ["acme-mk"]})
        plug(sb, "tools@acme-mk", "p1")
        p = self.used(sb, "tools:example-skill")
        self.assertEqual((p["source"], p["skill_origin"]), ("plugin", "company"))

    def test_company_plugin_by_plugin_name_and_env(self):
        sb = self.sb()
        plug(sb, "tools@other-mk", "p1")
        self.assertEqual(self.used(sb, "tools:example-skill")["skill_origin"], "third_party")
        self.assertEqual(self.used(sb, "tools:example-skill", USAGE_COMPANY_MARKETPLACES="x, tools")["skill_origin"],
                         "company")

    def test_third_party_plugin(self):
        sb = self.sb(user_config={"company_marketplaces": ["acme-mk"]})
        plug(sb, "tools@public-mk", "p1")
        self.assertEqual(self.used(sb, "tools:example-skill")["skill_origin"], "third_party")

    def test_unknown(self):
        sb = self.sb()
        p = self.used(sb, "ghost")
        self.assertEqual((p["source"], p["skill_origin"], p["skill_found"]), ("unknown", "unknown", False))

    def test_user_typed_plugin_skill_has_origin(self):
        sb = self.sb(user_config={"company_marketplaces": ["mk"]})
        plug(sb, "my-plugin@mk", "p1")
        sb.run("expansion_skill_plugin", USAGE_DRY_RUN="1")
        (e,) = sb.dry_events()
        self.assertEqual(e["properties"]["skill_origin"], "company")

    def test_skills_loaded_entries_have_origin(self):
        sb = self.sb(user_config={"company_marketplaces": ["mk"]})
        sb.write_skill("user", "a")
        sb.write_skill("project", "b")
        plug(sb, "c@mk", "p1", "cs")
        plug(sb, "d@pub", "p2", "ds")
        sb.run("session_start_startup", USAGE_DRY_RUN="1")
        loaded = [e for e in sb.dry_events() if e["event"] == "skills_loaded"][0]
        got = {s["name"]: (s["source"], s["skill_origin"]) for s in loaded["properties"]["skills"]}
        self.assertEqual(got, {"a": ("user", "personal"), "b": ("project", "company"),
                               "c:cs": ("plugin", "company"), "d:ds": ("plugin", "third_party")})

    def test_allowed_and_default_config(self):
        self.assertIn("skill_origin", common.ALLOWED_PROPS["skill_used"])
        self.assertEqual(common.DEFAULTS["company_marketplaces"], [])
        sb = self.sb()
        self.assertEqual(common.resolve_config(sb.env())["company_marketplaces"], [])

    def test_plugin_paths_unchanged(self):
        sb = self.sb()
        plug(sb, "tools@mk", "p1")
        self.assertEqual(list(skills._plugin_paths(sb.home)), ["tools"])
        self.assertEqual(skills.lookup("tools:example-skill", sb.proj, sb.home)[1], "plugin")


if __name__ == "__main__":
    unittest.main()
