"""Routes. handle(request) -> Response has no web framework and no AWS in it; lambda_handler and local.py wrap it."""
import base64
import csv
import datetime
import gzip
import hmac
import io
import json
import mimetypes
import os
import re
import time
import traceback
import zipfile
from urllib.parse import parse_qs, urlparse

from . import accounts as ac
from . import analytics as an
from . import guides
from . import ingest, vendor, views
from .store import Conflict

MAX_BODY = 2 * 1024 * 1024
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
CSP = ("default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self' data:; form-action 'self'; "
       "base-uri 'none'; frame-ancestors 'none'")
CLIENT_SCRIPTS = ("common", "identity", "send", "skills", "summary", "summary_schema", "track", "transcript",
                  "usagectl", "webapp", "installer")


_zipped = {}  # static files, compressed once per process


class Request:
    def __init__(self, method, path, query="", headers=None, body=b"", ip="", cookies=None):
        self.method, self.path, self.body, self.ip = method, path, body, ip
        self.query = {k: v[0] for k, v in parse_qs(query).items()}
        self.headers = {k.lower(): v for k, v in (headers or {}).items()}
        self.cookies = cookies or {}

    def form(self):
        try:
            return {k: v[0] for k, v in parse_qs(self.body.decode("utf-8"), max_num_fields=30).items()}
        except ValueError:
            raise ac.Problem("The form could not be read.")


class Response:
    def __init__(self, body="", status=200, kind="text/html; charset=utf-8", headers=None, cookies=()):
        self.body = body.encode("utf-8") if isinstance(body, str) else body
        self.status, self.cookies = status, list(cookies)
        self.headers = {"Content-Type": kind, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                        "Referrer-Policy": "same-origin", "Content-Security-Policy": CSP,
                        "Strict-Transport-Security": "max-age=31536000"}
        self.headers.update(headers or {})


def go(where, cookies=()):
    return Response("", 303, headers={"Location": where}, cookies=cookies)


def as_json(data, status=200):
    return Response(json.dumps(data), status, "application/json")


def client_zip():
    """The files that setup.py installs, always from the same version as this server."""
    def find(name):
        for d in (vendor.SHARED, vendor.CLIENT, vendor.SCRIPTS, vendor.REPO):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    return f.read()
        raise FileNotFoundError(name)
    hooks_file = os.path.join(vendor.SHARED, "hooks.json")
    with open(hooks_file if os.path.isfile(hooks_file) else vendor.HOOKS) as f:
        hooks = json.load(f)
    entry = json.loads(json.dumps(hooks["hooks"]["SessionStart"][0]["hooks"][0]))
    entry.update({"args": entry["args"] + ["daily"], "timeout": 10})
    hooks["hooks"]["SessionStart"][0]["hooks"].append(entry)
    # Stop runs after each answer, so that a session that stays open for days still reports its counts.
    hooks["hooks"]["Stop"] = json.loads(json.dumps(hooks["hooks"]["UserPromptExpansion"]))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in [m + ".py" for m in CLIENT_SCRIPTS] + ["hook.sh", "hygiene_check.py", "daily.py"]:
            z.writestr(name, find(name))
        z.writestr("hooks.json", json.dumps(hooks, indent=2))
    return out.getvalue()


class App:
    def __init__(self, store, base_url, bootstrap_hash=""):
        self.store, self.base, self.bootstrap_hash = store, base_url.rstrip("/"), bootstrap_hash
        self.secure = self.base.startswith("https://")
        self.cookie = "__Host-sid" if self.secure else "sid"
        self._zip = None

    # ------------------------------------------------------------ plumbing

    def _set_cookie(self, tok, age):
        return "%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d%s" % (
            self.cookie, tok, age, "; Secure" if self.secure else "")

    def _same_origin(self, r):
        o = r.headers.get("origin")
        if o is None:
            return r.headers.get("sec-fetch-site", "same-origin") == "same-origin"
        return o == self.base

    def handle(self, r):
        try:
            if len(r.body) > MAX_BODY:
                return as_json({"error": "too big"}, 413)
            if r.path.startswith("/api/"):
                return self.api(r)
            return self.web(r)
        except ac.Problem as e:
            if r.path.startswith("/api/"):
                return as_json({"error": str(e)}, 400)
            return Response(views.simple("That did not work", str(e), "/", "Back to the start"), 400)
        except Conflict:
            return as_json({"error": "busy, try again"}, 503)
        except Exception:
            traceback.print_exc()  # code lines only; the request is never logged
            if r.path.startswith("/api/"):
                return as_json({"error": "server error"}, 500)
            return Response(views.simple("Something broke", "The error is in the server log. Try again.", "/",
                                         "Back to the start"), 500)

    # ------------------------------------------------------------ machines

    def api(self, r):
        if r.path == "/api/v1/health" and r.method == "GET":
            self.store.get("TEAMS", "health")
            return as_json({"ok": True})
        if r.method != "POST":
            return as_json({"error": "not found"}, 404)
        try:
            body = json.loads(r.body.decode("utf-8"))
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return as_json({"error": "send a JSON object"}, 400)
        if r.path == "/api/v1/enroll":
            return as_json(ac.enroll(self.store, body.get("code"), body.get("os"), r.ip))
        if r.path == "/api/v1/ingest":
            auth = r.headers.get("authorization", "")
            u = ac.token_user(self.store, auth[7:]) if auth.startswith("Bearer ") else None
            if not u:
                return as_json({"error": "this machine is not connected; run the setup again"}, 401)
            try:
                return as_json(ingest.ingest(self.store, u["id"], body))
            except ValueError as e:
                return as_json({"error": str(e)}, 400)
        return as_json({"error": "not found"}, 404)

    # ------------------------------------------------------------ pages

    def web(self, r):
        p, get = r.path, r.method in ("GET", "HEAD")
        if get and p.startswith("/static/"):
            return self.static(r, p[8:])
        if get and p == "/setup.py":
            with open(os.path.join(vendor.CLIENT, "setup.py"), encoding="utf-8") as f:
                return Response(f.read(), kind="text/x-python; charset=utf-8")
        if get and p == "/client.zip":
            self._zip = self._zip or client_zip()
            return Response(self._zip, kind="application/zip")
        if get and p == "/robots.txt":
            return Response("User-agent: *\nDisallow: /\n", kind="text/plain")
        if not get and (r.method != "POST" or not self._same_origin(r)):
            return Response(views.simple("Not allowed", "This request did not come from this site."), 403)

        if p == "/login" and not get:
            f = r.form()
            try:
                tok = ac.login(self.store, f.get("email"), f.get("password"), r.ip)
            except ac.Problem as e:
                return Response(views.login(str(e), f.get("email", "")), 401)
            return go("/", [self._set_cookie(tok, ac.SESSION_S)])
        m = re.fullmatch(r"/(invite|reset|start)/([A-Za-z0-9_-]{20,90})", p)
        if m:
            return self.one_time(r, get, *m.groups())

        me, csrf = ac.session(self.store, r.cookies.get(self.cookie, ""))
        if get and (p == "/guides" or p.startswith("/guides/")):  # open to all: they hold no data
            body = guides.page(p[8:], me, csrf or "")
            if body:
                return Response(body)
        if not me:
            return Response(views.login()) if get and p in ("/", "/login") else go("/login")
        if get:
            return self.pages(r, me, csrf)
        f = r.form()
        if not hmac.compare_digest(f.get("csrf", "").encode("utf-8"), csrf.encode("utf-8")):
            return Response(views.simple("Not allowed", "This form is out of date. Load the page again."), 403)
        return self.actions(r, me, csrf, f)

    def static(self, r, name):
        path = os.path.join(STATIC, name)
        if not re.fullmatch(r"[a-z]+\.(css|js)|LICENSES\.txt", name) or not os.path.isfile(path):
            return Response("not found", 404, "text/plain")
        with open(path, "rb") as f:
            data = f.read()
        heads = {"Cache-Control": "public, max-age=3600", "Vary": "Accept-Encoding"}
        if "gzip" in r.headers.get("accept-encoding", ""):
            if name not in _zipped:
                _zipped[name] = gzip.compress(data)
            data = _zipped[name]
            heads["Content-Encoding"] = "gzip"
        return Response(data, kind=mimetypes.guess_type(name)[0] + "; charset=utf-8", headers=heads)

    def one_time(self, r, get, kind, tok):
        """First admin, invite and new-password links. Opening a link does not use it up; the form does."""
        gone = Response(views.simple("This link does not work any more",
                                     "It was used, or it is too old. Ask your admin for a new one."), 410)
        f = {} if get else r.form()
        if kind == "start":
            if not self.bootstrap_hash or not hmac.compare_digest(ac.digest(tok), self.bootstrap_hash) or \
                    any(u["role"] == "admin" for u in ac.users(self.store)):
                return gone
            text = ("Make the admin account", "This is the first account. It can add teams and people, and it sees "
                    "all teams.", r.path, "Create the admin account", True)
        else:
            d = ac.peek_once(self.store, {"invite": "INVITES", "reset": "RESETS"}[kind], tok)
            if d is None:
                return gone
            if kind == "invite":
                text = ("Welcome, %s" % d["name"], "Choose a password for %s. The managers of your team and the admins "
                        "can see your Claude Code usage and setup checks, by name. Nothing is collected until you run "
                        "the setup prompt." % d["email"], r.path, "Create my account")
            else:
                text = ("Choose a new password", "You are signed out everywhere.", r.path, "Save")
        if get:
            return Response(views.choose_password(*text))
        try:
            pw = ac.clean_password(f.get("password"))
            if kind == "start":
                u = ac.create_user(self.store, f.get("email"), f.get("name"), "admin", "", pw)
            else:
                if not ac.use_once(self.store, {"invite": "INVITES", "reset": "RESETS"}[kind], tok):
                    return gone
                if kind == "invite":
                    team = d["team"] if d["team"] and self.store.get("TEAMS", d["team"]) else ""
                    role = d["role"] if team or d["role"] != "manager" else "member"
                    u = ac.create_user(self.store, d["email"], d["name"], role, team, pw)
                else:
                    u = ac.user(self.store, d["uid"])
                    if not u or not u["active"]:
                        return gone
                    ac.set_password(self.store, u["id"], pw)
        except ac.Problem as e:
            return Response(views.choose_password(*text, error=str(e), email=f.get("email", ""),
                                                  name=f.get("name", "")), 400)
        tok = ac.start_session(self.store, u["id"])
        return go("/setup" if kind == "invite" else "/", [self._set_cookie(tok, ac.SESSION_S)])

    def _view_args(self, r):
        view = "hygiene" if r.query.get("view") == "hygiene" else "usage"
        days = int(r.query["days"]) if r.query.get("days") in ("7", "30", "90") else 30
        metric = r.query.get("metric")
        return view, days, metric if metric in dict(an.METRICS) else "sessions"

    def pages(self, r, me, csrf):
        p = r.path
        if p in ("/", "/login"):
            return go("/org" if me["role"] == "admin" else "/team/" + me["team"]
                      if me["role"] == "manager" and me["team"] else "/me")
        if p == "/setup":
            return Response(views.setup(me, csrf, self.base, machines=ac.tokens(self.store, me["id"])))
        if p == "/account":
            return Response(views.account(me, csrf, ac.tokens(self.store, me["id"])))
        if p == "/people" and me["role"] in ("admin", "manager"):
            return self.people(me, csrf)
        if p in ("/org", "/org.csv") and me["role"] == "admin":
            return self.group(r, me, csrf, "/org", "All teams", ac.users(self.store), org=True)
        m = re.fullmatch(r"/team/([0-9a-f]{12})(\.csv)?", p)
        if m and ac.can_see_team(me, m.group(1)):
            team = self.store.get("TEAMS", m.group(1))
            if team is not None:
                return self.group(r, me, csrf, "/team/" + m.group(1), team["name"],
                                  [u for u in ac.users(self.store) if u["team"] == m.group(1)])
        m = re.fullmatch(r"/person/([0-9a-f]{12})(\.csv)?", p)
        who = me if p in ("/me", "/me.csv") else ac.user(self.store, m.group(1)) if m else None
        if who and ac.can_see_user(me, who):
            return self.person(r, me, csrf, who, "/me" if p.startswith("/me") else "/person/" + who["id"])
        # The same answer for "does not exist" and "not yours to see".
        return Response(views.page("Not found", views.t('<section class="narrow"><h1>Not found</h1><p>This page does '
                                                        'not exist, or you do not have access to it.</p></section>'),
                                   me, csrf), 404)

    def _load(self, people, n):
        """(days, {uid: usage docs}, {uid: usage docs of the period before}, {uid: hygiene docs})"""
        days, before = an.periods(n)
        data = an.load_many(self.store, [u["id"] for u in people], before + days)
        now, was = {}, {}
        for uid, (docs, _) in data.items():
            now[uid] = [d for d in docs if d[0] >= days[0]]
            was[uid] = [d for d in docs if d[0] < days[0]]
        return days, now, was, {uid: d[1] for uid, d in data.items()}

    def company(self):
        return (self.store.get("SETTINGS", "company") or {}).get("names", [])

    def person(self, r, me, csrf, who, path):
        view, n, metric = self._view_args(r)
        days, now, was, hyg = self._load([who], n)
        docs, own = now[who["id"]], me["id"] == who["id"]
        if r.path.endswith(".csv"):
            return self.csv([who], now, days)
        s, hyg = an.total(docs), hyg[who["id"]]
        team = self.store.get("TEAMS", who["team"]) if who["team"] else None
        sub = views.j(team["name"] if team else "No team", "" if own else " · " + who["email"], " · ", views.fresh(s["last_at"]))
        head = views.report_head(who["name"], sub, path, view, n, metric)
        x = an.person_hygiene([d for d in hyg if d["day"] >= days[0]])
        if view == "hygiene":
            body = views.hygiene_person(x, an.hygiene_trend([hyg], days), own)
        elif not docs:
            body = views.row(views.card("", views.t('<p class="mb-0">No usage in this range. {}</p>', views.t(
                '<a href="/setup">Set up your machine</a> to start.') if own else
                "This person has not set up a machine, or did not use it.")))
        else:
            todo = views.t('<div class="alert alert-warning">{} setup check{} to fix. <a href="{}?view=hygiene">See the '
                           'fixes</a></div>', len(x["open"]), "" if len(x["open"]) == 1 else "s", path) \
                if x["open"] else ""
            body = views.j(todo, views.usage_tiles(s, an.total(was[who["id"]])),
                           self._chart([docs], days, metric, path, n), views.usage_details(s, self.company()),
                           views.row(views.days_card(docs)))
        return Response(views.page(who["name"], views.j(head, body), me, csrf, active=path))

    def _chart(self, docs, days, metric, path, n):
        return views.row(views.chart(dict(an.METRICS)[metric] + " per day", "bar", an.series(docs, days, metric),
                                     "money" if metric == "cost" else "number",
                                     tools=views.metric_picker(path, n, metric)))

    def group(self, r, me, csrf, path, title, people, org=False):
        view, n, metric = self._view_args(r)
        days, now, was, hygs = self._load(people, n)
        if r.path.endswith(".csv"):
            return self.csv(people, now, days)
        totals = {uid: an.total(d) for uid, d in now.items()}
        hyg = {uid: an.person_hygiene([x for x in d if x["day"] >= days[0]]) for uid, d in hygs.items()}
        s = an.merge(totals.values())
        sub = views.j("%d %s" % (len(people), "person" if len(people) == 1 else "people"), " · ", views.fresh(s["last_at"]))
        head = views.report_head(title, sub, path, view, n, metric)
        teams = ""
        if org:
            rows = []
            for x in ac.teams(self.store):
                ids = [u["id"] for u in people if u["team"] == x["id"]]
                rows.append((x, len(ids), sum(1 for i in ids if totals[i]["active_days"]),
                             an.merge([totals[i] for i in ids]), sum(hyg[i]["passed"] for i in ids),
                             sum(hyg[i]["counted"] for i in ids)))
            teams = views.teams_card(rows) if rows else ""
        if view == "hygiene":
            body = views.hygiene_team([(u, hyg[u["id"]]) for u in people], an.hygiene_trend(hygs.values(), days))
        else:
            old = {uid: an.total(d) for uid, d in was.items()}
            count = lambda ts: sum(1 for x in ts.values() if x["active_days"])  # noqa: E731
            rows = [(u, totals[u["id"]]) for u in people]
            today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
            body = views.j(views.usage_tiles(s, an.merge(old.values()), (count(totals), count(old), len(people))),
                           views.row(views.attention_card(rows, hyg, today)),
                           self._chart(now.values(), days, metric, path, n),
                           views.row(views.members_card(rows, hyg, metric), teams),
                           views.usage_details(s, self.company(), True))
        return Response(views.page(title, views.j(head, body), me, csrf, active=path))

    def csv(self, people, docs, days):
        teams = {x["id"]: x["name"] for x in ac.teams(self.store)}
        cols = ("sessions", "prompts", "assistant_turns", "tool_calls", "subagent_calls", "plan_mode_uses",
                "lines_added", "lines_removed", "commits", "prs", "span_s", "tokens", "subagent_tokens")
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(("day", "name", "email", "team") + cols + ("estimated_cost_usd",))

        def safe(v):  # a spreadsheet must never run a name as a formula
            return "'" + v if v[:1] in "=+-@\t\r" else v
        for u in people:
            for day, d in docs[u["id"]]:
                s = an.total([(day, d)])
                w.writerow([day, safe(u["name"]), safe(u["email"]), safe(teams.get(u["team"], ""))] +
                           [s[c] for c in cols] + ["%.4f" % s["cost"]])
        return Response(out.getvalue(), kind="text/csv; charset=utf-8", headers={
            "Content-Disposition": 'attachment; filename="claude-usage-%s-to-%s.csv"' % (days[0], days[-1])})

    def people(self, me, csrf, flash="", link=None):
        everyone = [u for u in ac.users(self.store) if me["role"] == "admin" or ac.can_see_user(me, u)]
        return Response(views.people(me, csrf, everyone, ac.teams(self.store), self.company(), flash, link))

    # ------------------------------------------------------------ forms

    def actions(self, r, me, csrf, f):
        p, s = r.path, self.store
        if p == "/logout":
            ac.end_session(s, r.cookies.get(self.cookie, ""))
            return go("/login", [self._set_cookie("", 0)])
        if p == "/setup":
            code = ac.make_once(s, "CODES", ac.CODE_S, uid=me["id"])
            return Response(views.setup(me, csrf, self.base, code, ac.tokens(s, me["id"])))
        if p == "/account/revoke":
            ac.revoke_token(s, me["id"], f.get("id"))
            return Response(views.account(me, csrf, ac.tokens(s, me["id"]), "The machine is disconnected."))
        if p == "/account/password":
            if not ac.check_password(f.get("current", "")[:200], me["pw"]):
                raise ac.Problem("The current password is not right.")
            ac.set_password(s, me["id"], f.get("password"))
            return go("/login", [self._set_cookie("", 0)])
        if p == "/people/invite" and me["role"] in ("admin", "manager"):
            tok = ac.make_invite(s, me, f.get("email"), f.get("name"), f.get("role", "member"), f.get("team", ""))
            return self.people(me, csrf, link=("Send this link to %s. It works once, for 7 days." % f["name"],
                                               "%s/invite/%s" % (self.base, tok)))
        if me["role"] == "admin":
            if p == "/people/company":
                names = sorted({x.strip() for x in f.get("names", "").split(",") if x.strip()})
                if len(names) > 200 or any(vendor.common.clean_name(x) != x for x in names):
                    raise ac.Problem("Use plugin or skill names without spaces, with a comma between them.")
                s.put("SETTINGS", "company", {"names": names})
                return self.people(me, csrf, "Saved.")
            other = ac.user(s, f.get("id", "")) if p.startswith("/people/") else None
            if p == "/teams/add":
                ac.add_team(s, f.get("name"))
                return go("/people")
            if p == "/teams/edit":
                if f.get("do") == "delete":
                    ac.delete_team(s, ac.check_team(s, f.get("id")))
                else:
                    ac.rename_team(s, ac.check_team(s, f.get("id")), f.get("name"))
                return go("/people")
            if p == "/people/edit" and other:
                ac.change_access(s, other["id"], f.get("role"), f.get("team", ""), f.get("active") == "1")
                return go("/people")
            if p == "/people/reset" and other:
                tok = ac.make_once(s, "RESETS", 86400, uid=other["id"])
                return self.people(me, csrf, link=("Send this link to %s. It works once, for 1 day." % other["name"],
                                                   "%s/reset/%s" % (self.base, tok)))
            if p == "/people/erase" and other:
                if f.get("confirm", "").strip().lower() != other["email"]:
                    raise ac.Problem("The email you typed does not match, so nothing was deleted.")
                ac.erase_user(s, other["id"])
                return go("/people")
        return Response(views.simple("Not found", "This does not exist, or you do not have access to it.", "/",
                                     "Back to the start"), 404)


# ------------------------------------------------------------------ AWS Lambda

_app = None


def lambda_handler(event, context):
    global _app
    if _app is None:
        from .store import DynamoStore
        _app = App(DynamoStore(os.environ["TABLE"]), os.environ["BASE_URL"], os.environ.get("BOOTSTRAP_HASH", ""))
    http = event["requestContext"]["http"]
    body = event.get("body") or ""
    body = base64.b64decode(body) if event.get("isBase64Encoded") else body.encode("utf-8")
    cookies = dict(c.split("=", 1) for c in event.get("cookies", []) if "=" in c)
    t0 = time.time()
    r = _app.handle(Request(http["method"], event.get("rawPath", "/"), event.get("rawQueryString", ""),
                            event.get("headers"), body, http.get("sourceIp", ""), cookies))
    kind = event.get("rawPath", "/").split("/")[1][:20]  # the first part only: links hold secrets further on
    print(json.dumps({"method": http["method"], "page": kind, "status": r.status,
                      "ms": int((time.time() - t0) * 1000)}))
    return {"statusCode": r.status, "headers": r.headers, "cookies": r.cookies, "isBase64Encoded": True,
            "body": base64.b64encode(b"" if http["method"] == "HEAD" else r.body).decode("ascii")}
