import hashlib
import json
import os
import shutil
import tempfile
import unittest

import common
import skills


class SkillsIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(self.home)
        os.makedirs(os.path.join(self.root, ".git"))
        self.deep = os.path.join(self.root, "a", "b")
        os.makedirs(self.deep)

    def skill(self, base, name, text="x"):
        d = os.path.join(base, name)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "SKILL.md")
        with open(p, "w") as f:
            f.write(text)
        return p

    def idx(self):
        return skills.skills_index(self.deep, self.home)

    def plugins_file(self, content):
        d = os.path.join(self.home, ".claude", "plugins")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "installed_plugins.json"), "w") as f:
            f.write(content if isinstance(content, str) else json.dumps(content))

    def test_sources_and_names(self):
        self.skill(os.path.join(self.home, ".claude", "skills"), "u1")
        self.skill(os.path.join(self.root, ".claude", "skills"), "p-root")
        self.skill(os.path.join(self.deep, ".claude", "skills"), "p-deep")
        ip = os.path.join(self.tmp, "plug")
        self.skill(os.path.join(ip, "skills"), "ps")
        self.plugins_file({"plugins": {"myplug@mk": [{"installPath": ip}]}})
        got = {(s["name"], s["source"]) for s in self.idx()}
        self.assertEqual(got, {("u1", "user"), ("p-root", "project"), ("p-deep", "project"),
                               ("myplug:ps", "plugin")})
        self.assertEqual([s["name"] for s in self.idx()], sorted(s["name"] for s in self.idx()))

    def test_hash_changes(self):
        p = self.skill(os.path.join(self.home, ".claude", "skills"), "u1", "one")
        h1 = self.idx()[0]["hash"]
        self.assertEqual(h1, hashlib.sha256(b"one").hexdigest()[:12])
        with open(p, "w") as f:
            f.write("two")
        self.assertNotEqual(self.idx()[0]["hash"], h1)

    def test_bad_plugins_file(self):
        self.skill(os.path.join(self.home, ".claude", "skills"), "u1")
        for bad in (None, "not json{", "[]", {"plugins": []}, {"plugins": {"a@b": "x"}},
                    {"plugins": {"a@b": [1, {"installPath": 5}, {"installPath": "/nonexistent"}]}},
                    {"plugins": None}):
            if bad is not None:
                self.plugins_file(bad)
            self.assertEqual([(s["name"], s["source"]) for s in self.idx()], [("u1", "user")], bad)

    def test_caps(self):
        base = os.path.join(self.home, ".claude", "skills")
        for i in range(501):
            self.skill(base, "s%03d" % i)
        self.assertEqual(len(self.idx()), 500)
        big = self.skill(os.path.join(self.root, ".claude", "skills"), "big", "")
        with open(big, "wb") as f:
            f.write(b"a" * (1024 * 1024) + b"b" * 1000)
        shutil.rmtree(base)
        (s,) = self.idx()
        self.assertEqual(s["hash"], hashlib.sha256(b"a" * 1024 * 1024).hexdigest()[:12])

    def test_new_skill_appears(self):
        base = os.path.join(self.home, ".claude", "skills")
        self.assertEqual(self.idx(), [])
        self.skill(base, "brand-new")
        self.assertEqual([s["name"] for s in self.idx()], ["brand-new"])

    def test_resolve_skill(self):
        self.skill(os.path.join(self.home, ".claude", "skills"), "u1", "q")
        h, found = skills.resolve_skill("u1", self.deep, self.home)
        self.assertTrue(found)
        self.assertEqual(h, hashlib.sha256(b"q").hexdigest()[:12])
        for bad in ("nope", "../u1", "a b", "..", "x:../u1"):
            self.assertEqual(skills.resolve_skill(bad, self.deep, self.home), (None, False), bad)


if __name__ == "__main__":
    unittest.main()
