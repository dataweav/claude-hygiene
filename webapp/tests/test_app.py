import datetime
import os
import re
import threading
import unittest
from unittest import mock

from helpers import BASE, PW, Browser, World, event, now, report, summary
from hygieneweb import accounts as ac
from hygieneweb import analytics as an
from hygieneweb import guides, vendor, views
from hygieneweb.pricing import cost, price
from hygieneweb.store import Conflict, SqliteStore, update


class Stores(unittest.TestCase):
    """The same contract for both databases. The DynamoDB run needs HYGIENE_TEST_TABLE."""
    def stores(self):
        yield SqliteStore()
        if os.environ.get("HYGIENE_TEST_TABLE"):
            from hygieneweb.store import DynamoStore
            yield DynamoStore(os.environ["HYGIENE_TEST_TABLE"])

    def test_contract(self):
        for s in self.stores():
            pk = "TEST#" + os.urandom(6).hex()
            with self.subTest(type(s).__name__):
                self.assertIsNone(s.get(pk, "a"))
                s.put(pk, "a", {"x": 1}, version=0)
                with self.assertRaises(Conflict):
                    s.put(pk, "a", {"x": 2}, version=0)
                got = s.get(pk, "a")
                self.assertEqual((dict(got), got.version, got.sk), ({"x": 1}, 1, "a"))
                s.put(pk, "a", {"x": 3}, version=1)
                with self.assertRaises(Conflict):
                    s.put(pk, "a", {"x": 4}, version=1)
                s.put(pk, "a", {"x": 5})
                self.assertEqual(s.get(pk, "a").version, 3)
                s.put(pk, "old", {"x": 1}, ttl=1)
                self.assertIsNone(s.get(pk, "old"))
                self.assertFalse(s.delete(pk, "old"))
                s.put(pk, "old", {"x": 1}, ttl=1)
                s.put(pk, "old", {"x": 2}, version=0)  # an expired item does not block a new one
                self.assertEqual(s.get(pk, "old")["x"], 2)
                s.put(pk, "b", {})
                self.assertEqual([i.sk for i in s.query(pk)], ["a", "b", "old"])
                self.assertEqual([i.sk for i in s.query(pk, "b", "c")], ["b"])
                self.assertTrue(s.delete(pk, "a"))
                self.assertFalse(s.delete(pk, "a"))
                ts = [threading.Thread(target=update, args=(s, pk, "n", lambda d: d.update(n=d.get("n", 0) + 1)))
                      for _ in range(6)]
                [t.start() for t in ts]
                [t.join() for t in ts]
                self.assertEqual(s.get(pk, "n")["n"], 6)
                for i in s.query(pk):
                    s.delete(pk, i.sk)


class Codes(unittest.TestCase):
    def test_a_code_never_looks_like_an_option(self):
        with mock.patch.object(ac.secrets, "token_urlsafe", side_effect=["-abc", "--d", "e-f"]):
            self.assertEqual(ac.make_once(SqliteStore(), "CODES", 60), "e-f")


class Access(unittest.TestCase):
    def setUp(self):
        self.w = World()

    def test_who_sees_what(self):
        w = self.w
        pages = {"/org": "ada", "/org.csv": "ada", "/team/" + w.red: "ada mia", "/team/" + w.red + ".csv": "ada mia",
                 "/team/" + w.blue: "ada", "/person/" + w.rob["id"]: "ada mia rob", "/person/" + w.bea["id"]: "ada bea",
                 "/person/" + w.bea["id"] + ".csv": "ada bea", "/person/" + w.ada["id"]: "ada", "/people": "ada mia",
                 "/me": "ada mia rob bea", "/setup": "ada mia rob bea"}
        for name in ("ada", "mia", "rob", "bea"):
            b = w.browser(name)
            for p, who in pages.items():
                for q in ("", "?view=hygiene&days=7"):
                    self.assertEqual(b.go(p + q).status, 200 if name in who.split() else 404, (name, p))
        for p in pages:
            self.assertEqual(w.browser().go(p).status, 303)

    def test_manager_list_and_invite_stay_in_the_team(self):
        b = self.w.browser("mia")
        text = b.go("/people").text
        self.assertIn("Rob", text)
        self.assertNotIn("Bea", text)
        r = b.go("/people/invite", {"name": "Eve", "email": "eve@example.test", "role": "admin", "team": self.w.blue})
        link = r.text.split(BASE)[1].split("<")[0]
        n = Browser(self.w.app)
        self.assertEqual(n.go(link).status, 200)
        self.assertEqual(n.go(link, {"password": PW}).status, 303)
        u = ac.user_by_email(self.w.store, "eve@example.test")
        self.assertEqual((u["role"], u["team"]), ("member", self.w.red))
        self.assertEqual(Browser(self.w.app).go(link, {"password": PW}).status, 410)

    def test_only_admins_change_people_and_teams(self):
        for name in ("mia", "rob"):
            b = self.w.browser(name)
            for p, f in (("/people/edit", {"id": self.w.rob["id"], "role": "admin", "active": "1"}),
                         ("/people/reset", {"id": self.w.ada["id"]}), ("/teams/add", {"name": "X"}),
                         ("/people/erase", {"id": self.w.bea["id"], "confirm": "bea@example.test"})):
                self.assertEqual(b.go(p, f).status, 404, (name, p))
        self.assertEqual(ac.user(self.w.store, self.w.rob["id"])["role"], "member")

    def test_forms_need_this_site_and_the_csrf_token(self):
        b = self.w.browser("ada")
        self.assertEqual(b.go("/teams/add", {"name": "X"}, origin="https://evil.test").status, 403)
        self.assertEqual(b.go("/teams/add", {"name": "X"}, origin=None).status, 403)
        self.assertEqual(b.go("/teams/add", {"name": "X"}, csrf=False).status, 403)
        self.assertEqual(b.go("/teams/add", {"name": "X"}).status, 303)

    def test_first_admin_link_works_only_without_an_admin(self):
        self.assertEqual(self.w.browser().go("/start/" + "s" * 32).status, 410)
        for u in ac.users(self.w.store):
            self.w.store.delete("USERS", u["id"])
        b = self.w.browser()
        self.assertEqual(b.go("/start/" + "t" * 32).status, 410)
        r = b.go("/start/" + "s" * 32, {"name": "New", "email": "new@example.test", "password": PW})
        self.assertEqual(r.status, 303)
        self.assertEqual(self.w.browser().go("/start/" + "s" * 32).status, 410)

    def test_login_limit_and_wrong_password(self):
        b = self.w.browser()
        for _ in range(8):
            self.assertIn("not right", b.go("/login", {"email": "rob@example.test", "password": "x"}).text)
        self.assertIn("Too many", b.go("/login", {"email": "rob@example.test", "password": PW}).text)

    def test_switched_off_person_loses_everything_at_once(self):
        b, tok = self.w.browser("rob"), self.w.token(self.w.rob)
        a = self.w.browser("ada")
        a.go("/people/edit", {"id": self.w.rob["id"], "role": "member", "team": self.w.red, "active": ""})
        self.assertEqual(b.go("/me").status, 303)
        self.assertEqual(self.w.api("/api/v1/ingest", {}, tok)[0], 401)
        self.assertEqual(self.w.browser().login("rob@example.test").status, 401)

    def test_last_admin_stays(self):
        b = self.w.browser("ada")
        r = b.go("/people/edit", {"id": self.w.ada["id"], "role": "member", "team": "", "active": "1"})
        self.assertEqual(r.status, 400)
        self.assertEqual(b.go("/people/erase", {"id": self.w.ada["id"], "confirm": "ada@example.test"}).status, 400)

    def test_reset_link_signs_out_and_works_once(self):
        old = self.w.browser("rob")
        text = self.w.browser("ada").go("/people/reset", {"id": self.w.rob["id"]}).text
        link = text.split(BASE)[1].split("<")[0]
        self.assertEqual(Browser(self.w.app).go(link, {"password": "short"}).status, 400)
        self.assertEqual(Browser(self.w.app).go(link, {"password": "another good one"}).status, 303)
        self.assertEqual(Browser(self.w.app).go(link).status, 410)
        self.assertEqual(old.go("/me").status, 303)

    def test_erase_removes_every_trace(self):
        tok = self.w.token(self.w.rob)
        self.w.api("/api/v1/ingest", {"events": [summary()], "hygiene": [report()]}, tok)
        self.w.browser("rob")
        self.w.browser("ada").go("/people/erase", {"id": self.w.rob["id"], "confirm": "rob@example.test"})
        left = self.w.store.db.execute("SELECT pk, data FROM items WHERE pk LIKE ? OR data LIKE ? OR data LIKE ?",
                                       ("%" + self.w.rob["id"] + "%", "%rob@%", "%" + self.w.rob["id"] + "%"))
        self.assertEqual(left.fetchall(), [])

    def test_names_are_escaped_and_headers_are_set(self):
        evil = '"><script>alert(1)</script>'
        tok = self.w.token(self.w.rob)
        self.w.api("/api/v1/ingest", {"events": [event("skill_used", skill=evil, project=evil)]}, tok)
        ac.set_user(self.w.store, self.w.rob["id"], name="<b>&\"'")
        r = self.w.browser("ada").go("/person/" + self.w.rob["id"])
        self.assertNotIn("<script>alert", r.text)
        self.assertNotIn("<b>&", r.text)
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        c = Browser(self.w.app).go("/login", {"email": "ada@example.test", "password": PW}).cookies[0]
        for part in ("__Host-sid=", "HttpOnly", "Secure", "SameSite=Lax"):
            self.assertIn(part, c)

    def test_secrets_are_stored_as_hashes(self):
        tok, b = self.w.token(self.w.rob), self.w.browser("rob")
        dump = str(self.w.store.db.execute("SELECT * FROM items").fetchall())
        for secret in (tok, b.cookies["__Host-sid"], PW):
            self.assertNotIn(secret, dump)


class Ingest(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.tok = self.w.token(self.w.rob)

    def send(self, **body):
        return self.w.api("/api/v1/ingest", body, self.tok)

    def total(self):
        return an.total(an.load_days(self.w.store, self.w.rob["id"], an.date_range(30)))

    def test_code_works_once(self):
        code = ac.make_once(self.w.store, "CODES", 60, uid=self.w.rob["id"])
        self.assertEqual(self.w.api("/api/v1/enroll", {"code": code, "os": "Linux"})[0], 200)
        self.assertEqual(self.w.api("/api/v1/enroll", {"code": code})[0], 400)
        self.assertEqual(self.w.api("/api/v1/enroll", {"code": None})[0], 400)

    def test_counts(self):
        s = summary()
        ev = [s, event("skill_used", skill="commit", skill_origin="company"), event("subagent_used", subagent="scout"),
              event("mcp_tool_used", mcp_server="clickup", mcp_tool="search"), event("session_started", source="startup")]
        self.assertEqual(self.send(events=ev), (200, {"accepted": 5, "refused": 0}))
        self.assertEqual(self.send(events=ev)[0], 200)  # the same events again change nothing
        t = self.total()
        self.assertEqual((t["prompts"], t["sessions"], t["lines"], t["commits"], t["prs"], t["tokens"]),
                         (5, 1, 40, 2, 1, 1100000))
        self.assertAlmostEqual(t["cost"], 6.0)
        self.assertEqual((t["skills"], t["mcp"], t["subagents"]), ({"commit": 1}, {"clickup": 1}, {"scout": 1}))
        self.assertEqual(t["projects"]["shop"]["prompts"], 5)

    def test_refuses_what_is_off_the_schema(self):
        bad = [summary(prompts=-1), summary(text="my prompt"), summary(prompts=True), {"event": "x"}, 7,
               event("skill_used", ts="2020-01-01T00:00:00Z"), event("skill_used", ts=now(60)),
               event("skill_used", event_id="nope"), event("bash_command", command="ls")]
        self.assertEqual(self.send(events=bad)[1], {"accepted": 0, "refused": len(bad)})
        bad = [dict(report(), kind="x"), dict(report(), checks=[]), dict(report(), checks=[{"n": 99, "outcome": "passed"}]),
               dict(report(), checks=[{"n": 1, "outcome": "great"}])]
        self.assertEqual(self.send(hygiene=bad)[1]["accepted"], 0)
        self.assertEqual(self.send(events="x")[0], 400)
        self.assertEqual(self.send(events=[{}] * 201)[0], 400)
        self.assertEqual(self.w.api("/api/v1/ingest", {}, "chu_" + "a" * 40)[0], 401)

    def test_paths_and_text_never_reach_the_store(self):
        self.send(events=[event("skill_used", skill="/Users/x/my secret file", cwd="/Users/x")])
        dump = str(self.w.store.db.execute("SELECT data FROM items").fetchall())
        self.assertNotIn("secret", dump)
        self.assertNotIn("/Users", dump)

    def test_the_sender_cannot_choose_the_person(self):
        self.send(events=[event("skill_used", skill="a", distinct_id=self.w.bea["id"], team="Blue")])
        self.assertEqual(an.load_days(self.w.store, self.w.bea["id"], an.date_range(30)), [])

    def test_hygiene_fixed_in_the_same_day(self):
        self.send(hygiene=[report((1, 5), ts=now(-9))])
        self.send(hygiene=[report((5,), "recheck", ts=now(-2))])
        h = an.person_hygiene(self.w.store.query("HYG#" + self.w.rob["id"]))
        self.assertEqual((h["open"], h["fixed"], h["passed"], h["counted"]), ([5], 1, 12, 13))
        self.send(hygiene=[report((1, 2), ts=now(-20))])  # an older report that arrives late is not the newest
        h = an.person_hygiene(self.w.store.query("HYG#" + self.w.rob["id"]))
        self.assertEqual(h["open"], [5])

    def test_each_skill_has_a_kind(self):
        self.send(events=[event("skill_used", skill="acme:deploy", skill_origin="third_party"),
                          event("skill_used", skill="mine", skill_origin="personal"),
                          event("skill_used", skill="mine", skill_origin="personal"),
                          event("skill_used", skill="odd", skill_origin="<b>")])
        t = an.merge([self.total()])
        self.assertEqual(an.skill_rows(t), [("mine", "personal", 2, 1), ("acme:deploy", "third_party", 1, 1),
                                            ("odd", "unknown", 1, 1)])
        self.assertEqual(an.kind_totals(an.skill_rows(t, ["acme"])), {"personal": 2, "company": 1, "unknown": 1})

    def test_company_list(self):
        self.send(events=[summary(), event("skill_used", skill="acme:deploy", skill_origin="third_party")])
        path = "/person/" + self.w.rob["id"]
        a = self.w.browser("ada")
        self.assertIn('bg-orange-lt">Third-party plugin</span></td><td class="text-end num" data-sort="1"', a.go(path).text)
        for name in ("mia", "rob"):
            self.assertEqual(self.w.browser(name).go("/people/company", {"names": "acme"}).status, 404)
        a.go("/people")
        self.assertEqual(a.go("/people/company", {"names": "two words"}).status, 400)
        self.assertIn("acme, other", a.go("/people/company", {"names": "other, acme,"}).text)
        self.assertIn('bg-blue-lt">Company</span></td><td class="text-end num" data-sort="1"', a.go(path).text)

    def test_newest_data_time_ignores_late_events(self):
        new, old = now(-1), now(-9)
        self.send(events=[event("skill_used", skill="a", ts=new)])
        self.send(events=[event("skill_used", skill="a", ts=old)])
        self.assertEqual(self.total()["last_at"], new)

    def test_every_view_draws_with_data(self):
        self.send(events=[summary(), event("subagent_used", subagent="scout"), event("skill_used", skill="a")],
                  hygiene=[report((1,))])
        for name in ("ada", "mia", "rob"):
            b = self.w.browser(name)
            for path in {"ada": ["/org", "/me"], "mia": ["/team/" + self.w.red, "/people"], "rob": ["/me"]}[name]:
                for q in ("", "?view=hygiene", "?metric=cost&days=90"):
                    r = b.go(path + q)
                    self.assertEqual(r.status, 200)
                    self.assertNotIn(" style=", r.text)  # the browser blocks inline styles
        team = self.w.browser("mia").go("/team/" + self.w.red).text
        for part in ("Needs attention", "Setup checks to fix.", "No usage in this range.", "Whose skills", "scout",
                     "1 of 2"):
            self.assertIn(part, team)

    def test_csv(self):
        ac.set_user(self.w.store, self.w.rob["id"], name="=HYPERLINK(1)")
        self.send(events=[summary()])
        r = self.w.browser("mia").go("/team/%s.csv" % self.w.red)
        self.assertIn("'=HYPERLINK(1),rob@example.test,Red,1,5,", r.text)


class Guides(unittest.TestCase):
    def test_every_guide_opens_without_an_account_and_shows_its_prompt(self):
        w = World()
        for who in (w.browser(), w.browser("rob")):
            index = who.go("/guides")
            self.assertEqual(index.status, 200)
            for slug, g in guides.BY_SLUG.items():
                self.assertIn('href="/guides/%s"' % slug, index.text)
                r = who.go("/guides/" + slug)
                self.assertEqual(r.status, 200)
                self.assertNotIn(" style=", r.text)
                for s in g[5]:
                    if not isinstance(s, str) and len(s) > 2:
                        first = vendor.prompt(s[2]).splitlines()[0]
                        self.assertIn(views.h(first), r.text)
                for link in re.findall(r'href="/guides/([a-z-]+)"', r.text):
                    self.assertIn(link, guides.BY_SLUG)
        self.assertEqual(w.browser().go("/guides/nope").status, 303)
        self.assertEqual(w.browser("rob").go("/guides/nope").status, 404)

    def test_the_deployed_bundle_holds_every_prompt(self):
        import io
        import zipfile
        import deploy
        with zipfile.ZipFile(io.BytesIO(deploy.bundle())) as z:
            names = z.namelist()
        for g in guides.BY_SLUG.values():
            for s in g[5]:
                if not isinstance(s, str) and len(s) > 2:
                    self.assertIn("shared/rolepack/" + s[2], names)


class Numbers(unittest.TestCase):
    def test_price_matches_exact_versions(self):
        self.assertEqual(price("claude-haiku-4-5-20251001"), (1, 5, 0.10, 1.25))
        self.assertEqual(price("claude-opus-5"), (5, 25, 0.50, 6.25))
        for m in ("claude-opus-5-9", "claude-opus-6", "other"):
            self.assertIsNone(price(m), m)
        self.assertEqual(cost({"other": [1, 2, 3, 4]}), (0.0, 10))

    def test_range_covers_people_ahead_of_utc(self):
        d = an.date_range(7)
        self.assertGreaterEqual(d[-1], datetime.datetime.now(datetime.timezone.utc).date().isoformat())
        self.assertEqual(len(d), 8)

    def test_skills_stored_before_kinds_get_a_guess(self):
        t = an.total([("2026-01-01", {"skills": {"a:b": 2, "c": 3}, "skill_kind": {"personal c": 1}})])
        self.assertEqual(t["skill_kind"], {"personal c": 1, "third_party a:b": 2, "unknown c": 2})

    def test_the_period_before_has_the_same_length_and_does_not_overlap(self):
        now_, before = an.periods(30)
        self.assertEqual((now_, len(before)), (an.date_range(30), 31))
        self.assertLess(before[-1], now_[0])

    def test_change(self):
        self.assertEqual([views.change(*x) for x in ((15, 10, True), (5, 10, True), (3, 3, True), (1, 0, True),
                                                     (1, 0, False))], ["up 50%", "down 50%", "no change", "new", ""])

    def test_session_over_midnight_counts_once(self):
        self.assertEqual(an.total([("2026-01-01", {"sessions": ["a"]}), ("2026-01-02", {"sessions": ["a", "b"]})])
                         ["sessions"], 2)


if __name__ == "__main__":
    unittest.main()
