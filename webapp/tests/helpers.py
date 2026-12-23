import datetime
import os
import re
import sys
import uuid
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hygieneweb import accounts as ac  # noqa: E402
from hygieneweb.app import App, Request  # noqa: E402
from hygieneweb.store import SqliteStore  # noqa: E402

BASE = "https://app.example.test"
PW = "correct horse battery"


def now(minutes=0):
    d = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=minutes)
    return d.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def event(name, ts=None, **props):
    p = {"session_id": "s1", "project": "shop", "event_id": str(uuid.uuid4())}
    p.update(props)
    ts = ts or now()
    return {"event": name, "timestamp": ts, "day": ts[:10], "properties": p}


def summary(**over):
    p = {"parse_version": 1, "parse_ok": True, "parse_error": "none", "span_s": 600, "prompts": 5,
         "assistant_turns": 9, "tool_calls": 7, "tools": {"Read": 4, "mcp": 3}, "subagent_calls": 1,
         "plan_mode_uses": 0, "permission_mode": "default", "lines_added": 30, "lines_removed": 10, "commits": 2,
         "prs": 1, "subagent_tokens": 50, "models": [
             {"model": "claude-opus-5-5", "input_tokens": 1000000, "output_tokens": 100000,
              "cache_read_tokens": 0, "cache_creation_tokens": 0}]}
    p.update(over)
    return event("session_summary", **p)


def report(failed=(), kind="daily", ts=None, project="shop"):
    ts = ts or now()
    return {"report_id": str(uuid.uuid4()), "timestamp": ts, "day": ts[:10], "kind": kind, "project": project,
            "level": 1, "checks": [{"n": n, "outcome": "failed" if n in failed else "passed"} for n in range(1, 14)]}


class Browser:
    def __init__(self, app):
        self.app, self.cookies, self.csrf = app, {}, ""

    def go(self, path, form=None, origin=BASE, csrf=True):
        path, _, q = path.partition("?")
        headers, body = {}, b""
        if form is not None:
            headers = {"Origin": origin} if origin else {"Sec-Fetch-Site": "cross-site"}
            body = urlencode(dict({"csrf": self.csrf} if csrf else {}, **form)).encode()
        r = self.app.handle(Request("GET" if form is None else "POST", path, q, headers, body, "192.0.2.1",
                                    self.cookies))
        for c in r.cookies:
            k, v = c.split(";")[0].split("=", 1)
            self.cookies[k] = v
        r.text = r.body.decode("utf-8", "replace")
        m = re.search(r'name="csrf" value="([^"]+)"', r.text)
        if m:
            self.csrf = m.group(1)
        return r

    def login(self, email, pw=PW):
        r = self.go("/login", {"email": email, "password": pw})
        self.go("/account")
        return r


class World:
    """Two teams. Ada is admin, Mia manages Red with Rob in it, Bea is in Blue."""
    def __init__(self):
        self.store = SqliteStore()
        self.app = App(self.store, BASE, ac.digest("s" * 32))
        self.red, self.blue = ac.add_team(self.store, "Red"), ac.add_team(self.store, "Blue")
        mk = lambda n, role, team: ac.create_user(self.store, n + "@example.test", n.title(), role, team, PW)  # noqa: E731
        self.ada, self.mia = mk("ada", "admin", ""), mk("mia", "manager", self.red)
        self.rob, self.bea = mk("rob", "member", self.red), mk("bea", "member", self.blue)

    def browser(self, name=None):
        b = Browser(self.app)
        if name:
            assert b.login(name + "@example.test").status == 303
        return b

    def token(self, u):
        code = ac.make_once(self.store, "CODES", 60, uid=u["id"])
        return ac.enroll(self.store, code, "Darwin", "192.0.2.1")["token"]

    def api(self, path, body, token=""):
        import json
        r = self.app.handle(Request("POST", path, "", {"Authorization": "Bearer " + token}, json.dumps(body).encode(),
                                    "192.0.2.1"))
        return r.status, json.loads(r.body)
