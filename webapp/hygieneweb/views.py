"""HTML pages. Every value goes through h(), so a name can never become markup."""
import datetime
import functools
import hashlib
import json
import os
from html import escape
from urllib.parse import urlencode

from . import analytics as an
from .pricing import PRICES_READ, cost
from .vendor import CHECK_COUNT, check_info


class Raw(str):
    """Markup that is already safe."""


def h(v):
    return v if isinstance(v, Raw) else Raw(escape(str(v), quote=True))


def j(*parts):
    return Raw("".join(h(p) for p in parts))


def t(template, *args):
    """Fill {} in a literal template with escaped values."""
    return Raw(template.format(*[h(a) for a in args]))


# ------------------------------------------------------------------ numbers

def num(n):
    n = float(n)
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e4, "K")):
        if abs(n) >= size:
            return "%.1f%s" % (n / (1e3 if unit == "K" else size), unit)
    return "{:,.0f}".format(n)


def money(x):
    return "$%s" % ("{:,.0f}".format(x) if x >= 100 else "%.2f" % x)


def hours(s):
    return "%dh %02dm" % (s // 3600, s % 3600 // 60)


def shown(metric, v):
    return money(v) if metric == "cost" else num(v)


def when(ts):
    return Raw('<time datetime="%s">%s</time>' % (h(ts), h(ts[:10]))) if ts else h("never")


def fresh(ts):
    """When the newest data arrived. app.js turns it into the reader's own time."""
    if not ts:
        return "no data yet"
    return t('newest data <time datetime="{}" data-ago>{} UTC</time>', ts, ts[:16].replace("T", " "))


@functools.lru_cache(None)
def static(name):
    """The address changes with the content, so a browser never mixes a new page with an old script."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", name), "rb") as f:
        return "/static/%s?v=%s" % (name, hashlib.sha256(f.read()).hexdigest()[:10])


# ------------------------------------------------------------------ page frame

def page(title, body, me=None, csrf="", flash="", active=""):
    links = []
    if me:
        if me["role"] == "admin":
            links.append(("/org", "All teams"))
        elif me["role"] == "manager" and me["team"]:
            links.append(("/team/" + me["team"], "My team"))
        links += [("/me", "My usage"), ("/setup", "Set up"), ("/guides", "Guides")]
        if me["role"] in ("admin", "manager"):
            links.append(("/people", "People"))
    elif active == "/guides":
        links = [("/guides", "Guides"), ("/login", "Sign in")]
    items = j(*[t('<li class="nav-item{}"><a class="nav-link" href="{}"{}>{}</a></li>', " active" if u == active
                  else "", u, Raw(' aria-current="page"') if u == active else "", n) for u, n in links])
    who = t('<div class="top-who"><a href="/account">{}</a><form method="post" action="/logout">{}<button '
            'class="btn btn-link p-0">Sign out</button></form></div>', me["name"], hidden(csrf)) if me else ""
    nav = t('<header class="navbar navbar-expand d-print-none"><div class="container-xl"><a class="navbar-brand" '
            'href="/">Claude Hygiene</a><nav aria-label="Main"><ul class="navbar-nav">{}</ul></nav>{}</div></header>',
            items, who) if links else ""
    note = t('<div class="alert alert-info" role="status">{}</div>', flash) if flash else ""
    css = "".join('<link rel="stylesheet" href="%s">' % static(n + ".css") for n in ("tabler", "sortable", "app"))
    js = "".join('<script src="%s" defer></script>' % static(n + ".js") for n in ("chart", "sortable", "app"))
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1"><title>%s · Claude Hygiene</title>'
            '<link rel="icon" href="data:,"><script src="%s"></script>%s%s</head>'
            '<body><div class="page">%s<main class="page-body"><div class="container-xl">%s%s</div></main></div>'
            '</body></html>' % (h(title), static("theme.js"), css, js, nav, note, body))


def hidden(csrf):
    return t('<input type="hidden" name="csrf" value="{}">', csrf)


def field(label, name, kind="text", value="", extra="", hint=""):
    return t('<label class="mb-3 d-block"><span class="form-label">{}</span><input class="form-control" name="{}" '
             'type="{}" value="{}" required {}>{}</label>', label, name, kind, value, Raw(extra),
             t('<span class="form-hint">{}</span>', hint) if hint else "")


def select(label, name, options, value=""):
    opts = j(*[t('<option value="{}"{}>{}</option>', v, Raw(" selected") if v == value else "", n)
               for v, n in options])
    return t('<label class="mb-3 d-block"><span class="form-label">{}</span><select class="form-select" name="{}">{}'
             '</select></label>', label, name, opts)


def button(text, cls="btn-primary", extra=""):
    return t('<button class="btn {}" {}>{}</button>', cls, Raw(extra), text)


def card(title, body, note="", col="col-12", pad=True):
    """One section. pad=False for a table that fills the card."""
    head_ = t('<div class="card-header"><div><h2 class="card-title">{}</h2>{}</div></div>', title,
              t('<p class="card-subtitle">{}</p>', note) if note else "") if title else ""
    return t('<section class="{}"><div class="card h-100">{}{}</div></section>', col, head_,
             t('<div class="card-body">{}</div>', body) if pad else body)


def row(*cards):
    return t('<div class="row row-cards mb-3">{}</div>', j(*cards))


def table(heads, rows, cls="", sort=True):
    """heads: [(text, is a number)]; rows: [[cell or (cell, sort value)]]"""
    top = j(*[t('<th{}>{}</th>', Raw(' class="text-end"') if n else "", x) for x, n in heads])
    def cell(i, c):
        c, by = c if isinstance(c, tuple) else (c, None)
        return t('<td{}{}>{}</td>', Raw(' class="text-end num"') if heads[i][1] else "",
                 t(' data-sort="{}"', by) if by is not None else "", c)
    body = j(*[t("<tr>{}</tr>", j(*[cell(i, c) for i, c in enumerate(r)])) for r in rows])
    return t('<div class="table-responsive"><table class="table table-vcenter card-table{} {}"><thead><tr>{}</tr>'
             '</thead><tbody>{}</tbody></table></div>', " sortable n-last" if sort and len(rows) > 1 else "", cls, top,
             body)


def narrow(title, body, me=None, csrf="", flash="", active="", wide=False):
    return page(title, t('<div class="{}"><div class="card card-md"><div class="card-body">{}</div></div></div>',
                         "narrow wide" if wide else "narrow", body), me, csrf, flash, active)


def simple(title, text, link="", link_text=""):
    more = t('<a class="btn btn-primary" href="{}">{}</a>', link, link_text) if link else ""
    return narrow(title, t("<h1>{}</h1><p>{}</p>{}", title, text, more))


def _error(error):
    return t('<div class="alert alert-danger" role="alert">{}</div>', error) if error else ""


def login(error="", email=""):
    return narrow("Sign in", t('<h1>Claude Hygiene</h1><p>Sign in to see your setup checks and your Claude Code '
                               'usage.</p>{}<form method="post" action="/login">{}{}{}</form><p class="text-secondary '
                               'mt-3">No account, or a lost password? Ask your admin for a link.</p><p class="mb-0"><a href="/guides">Read the guides</a></p>', _error(error),
                               field("Email", "email", "email", email, 'autocomplete="username" autofocus'),
                               field("Password", "password", "password", "", 'autocomplete="current-password"'),
                               button("Sign in")))


def choose_password(title, intro, action, button_text, ask=False, error="", email="", name=""):
    who = j(field("Your name", "name", value=name), field("Your work email", "email", "email", email)) if ask else ""
    return narrow(title, t('<h1>{}</h1><p>{}</p>{}<form method="post" action="{}">{}{}{}</form>', title, intro,
                           _error(error), action, who,
                           field("Password", "password", "password", "", 'minlength="12" autocomplete="new-password"',
                                 "At least 12 characters."), button(button_text)))


# ------------------------------------------------------------------ parts of a report

def chart(title, kind, points, fmt, note="", tools=""):
    """points: [(day, value or None)]. Chart.js draws it from the data attribute; the table holds the same numbers."""
    data = json.dumps({"kind": kind, "name": title, "fmt": fmt, "days": [d for d, _ in points],
                       "values": [v for _, v in points]})
    show = {"money": money, "percent": lambda v: "%d%%" % v}.get(fmt, num)
    rows = [[d, (show(v), v)] for d, v in reversed(points) if v]
    alt = t('<details class="mt-2"><summary>Show as a table</summary>{}</details>',
            table([("Day", 0), (title, 1)], rows)) if rows else ""
    return card(title, t('{}<div class="chart-box"><canvas data-chart="{}" role="img" aria-label="{}"></canvas></div>{}',
                         tools, data, title, alt), note)


def change(now, before, had):
    """The difference with the period before. No color: more use is not better or worse."""
    if not had:
        return ""
    if not before:
        return "new" if now else ""
    p = round(100.0 * (now - before) / before)
    return "no change" if p == 0 else "%s %d%%" % ("up" if p > 0 else "down", abs(p))


def tile(label, value, note="", delta=""):
    return t('<div class="col-6 col-md-3"><div class="card card-sm h-100"><div class="card-body"><div class="subheader">'
             '{}</div><div class="h1 mb-1">{}</div>{}{}</div></div></div>', label, value,
             t('<div class="text-secondary">{}</div>', note) if note else "",
             t('<div class="text-secondary small">{} on the period before</div>', delta) if delta else "")


def tiles(*items):
    return t('<div class="row row-cards mb-3">{}</div>', j(*items))


def top_list(title, unit, counts, people=None, col="col-lg-6", limit=10, empty="", note=""):
    """Names with a bar, most used first. people: {name: how many people used it}, for a team."""
    rows = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    if not rows:
        return card(title, t('<p class="text-secondary mb-0">{}</p>', empty or "None used in this range."), note, col)
    top = max(1, rows[0][1])
    heads = [("Name", 0), ("", 0), (unit, 1)] + ([("People", 1)] if people is not None else [])
    cells = [[t('<span class="text-break">{}</span>', k),
              (t('<progress class="progress progress-sm" value="{}" max="{}" aria-hidden="true"></progress>', n, top), n),
              (num(n), n)] + ([(people.get(k, 1))] if people is not None else []) for k, n in rows]
    more = t('<details class="card-body"><summary>Show {} more</summary>{}</details>', len(rows) - limit,
             table(heads, cells[limit:], "bars")) if len(rows) > limit else ""
    return card(title, j(table(heads, cells[:limit], "bars"), more), note, col, pad=False)


STATUS = {"passed": ("text-green", "✓", "Pass"), "failed": ("text-red", "✕", "Fix"),
          "not_counted": ("text-secondary", "–", "n/a")}


def status(outcome, short=False):
    cls, icon, word = STATUS.get(outcome, STATUS["not_counted"])
    return t('<span class="text-nowrap"{}><b class="{}" aria-hidden="true">{}</b> <span class="{}">{}</span></span>',
             t(' title="{}"', word) if short else "", cls, icon, "visually-hidden" if short else "", word)


def percent(p, c):
    return "%d%%" % round(100.0 * p / c) if c else "–"


# ------------------------------------------------------------------ filters

RANGES = ((7, "7 days"), (30, "30 days"), (90, "90 days"))


def report_head(title, sub, path, view, days, metric):
    def link(label, on, **kw):
        q = dict({"view": view, "days": days, "metric": metric}, **kw)
        return t('<a class="btn{}" href="{}?{}"{}>{}</a>', " active" if on else "", path, urlencode(q),
                 Raw(' aria-current="true"') if on else "", label)
    tabs = j(link("Usage", view == "usage", view="usage"), link("Hygiene", view == "hygiene", view="hygiene"))
    rng = j(*[link(n, d == days, days=d) for d, n in RANGES])
    return t('<div class="report-head"><div><h1 class="page-title">{}</h1><div class="text-secondary">{}</div></div>'
             '<div class="btn-list"><div class="btn-group" role="group" aria-label="View">{}</div>'
             '<div class="btn-group" role="group" aria-label="Range">{}</div>'
             '<a class="btn" href="{}.csv?days={}">Download usage CSV</a></div></div>', title, sub, tabs, rng, path, days)


def metric_picker(path, days, metric):
    return t('<form method="get" action="{}" class="metric"><input type="hidden" name="view" value="usage">'
             '<input type="hidden" name="days" value="{}"><label>Show <select class="form-select form-select-sm" '
             'name="metric" data-submit>{}</select></label><noscript><button class="btn btn-sm">Show</button></noscript>'
             '</form>', path, days, j(*[t('<option value="{}"{}>{}</option>', k, Raw(" selected") if k == metric else
                                          "", n) for k, n in an.METRICS]))


# ------------------------------------------------------------------ usage

def usage_tiles(s, was, people=None):
    """was: the totals of the period before. people: (active, active before, all) for a team."""
    had = was["active_days"] > 0
    d = lambda k: change(s[k], was[k], had)  # noqa: E731
    first = tile("Active people", "%d of %d" % (people[0], people[2]), "sent usage in this range",
                 change(people[0], people[1], had)) if people else \
        tile("Active days", s["active_days"], "", d("active_days"))
    return tiles(first, tile("Sessions", num(s["sessions"]), "%s from first to last message" % hours(s["span_s"]),
                             d("sessions")),
                 tile("Prompts", num(s["prompts"]), "%s Claude turns" % num(s["assistant_turns"]), d("prompts")),
                 tile("Estimated cost", money(s["cost"]), "%s tokens, at API list prices" % num(s["tokens"]), d("cost")),
                 tile("Lines changed", num(s["lines"]), "+%s / -%s" % (num(s["lines_added"]), num(s["lines_removed"])),
                      d("lines")),
                 tile("Commits", num(s["commits"]), "%s pull requests" % num(s["prs"]), d("commits")),
                 tile("Tool calls", num(s["tool_calls"]), "%s MCP calls" % num(sum(s["mcp"].values())),
                      d("tool_calls")),
                 tile("Skill uses", num(sum(s["skills"].values())), "%s subagent starts" %
                      num(sum(s["subagents"].values())), change(sum(s["skills"].values()), sum(was["skills"].values()),
                                                                had)))


KINDS = (("company", "Company", "bg-blue-lt"), ("personal", "Personal", "bg-green-lt"),
         ("third_party", "Third-party plugin", "bg-orange-lt"), ("unknown", "Built in or other", "bg-secondary-lt"))
KIND_HELP = ("Company: in a project's .claude folder, or on the admin's company list. Personal: in the person's own "
             "~/.claude folder. Third-party plugin: from an installed plugin. Built in or other: part of Claude Code, "
             "or not found on the machine.")


def skills_cards(s, company, team):
    rows = an.skill_rows(s, company)
    if not rows:
        return card("Skills", t('<p class="mb-1">No skill used in this range.</p><p class="text-secondary mb-0">A skill '
                                'counts when a person types its command, such as /commit, or when Claude loads it.</p>'))
    names = {k: (n, c) for k, n, c in KINDS}
    kinds = an.kind_totals(rows)
    all_ = sum(kinds.values())
    by_kind = [[t('<span class="badge {}">{}</span>', c, n), (num(kinds.get(k, 0)), kinds.get(k, 0)),
                percent(kinds.get(k, 0), all_)] for k, n, c in KINDS]
    cells = [[t('<span class="text-break">{}</span>', name), t('<span class="badge {}">{}</span>', names[kind][1],
                                                               names[kind][0]), (num(n), n)] +
             ([p] if team else []) for name, kind, n, p in rows]
    heads = [("Skill", 0), ("Whose", 0), ("Uses", 1)] + ([("People", 1)] if team else [])
    more = t('<details class="card-body"><summary>Show {} more</summary>{}</details>', len(rows) - 15,
             table(heads, cells[15:])) if len(rows) > 15 else ""
    return j(card("Skills", j(table(heads, cells[:15]), more), "", "col-lg-7", pad=False),
             card("Whose skills", j(table([("Whose", 0), ("Uses", 1), ("Share", 1)], by_kind, sort=False),
                                    t('<div class="card-body text-secondary">{}</div>', KIND_HELP)), "", "col-lg-5",
                  pad=False))


def models_card(s):
    rows = sorted(s["models"].items(), key=lambda kv: -sum(kv[1]))
    if not rows:
        return card("Models", t('<p class="text-secondary mb-0">No tokens in this range.</p>'))
    cells = []
    for m, r in rows:
        price, unpriced = cost({m: r})
        cells.append([m] + [(num(x), x) for x in r] + [("no price", 0) if unpriced else (money(price), price)])
    return card("Models", table([("Model", 0), ("Input", 1), ("Output", 1), ("Cache read", 1), ("Cache write", 1),
                                 ("Estimate", 1)], cells),
                "API list prices read on %s, with the 5-minute price for cache writes. This is not a bill: a Claude "
                "plan is not paid per token." % PRICES_READ, pad=False)


def projects_card(s):
    rows = sorted(s["projects"].items(), key=lambda kv: (-kv[1]["prompts"], kv[0]))
    if not rows:
        return card("Projects", t('<p class="text-secondary mb-0">No project in this range.</p>'))
    cells = []
    for n, p in rows[:40]:
        c, lines = cost(p["models"])[0], p["lines_added"] + p["lines_removed"]
        cells.append([n if n != "invalid" else "name not readable", p["starts"], (num(p["prompts"]), p["prompts"]),
                      (num(p["tool_calls"]), p["tool_calls"]), (num(lines), lines), p["commits"], p["prs"],
                      (money(c), c)])
    return card("Projects", table([("Project", 0), ("Sessions", 1), ("Prompts", 1), ("Tool calls", 1), ("Lines", 1),
                                   ("Commits", 1), ("PRs", 1), ("Estimate", 1)], cells), pad=False)


MODES = {"default": "Asks before changes", "acceptEdits": "Accepts edits", "plan": "Plan mode", "auto": "Auto mode",
         "bypassPermissions": "Skips all permissions", "dontAsk": "Never asks", "other": "Not known"}


def usage_details(s, company=(), team=False):
    p = s["people"] if team else {}
    note = ""
    if s["not_counted"]:
        note = t('<div class="alert alert-warning">{} of {} summaries could not be counted, for example because a '
                 'session was very large. Their skills and tools still show.</div>', sum(s["not_counted"].values()),
                 s["summaries"])
    # MCP calls have their own card, with the name of each server.
    tools = {k: n for k, n in s["tools"].items() if k != "mcp"}
    modes = {MODES.get(k, k): n for k, n in s["mode_turns"].items()}
    return j(note, row(skills_cards(s, company, team)),
             row(top_list("Tools", "Calls", tools, p.get("tools")),
                 top_list("Subagents", "Starts", s["subagents"], p.get("subagents")),
                 top_list("MCP servers", "Calls", s["mcp"], p.get("mcp")),
                 top_list("MCP tools", "Calls", s["mcp_tools"], p.get("mcp_tools"))),
             row(projects_card(s), models_card(s), top_list("Permission mode", "Claude turns", modes,
                                                            note="How freely Claude worked in these sessions.")))


def members_card(rows, hyg, metric):
    """rows: [(user, totals)]"""
    cells = []
    for u, s in sorted(rows, key=lambda r: (-r[1][metric], r[0]["name"].lower())):
        x, skills = hyg[u["id"]], s["skills"]
        cells.append([(t('<a href="/person/{}">{}</a>{}', u["id"], u["name"], "" if u["active"] else
                         t(' <span class="badge bg-secondary-lt">off</span>')), u["name"].lower()),
                      s["active_days"], (num(s["sessions"]), s["sessions"]), (num(s["prompts"]), s["prompts"]),
                      (money(s["cost"]), s["cost"]), (num(s["lines"]), s["lines"]), (num(s["commits"]), s["commits"]),
                      (num(s["prs"]), s["prs"]), (num(sum(skills.values())), sum(skills.values())),
                      (percent(x["passed"], x["counted"]), x["passed"] / x["counted"] if x["counted"] else -1),
                      (s["last_day"] or "none", s["last_day"])])
    return card("People", table([("Name", 0), ("Active days", 1), ("Sessions", 1), ("Prompts", 1), ("Estimate", 1),
                                 ("Lines", 1), ("Commits", 1), ("PRs", 1), ("Skill uses", 1), ("Checks pass", 1),
                                 ("Last active", 0)], cells),
                "How much each person uses Claude Code. It does not measure how good or how hard the work was. Select "
                "a column title to sort.", pad=False)


def attention_card(rows, hyg, today):
    """What a manager can act on: no data, no recent use, checks to fix."""
    link = lambda u, q="": t('<a href="/person/{}{}">{}</a>', u["id"], q, u["name"])  # noqa: E731
    on = [(u, s) for u, s in rows if u["active"]]
    week = (datetime.date.fromisoformat(today) - datetime.timedelta(days=8)).isoformat()
    groups = (("No usage in this range. Ask them to run the setup prompt.", [link(u) for u, s in on if not
                                                                             s["last_day"]]),
              ("No use in the last 7 days.", [link(u) for u, s in on if s["last_day"] and s["last_day"] < week]),
              ("Setup checks to fix.", [t("{} ({})", link(u, "?view=hygiene"), len(hyg[u["id"]]["open"]))
                                        for u, _ in on if hyg[u["id"]]["open"]]))
    items = [t('<li class="mb-1"><b>{}</b> {}</li>', text, j(*[j(", " if i else "", x) for i, x in enumerate(names)]))
             for text, names in groups if names]
    return card("Needs attention", t('<ul class="mb-0 ps-3">{}</ul>', j(*items)) if items else
                t('<p class="mb-0">Nothing: everyone is active, and no check fails.</p>'))


def days_card(docs):
    cells = []
    for day, d in reversed(docs):
        s = an.total([(day, d)])
        cells.append([day] + [(num(s[k]), s[k]) for k in ("sessions", "prompts", "tool_calls")] +
                     [(money(s["cost"]), s["cost"])] + [(num(s[k]), s[k]) for k in ("lines", "commits", "prs")] +
                     [sum(s["skills"].values())])
    return card("By day", table([("Day", 0), ("Sessions", 1), ("Prompts", 1), ("Tool calls", 1), ("Estimate", 1),
                                 ("Lines", 1), ("Commits", 1), ("PRs", 1), ("Skill uses", 1)], cells), pad=False)


def teams_card(rows):
    """rows: [(team, people, active, totals, passed, counted)]"""
    cells = [[t('<a href="/team/{}">{}</a>', x["id"], x["name"]), ("%d of %d" % (a, n), a),
              (num(s["sessions"]), s["sessions"]), (num(s["prompts"]), s["prompts"]), (num(s["tokens"]), s["tokens"]),
              (money(s["cost"]), s["cost"]), (num(s["commits"]), s["commits"]), (percent(p, c), p / c if c else -1)]
             for x, n, a, s, p, c in rows]
    return card("Teams", table([("Team", 0), ("Active people", 1), ("Sessions", 1), ("Prompts", 1), ("Tokens", 1),
                                ("Estimate", 1), ("Commits", 1), ("Checks pass", 1)], cells), pad=False)


# ------------------------------------------------------------------ hygiene

def trend_chart(trend):
    return row(chart("Checks that pass", "line", trend, "percent")) if any(v is not None for _, v in trend) else ""


def hygiene_team(rows, trend):
    """rows: [(user, person_hygiene)]"""
    known = [(u, x) for u, x in rows if x["counted"]]
    p, c = sum(x["passed"] for _, x in known), sum(x["counted"] for _, x in known)
    head = tiles(tile("Checks that pass", percent(p, c), "newest report of each project"),
                 tile("People who report", "%d of %d" % (len(known), len(rows))),
                 tile("People with something to fix", sum(1 for _, x in known if x["open"])),
                 tile("Fixed the same day", sum(x["fixed"] for _, x in known), "in this range"))
    worst = an.failing([x for _, x in known])
    fails = card("What fails most", table([("Check", 0), ("Area", 0), ("People", 1)], [
        [check_info(n)["title"], check_info(n)["area"], k] for n, k in worst]), pad=False) if worst else card(
            "What fails most", t('<p class="mb-0">{}</p>', "No failed checks." if known else
                                 "No reports yet. They arrive after people run the setup prompt."))
    heads = [("Name", 0), ("Pass", 1)] + [(t('<abbr title="{}">{}</abbr>', check_info(n)["title"], n), 0)
                                          for n in range(1, CHECK_COUNT + 1)] + [("Last report", 0)]
    cells = [[t('<a href="/person/{}?view=hygiene">{}</a>', u["id"], u["name"]),
              (percent(x["passed"], x["counted"]), x["passed"] / x["counted"] if x["counted"] else -1)] +
             [status(x["checks"].get(str(n)), True) if x["counted"] else "" for n in range(1, CHECK_COUNT + 1)] +
             [when(x["last"]) if x["last"] else "none"] for u, x in rows]
    key = j(*[t("<li>{}</li>", check_info(n)["short"]) for n in range(1, CHECK_COUNT + 1)])
    grid = card("Every check, by person", j(table(heads, cells), t(
        '<details class="card-body"><summary>What the numbers mean</summary><ol>{}</ol></details>', key)), pad=False)
    return j(head, trend_chart(trend), row(fails, grid))


def hygiene_person(x, trend, own):
    if not x["projects"]:
        return row(card("", t("<p class='mb-0'>No hygiene report yet. {}</p>", t(
            '<a href="/setup">Set up this machine</a> to run the checks.') if own else "")))
    head = tiles(tile("Checks that pass", percent(x["passed"], x["counted"]), "newest report of %d project%s" % (
        len(x["projects"]), "" if len(x["projects"]) == 1 else "s")), tile("Checks to fix", len(x["open"])),
                 tile("Fixed the same day", x["fixed"], "in this range"),
                 tile("Setup level", x["level"], ("nothing yet", "instructions", "skills", "agents")[x["level"]]))
    todo = ""
    if x["open"]:
        how = ("Open Claude Code in the project. Claude offers these fixes in the first session of the day. To start "
               "now, open a check below and paste its text into Claude Code.") if own else \
            "The fix that Claude offers this person for each check:"
        todo = card("To fix", j(*[
            t('<details class="fix"><summary>{} {} <span class="text-secondary">{}</span></summary><p class="copy" '
              'data-copy>{}</p><p class="text-secondary mt-2">Why: {}</p></details>', status("failed", True), i["title"],
              ", ".join(d["project"] for d in x["projects"]
                        if d["last"]["checks"].get(str(i["n"])) == "failed")[:200], i["fix"], i["source"])
            for i in [check_info(n) for n in x["open"]]]), how)
    per = j(*[t('<details class="fix"><summary><b>{}</b> {} of {} pass <span class="text-secondary">{}</span></summary>'
                '{}</details>', d["project"], *an.report_score(d["last"]), when(d["last"]["at"]),
                table([("Result", 0), ("Check", 0)], [[status(d["last"]["checks"].get(str(n))), check_info(n)["title"]]
                                                      for n in range(1, CHECK_COUNT + 1)], sort=False))
              for d in x["projects"]])
    return j(head, row(todo, card("Projects", per)), trend_chart(trend))


# ------------------------------------------------------------------ setup, account, people

def setup_prompt(base, code):
    return (
        "Set up Claude Hygiene for me on this machine. I agree to what it reports, listed here:\n"
        "- Hygiene: which of the {n} setup checks pass or fail in each project, and the project's name.\n"
        "- Usage: the names of the skills, subagents and MCP tools I use, and per session the counts of prompts, "
        "tool calls, lines changed, commits, pull requests and tokens per model, with the project's name.\n"
        "- Who sees it: me, the managers of my team and the admins, for me by name, at {b}\n"
        "- Never sent: my prompts, any text, commands, file contents or paths.\n\n"
        "Steps:\n"
        "1. Download the installer to a new temporary folder:\n"
        "   curl -fsS {b}/setup.py -o \"$(mktemp -d)/setup.py\"\n"
        "   Read it, and tell me in two sentences what it changes.\n"
        "2. Run it from this project's folder:\n"
        "   python3 <that folder>/setup.py --server {b} --code {c}\n"
        "   It writes to ~/.claude, so ask me for permission if you need it. The code works once, for one hour.\n"
        "3. The installer prints my hygiene score and what to fix. Show me the score. Then offer the fixes one at a "
        "time: show the planned change, wait for my yes, then write it.\n"
        "4. After the last fix, run the recheck command that the installer printed. Tell me the score before and "
        "after.\n\n"
        "From then on, the first session of each day in a project checks again, reports, and offers fixes in that "
        "same session. If a step fails, stop and show me the error. Do not work around it."
    ).format(n=CHECK_COUNT, b=base, c=code)


def setup(me, csrf, base, code=None, machines=()):
    if code:
        box = t('<p>Open Claude Code in one of your projects and paste this prompt. The code in it works once, for one '
                'hour, and connects the machine to your account ({}). For someone else, send an invite: they '
                'make their own prompt.</p><pre class="copy" data-copy>{}</pre>', me["email"], setup_prompt(base, code))
    else:
        box = t('<form method="post" action="/setup">{}{}</form>', hidden(csrf), button("Make my setup prompt"))
    has = t("<p>You are connected on {} machine{}. Use a new prompt for another machine, or to update this one.</p>",
            len(machines), "" if len(machines) == 1 else "s") if machines else ""
    return narrow("Set up", t(
        '<h1>Set up your machine</h1><p>One prompt does everything: it runs all {} hygiene checks, offers the fixes, '
        'and turns on the daily check and usage tracking.</p>{}{}'
        '<h2 class="mt-4">What it reports</h2><ul><li>Which checks pass or fail, for each project by name.</li><li>The '
        'names of skills, subagents and MCP tools you use, and counts per session: prompts, tool calls, lines, commits, '
        'pull requests and tokens.</li><li>Never your prompts, text, commands, file contents or paths.</li></ul>'
        '<p>You, the managers of your team and the admins can see your numbers, by name.</p>'
        '<h2 class="mt-4">Switch it off</h2><p>To stop all reporting from a machine, run:</p>'
        '<pre class="copy" data-copy>touch ~/.claude/usage-tracking/off</pre>', CHECK_COUNT, has, box),
        me, csrf, active="/setup", wide=True)


def account(me, csrf, machines, flash=""):
    rows = [[{"Darwin": "Mac"}.get(m["os"], m["os"]),
             "connected " + datetime.date.fromtimestamp(m["created"]).isoformat(),
             t('<form method="post" action="/account/revoke">{}<input type="hidden" name="id" value="{}">{}</form>',
               hidden(csrf), m["id"], button("Disconnect", "btn-sm"))] for m in machines]
    return narrow("Account", t(
        '<h1>{}</h1><p class="text-secondary">{} · {}</p><h2 class="mt-4">Machines</h2>{}<h2 class="mt-4">Change your '
        'password</h2><form method="post" action="/account/password">{}{}{}{}</form>',
        me["name"], me["email"], me["role"], table([("Machine", 0), ("Since", 0), ("", 0)], rows, sort=False)
        if machines else t('<p>No machine is connected. <a href="/setup">Set one up</a>.</p>'), hidden(csrf),
        field("Current password", "current", "password", "", 'autocomplete="current-password"'),
        field("New password", "password", "password", "", 'minlength="12" autocomplete="new-password"',
              "At least 12 characters. You are signed out everywhere."), button("Change password")), me, csrf, flash)


def people(me, csrf, everyone, teams, company=(), flash="", link=None):
    names = {x["id"]: x["name"] for x in teams}
    admin = me["role"] == "admin"
    show = row(card("", t('<p>{}</p><pre class="copy" data-copy>{}</pre>', *link))) if link else ""
    team_opts = [("", "No team")] + [(x["id"], x["name"]) for x in teams]
    roles = [("member", "Member"), ("manager", "Manager of the team"), ("admin", "Admin (sees all teams)")]
    invite = card("Invite someone", t(
        '<form method="post" action="/people/invite">{}{}{}{}{}</form>', hidden(csrf), field("Name", "name"),
        field("Work email", "email", "email"), j(select("Role", "role", roles), select("Team", "team", team_opts))
        if admin else t("<p>They join {} as a member.</p>", names.get(me["team"], "your team")),
        button("Make an invite link")), "You send the link yourself. It works once, for 7 days.", "col-lg-6")
    team_box = card("Teams", t('{}<form method="post" action="/teams/add">{}{}{}</form>', j(*[
        t('<form method="post" action="/teams/edit" class="input-group mb-2">{}<input type="hidden" name="id" value="{}">'
          '<input class="form-control" name="name" value="{}" aria-label="Team name" required>{}{}</form>', hidden(csrf),
          x["id"], x["name"], button("Rename", "", 'name="do" value="rename"'),
          button("Delete", "", 'name="do" value="delete"')) for x in teams]), hidden(csrf), field("New team", "name"),
        button("Add team")), "", "col-lg-6") if admin else ""
    company_box = card("Company skills", t(
        '<form method="post" action="/people/company">{}<label class="mb-3 d-block"><span class="form-label">Plugin or '
        'skill names, with a comma between them</span><textarea class="form-control" name="names" rows="2">{}</textarea>'
        '<span class="form-hint">For a plugin, write the part before the colon: "acme" covers acme:deploy. Skills in a '
        "project's .claude folder already count as company.</span></label>{}</form>", hidden(csrf), ", ".join(company),
        button("Save")), "These count as Company in every report, also for past days.") if admin else ""
    cells = []
    for u in everyone:
        edit = t('<details><summary>Edit</summary><div class="edit"><form method="post" action="/people/edit">{}'
                 '<input type="hidden" name="id" value="{}">{}{}{}{}</form>'
                 '<form method="post" action="/people/reset" class="my-3">{}<input type="hidden" name="id" value="{}">{}'
                 '</form><form method="post" action="/people/erase">{}<input type="hidden" name="id" value="{}">{}{}'
                 '</form></div></details>', hidden(csrf), u["id"], select("Role", "role", roles, u["role"]),
                 select("Team", "team", team_opts, u["team"]),
                 select("Access", "active", [("1", "On"), ("", "Off")], "1" if u["active"] else ""), button("Save"),
                 hidden(csrf), u["id"], button("Make a new-password link", ""), hidden(csrf), u["id"],
                 field("To delete this person and all their data, type their email", "confirm", "text", "",
                       'autocomplete="off"'), button("Delete for good", "btn-outline-danger")) if admin else ""
        cells.append([t('<a href="/person/{}">{}</a><div class="text-secondary">{}</div>', u["id"], u["name"],
                        u["email"]), names.get(u["team"], "–"), u["role"], "on" if u["active"] else "off"] +
                     ([edit] if admin else []))
    heads = [("Name", 0), ("Team", 0), ("Role", 0), ("Access", 0)] + ([("", 0)] if admin else [])
    return page("People", j(t('<h1 class="page-title mb-3">People</h1>'), show, row(
        card("", table(heads, cells, sort=False), pad=False), invite, team_box, company_box)), me, csrf, flash, "/people")
