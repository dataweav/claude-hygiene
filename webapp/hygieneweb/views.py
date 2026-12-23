"""HTML pages. Every value goes through h(), so a name can never become markup."""
import datetime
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


# ------------------------------------------------------------------ page frame

def page(title, body, me=None, csrf="", flash="", active=""):
    nav = ""
    if me:
        links = []
        if me["role"] == "admin":
            links.append(("/org", "All teams"))
        elif me["role"] == "manager":
            links.append(("/team/" + me["team"], "My team"))
        links += [("/me", "My usage"), ("/setup", "Set up")]
        if me["role"] in ("admin", "manager"):
            links.append(("/people", "People"))
        items = j(*[t('<a href="{}"{}>{}</a>', u, Raw(' aria-current="page"') if u == active else "", n)
                    for u, n in links])
        nav = t('<header class="top"><a class="brand" href="/">Claude Hygiene</a><nav aria-label="Main">{}</nav>'
                '<div class="who"><a href="/account">{}</a><form method="post" action="/logout">{}'
                '<button class="link">Sign out</button></form></div></header>', items, me["name"], hidden(csrf))
    note = t('<p class="flash" role="status">{}</p>', flash) if flash else ""
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1"><title>%s · Claude Hygiene</title>'
            '<link rel="stylesheet" href="/static/app.css"><script src="/static/app.js" defer></script></head>'
            '<body>%s<main>%s%s</main></body></html>' % (h(title), nav, note, body))


def hidden(csrf):
    return t('<input type="hidden" name="csrf" value="{}">', csrf)


def field(label, name, kind="text", value="", extra="", hint=""):
    return t('<label class="field"><span>{}</span><input name="{}" type="{}" value="{}" required {}>{}</label>',
             label, name, kind, value, Raw(extra), t('<small>{}</small>', hint) if hint else "")


def select(label, name, options, value=""):
    opts = j(*[t('<option value="{}"{}>{}</option>', v, Raw(" selected") if v == value else "", n)
               for v, n in options])
    return t('<label class="field"><span>{}</span><select name="{}">{}</select></label>', label, name, opts)


def simple(title, text, link="", link_text=""):
    more = t('<p><a class="button" href="{}">{}</a></p>', link, link_text) if link else ""
    return page(title, t('<section class="narrow"><h1>{}</h1><p>{}</p>{}</section>', title, text, more))


def login(error="", email=""):
    err = t('<p class="error" role="alert">{}</p>', error) if error else ""
    return page("Sign in", t('<section class="narrow"><h1>Claude Hygiene</h1><p>Sign in to see your setup checks '
                             'and your Claude Code usage.</p>{}<form method="post" action="/login">{}{}'
                             '<button>Sign in</button></form><p class="muted">No account, or a lost password? '
                             'Ask your admin for a link.</p></section>', err,
                             field("Email", "email", "email", email, 'autocomplete="username" autofocus'),
                             field("Password", "password", "password", "", 'autocomplete="current-password"')))


def choose_password(title, intro, action, button, ask=False, error="", email="", name=""):
    err = t('<p class="error" role="alert">{}</p>', error) if error else ""
    who = j(field("Your name", "name", value=name), field("Your work email", "email", "email", email)) if ask else ""
    return page(title, t('<section class="narrow"><h1>{}</h1><p>{}</p>{}<form method="post" action="{}">{}{}'
                         '<button>{}</button></form></section>', title, intro, err, action, who,
                         field("Password", "password", "password", "",
                               'minlength="12" autocomplete="new-password"', "At least 12 characters."), button))


# ------------------------------------------------------------------ charts

W, H, LEFT, BOTTOM, TOP = 720, 200, 52, 22, 10


def _nice(v):
    if v <= 0:
        return 1
    mag = 10 ** (len(str(int(v))) - 1) if v >= 1 else 0.01
    while mag * 10 < v:
        mag *= 10
    return next(m * mag for m in (1, 2, 4, 6, 8, 10) if m * mag >= v)


def _x_labels(days, slot):
    step = max(1, round(len(days) / 6))
    return j(*[t('<text class="tick" x="{}" y="{}" text-anchor="middle">{}</text>',
                 "%.1f" % (LEFT + slot * (i + .5)), H - 5, _short(d))
               for i, d in enumerate(days) if i % step == 0 and i + step / 2.0 < len(days) + 1])


def _short(day):
    d = datetime.date.fromisoformat(day)
    return "%s %d" % (d.strftime("%b"), d.day)


def _grid(top, label):
    out = []
    for f in (0, .5, 1):
        y = TOP + (H - TOP - BOTTOM) * (1 - f)
        out.append(t('<line class="grid" x1="{}" x2="{}" y1="{}" y2="{}"/><text class="tick" x="{}" y="{}" '
                     'text-anchor="end">{}</text>', LEFT, W, y, y, LEFT - 8, y + 4, label(top * f)))
    return j(*out)


def bar_chart(points, metric, name):
    days, values = [p[0] for p in points], [p[1] for p in points]
    top, slot = _nice(max(values, default=0)), (W - LEFT) / float(len(points))
    if metric != "cost":
        top = max(top, 2)
    bw, full, bars = min(24, max(2, slot - 2)), H - TOP - BOTTOM, []
    for i, (d, v) in enumerate(points):
        x, bh = LEFT + slot * i + (slot - bw) / 2, full * v / float(top)
        r = min(4, bw / 2, bh)
        y = H - BOTTOM - bh
        path = "M%.1f %.1fV%.1fQ%.1f %.1f %.1f %.1fH%.1fQ%.1f %.1f %.1f %.1fV%.1fZ" % (
            x, H - BOTTOM, y + r, x, y, x + r, y, x + bw - r, x + bw, y, x + bw, y + r, H - BOTTOM) if bh > 0 else ""
        bars.append(t('<g class="mark" data-tip="{}"><rect class="hit" x="{}" y="{}" width="{}" height="{}"/>'
                      '<path class="bar" d="{}"/></g>', "%s: %s" % (_short(d), shown(metric, v)),
                      "%.1f" % (LEFT + slot * i), TOP, "%.1f" % slot, full, path))
    rows = j(*[t("<tr><td>{}</td><td class=n>{}</td></tr>", d, shown(metric, v)) for d, v in reversed(points)])
    return t('<figure class="chart"><figcaption>{} per day</figcaption><svg viewBox="0 0 {} {}" role="img" '
             'aria-label="{} per day, bar chart">{}{}{}</svg><details><summary>Show as a table</summary>'
             '<table><thead><tr><th>Day</th><th class=n>{}</th></tr></thead><tbody>{}</tbody></table></details>'
             '</figure>', name, W, H, name, _grid(top, lambda v: shown(metric, v)), j(*bars),
             _x_labels(days, slot), name, rows)


def line_chart(points, name):
    """Percent by day. Days without a report are gaps in the data, so the line joins the days that have one."""
    days, slot, full = [p[0] for p in points], (W - LEFT) / float(len(points)), H - TOP - BOTTOM
    known = [(LEFT + slot * (i + .5), TOP + full * (1 - v / 100.0), d, v) for i, (d, v) in enumerate(points)
             if v is not None]
    if not known:
        return Raw("")
    line = "M" + "L".join("%.1f %.1f" % (x, y) for x, y, _, _ in known)
    dots = j(*[t('<g class="mark" data-tip="{}"><rect class="hit" x="{}" y="{}" width="{}" height="{}"/>'
                 '<circle class="dot" cx="{}" cy="{}" r="4"/></g>', "%s: %d%% of checks pass" % (_short(d), v),
                 "%.1f" % (x - max(slot, 8) / 2), TOP, "%.1f" % max(slot, 8), full, "%.1f" % x, "%.1f" % y)
               for x, y, d, v in known])
    rows = j(*[t("<tr><td>{}</td><td class=n>{}%</td></tr>", d, v) for _, _, d, v in reversed(known)])
    return t('<figure class="chart"><figcaption>{}</figcaption><svg viewBox="0 0 {} {}" role="img" '
             'aria-label="{}, line chart">{}<path class="line" d="{}"/>{}{}</svg><details><summary>Show as a table'
             '</summary><table><thead><tr><th>Day</th><th class=n>Checks that pass</th></tr></thead><tbody>{}'
             '</tbody></table></details></figure>', name, W, H, name, _grid(100, lambda v: "%d%%" % v), line, dots,
             _x_labels(days, slot), rows)


def top_list(title, counts, unit, limit=10, empty="Nothing yet.", label=num):
    rows = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    if not rows:
        return t('<section class="card"><h3>{}</h3><p class="muted">{}</p></section>', title, empty)
    top = float(rows[0][1]) or 1
    body = [t('<tr><td class="name">{}</td><td class="meter"><svg viewBox="0 0 100 8" preserveAspectRatio="none" '
              'aria-hidden="true"><rect class="bar" width="{}" height="8"/></svg></td><td class=n>{}</td></tr>',
              k, "%.1f" % max(1, 100 * v / top), label(v)) for k, v in rows]
    more = t('<details><summary>Show {} more</summary><table><tbody>{}</tbody></table></details>',
             len(rows) - limit, j(*body[limit:])) if len(rows) > limit else ""
    return t('<section class="card"><h3>{}</h3><table class="bars"><thead class="sr"><tr><th>Name</th><th></th>'
             '<th>{}</th></tr></thead><tbody>{}</tbody></table>{}</section>', title, unit, j(*body[:limit]), more)


def tile(label, value, note=""):
    return t('<div class="tile"><span>{}</span><strong>{}</strong>{}</div>', label, value,
             t("<small>{}</small>", note) if note else "")


def tiles(*items):
    return t('<div class="tiles">{}</div>', j(*items))


STATUS = {"passed": ("ok", "✓", "Pass"), "failed": ("bad", "✕", "Fix"), "not_counted": ("na", "–", "n/a")}


def status(outcome):
    cls, icon, word = STATUS.get(outcome, STATUS["not_counted"])
    return t('<span class="st {}"><i aria-hidden="true">{}</i>{}</span>', cls, icon, word)


# ------------------------------------------------------------------ filters

RANGES = ((7, "7 days"), (30, "30 days"), (90, "90 days"))


def filters(path, view, days, metric, csv=True):
    def link(label, on, **kw):
        q = dict({"view": view, "days": days, "metric": metric}, **kw)
        return t('<a href="{}?{}"{}>{}</a>', path, urlencode(q), Raw(' aria-current="true"') if on else "", label)
    tabs = j(link("Usage", view == "usage", view="usage"), link("Hygiene", view == "hygiene", view="hygiene"))
    rng = j(*[link(n, d == days, days=d) for d, n in RANGES])
    sel = ""
    if view == "usage":
        sel = t('<form method="get" action="{}" class="pick"><input type="hidden" name="view" value="usage">'
                '<input type="hidden" name="days" value="{}"><label>Chart <select name="metric" data-submit>{}'
                '</select></label><noscript><button>Show</button></noscript></form>', path, days,
                j(*[t('<option value="{}"{}>{}</option>', k, Raw(" selected") if k == metric else "", n)
                    for k, n in an.METRICS]))
    down = t('<a class="csv" href="{}.csv?days={}">Download CSV</a>', path, days) if csv else ""
    return t('<div class="filters"><div class="seg" role="group" aria-label="View">{}</div><div class="seg" '
             'role="group" aria-label="Range">{}</div>{}{}</div>', tabs, rng, sel, down)


# ------------------------------------------------------------------ usage

def usage_tiles(s, people=None):
    out = [tile("Active people", "%d of %d" % people)] if people else [tile("Active days", s["active_days"])]
    out += [tile("Sessions", num(s["sessions"]), "%s open in total" % hours(s["span_s"])),
            tile("Prompts", num(s["prompts"]), "%s Claude turns" % num(s["assistant_turns"])),
            tile("Tokens", num(s["tokens"]), "%s in subagents, without cache" % num(s["subagent_tokens"])),
            tile("Estimated cost", money(s["cost"]), "at API list prices"),
            tile("Lines changed", num(s["lines"]), "+%s / -%s" % (num(s["lines_added"]), num(s["lines_removed"]))),
            tile("Commits", num(s["commits"]), "%s pull requests" % num(s["prs"])),
            tile("Tool calls", num(s["tool_calls"]), "%s subagent calls" % num(s["subagent_calls"]))]
    return tiles(*out)


def models_table(s):
    rows = sorted(s["models"].items(), key=lambda kv: -sum(kv[1]))
    if not rows:
        return top_list("Models", {}, "Tokens")
    body = j(*[t("<tr><td>{}</td>{}<td class=n>{}</td></tr>", m,
                 j(*[t("<td class=n>{}</td>", num(x)) for x in r]),
                 money(cost({m: r})[0]) if not cost({m: r})[1] else "no price") for m, r in rows])
    return t('<section class="card wide"><h3>Models</h3><div class="scroll"><table><thead><tr><th>Model</th>'
             '<th class=n>Input</th><th class=n>Output</th><th class=n>Cache read</th><th class=n>Cache write</th>'
             '<th class=n>Estimate</th></tr></thead><tbody>{}</tbody></table></div><p class="muted">The estimate uses '
             'API list prices read on {} and the 5-minute price for cache writes. It is not a bill: a Claude plan is '
             'not paid per token.</p></section>', body, PRICES_READ)


def projects_table(s):
    rows = sorted(s["projects"].items(), key=lambda kv: (-kv[1]["prompts"], kv[0]))
    if not rows:
        return top_list("Projects", {}, "Prompts")
    body = j(*[t("<tr><td>{}</td><td class=n>{}</td><td class=n>{}</td><td class=n>{}</td><td class=n>{}</td>"
                 "<td class=n>{}</td><td class=n>{}</td></tr>", n, num(p["starts"]), num(p["prompts"]),
                 num(p["lines_added"] + p["lines_removed"]), num(p["commits"]), num(p["prs"]),
                 money(cost(p["models"])[0])) for n, p in rows[:40]])
    return t('<section class="card wide"><h3>Projects</h3><div class="scroll"><table><thead><tr><th>Project</th>'
             '<th class=n>Session starts</th><th class=n>Prompts</th><th class=n>Lines</th><th class=n>Commits</th>'
             '<th class=n>PRs</th><th class=n>Estimate</th></tr></thead><tbody>{}</tbody></table></div></section>',
             body)


def usage_details(s):
    note = ""
    if s["not_counted"]:
        n = sum(s["not_counted"].values())
        note = t('<p class="muted">{} of {} session summaries could not be counted (for example, a very large '
                 'session). Their skills and tools still show.</p>', n, s["summaries"])
    return j(note, t('<div class="grid2">{}{}{}{}{}{}{}{}{}</div>', projects_table(s), models_table(s),
                     top_list("Skills", s["skills"], "Uses"), top_list("Tools", s["tools"], "Calls"),
                     top_list("MCP servers", s["mcp"], "Calls"), top_list("MCP tools", s["mcp_tools"], "Calls"),
                     top_list("Subagents", s["subagents"], "Starts"),
                     top_list("Whose skills", {k.replace("_", " "): v for k, v in s["skill_origin"].items()}, "Uses"),
                     top_list("Permission mode at the end of a session", s["permission_mode"], "Sessions")))


def members_table(rows, metric):
    """rows: [(user, totals)]"""
    body = j(*[t('<tr><td><a href="/person/{}">{}</a>{}</td><td class=n>{}</td><td class=n>{}</td><td class=n>{}</td>'
                 '<td class=n>{}</td><td class=n>{}</td><td class=n>{}</td><td class=n>{}</td><td class=n>{}</td>'
                 '<td>{}</td></tr>', u["id"], u["name"], "" if u["active"] else t(' <span class="tag">off</span>'),
                 s["active_days"], num(s["sessions"]), num(s["prompts"]), num(s["tokens"]), money(s["cost"]),
                 num(s["lines"]), num(s["commits"]), num(s["prs"]), s["last_day"] or "no data yet")
               for u, s in sorted(rows, key=lambda r: (-r[1][metric], r[0]["name"].lower()))])
    return t('<section class="card wide"><h3>People</h3><div class="scroll"><table><thead><tr><th>Name</th>'
             '<th class=n>Active days</th><th class=n>Sessions</th><th class=n>Prompts</th><th class=n>Tokens</th>'
             '<th class=n>Estimate</th><th class=n>Lines</th><th class=n>Commits</th><th class=n>PRs</th>'
             '<th>Last active</th></tr></thead><tbody>{}</tbody></table></div><p class="muted">These counts show how '
             'much someone uses Claude Code. They do not measure how good or how hard the work was.</p></section>',
             body)


# ------------------------------------------------------------------ hygiene

def percent(p, c):
    return "%d%%" % round(100.0 * p / c) if c else "–"


def hygiene_team(rows, trend, per):
    """rows: [(user, person_hygiene)]"""
    known = [(u, x) for u, x in rows if x["counted"]]
    p, c = sum(x["passed"] for _, x in known), sum(x["counted"] for _, x in known)
    head = tiles(tile("Checks that pass", percent(p, c), "newest report of each project"),
                 tile("People who report", "%d of %d" % (len(known), len(rows))),
                 tile("People with something to fix", sum(1 for _, x in known if x["open"])),
                 tile("Fixed on the day it was found", sum(x["fixed"] for _, x in known), "in this range"))
    worst = an.failing([x for _, x in known])
    names = {n: check_info(n) for n, _ in worst}
    fails = t('<section class="card wide"><h3>What fails most</h3>{}</section>', t(
        '<table><thead><tr><th>Check</th><th>Area</th><th class=n>People</th></tr></thead><tbody>{}</tbody></table>',
        j(*[t("<tr><td>{}</td><td>{}</td><td class=n>{}</td></tr>", names[n]["title"], names[n]["area"], k)
            for n, k in worst])) if worst else t('<p class="muted">{}</p>', "No failed checks." if known else
                                                 "No reports yet. Reports arrive after people run the setup prompt."))
    heads = j(*[t('<th class="ck"><abbr title="{}">{}</abbr></th>', check_info(n)["title"], n)
                for n in range(1, CHECK_COUNT + 1)])
    body = j(*[t('<tr><td><a href="/person/{}?view=hygiene">{}</a></td><td class=n>{}</td>{}<td>{}</td></tr>',
                 u["id"], u["name"], percent(x["passed"], x["counted"]),
                 j(*[t('<td class="ck">{}</td>', status(x["checks"].get(str(n)))) if x["counted"] else
                     Raw('<td class="ck"></td>') for n in range(1, CHECK_COUNT + 1)]),
                 when(x["last"]) if x["last"] else "no report yet") for u, x in rows])
    key = j(*[t("<li value={}>{}</li>", n, check_info(n)["short"]) for n in range(1, CHECK_COUNT + 1)])
    grid = t('<section class="card wide"><h3>Every check, by person</h3><div class="scroll"><table class="matrix">'
             '<thead><tr><th>Name</th><th class=n>Pass</th>{}<th>Last report</th></tr></thead><tbody>{}</tbody>'
             '</table></div><details><summary>What the numbers mean</summary><ol>{}</ol></details></section>',
             heads, body, key)
    return j(head, line_chart(trend, "Checks that pass, by day"), fails, grid) if per else j(head, fails)


def hygiene_person(x, trend, own):
    if not x["projects"]:
        text = "No hygiene report yet. "
        return t('<section class="card wide"><p>{}{}</p></section>', text,
                 t('<a href="/setup">Set up this machine</a> to run the checks.') if own else "")
    head = tiles(tile("Checks that pass", percent(x["passed"], x["counted"]), "newest report of each project"),
                 tile("Projects checked", len(x["projects"])), tile("Checks to fix", len(x["open"])),
                 tile("Fixed on the day it was found", x["fixed"], "in this range"),
                 tile("Setup level", x["level"], ("nothing yet", "instructions", "skills", "agents")[x["level"]]))
    todo = ""
    if x["open"]:
        how = ("Open Claude Code in the project. Claude offers these fixes in the first session of the day. To start "
               "now, paste a fix below.") if own else "The fix that Claude offers this person for each check:"
        items = [check_info(n) for n in x["open"]]
        todo = t('<section class="card wide"><h3>To fix</h3><p>{}</p>{}</section>', how, j(*[
            t('<details class="fix"><summary>{} {} <span class="muted">{}</span></summary><p class="copy" '
              'data-copy>{}</p><p class="muted">Why: {}</p></details>', status("failed"), i["title"],
              ", ".join(d["project"] for d in x["projects"]
                        if d["last"]["checks"].get(str(i["n"])) == "failed")[:200], i["fix"], i["source"])
            for i in items]))
    per = j(*[t('<details class="proj"><summary><b>{}</b> {} of {} pass <span class="muted">{}</span></summary>'
                '<table><tbody>{}</tbody></table></details>', d["project"], *an.report_score(d["last"]),
                when(d["last"]["at"]), j(*[t("<tr><td>{}</td><td>{}</td></tr>",
                                              status(d["last"]["checks"].get(str(n))), check_info(n)["title"])
                                           for n in range(1, CHECK_COUNT + 1)])) for d in x["projects"]])
    return j(head, line_chart(trend, "Checks that pass, by day"), todo,
             t('<section class="card wide"><h3>Projects</h3>{}</section>', per))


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
                'hour.</p><pre class="copy" data-copy>{}</pre>', setup_prompt(base, code))
    else:
        box = t('<form method="post" action="/setup">{}<button>Make my setup prompt</button></form>', hidden(csrf))
    has = t("<p>You are connected on {} machine{}. Use a new prompt for another machine, or to update this one.</p>",
            len(machines), "" if len(machines) == 1 else "s") if machines else ""
    return page("Set up", t(
        '<section class="narrow wide2"><h1>Set up your machine</h1><p>One prompt does everything: it runs all {} '
        'hygiene checks, offers the fixes, and turns on the daily check and usage tracking.</p>{}{}'
        '<h2>What it reports</h2><ul><li>Which checks pass or fail, for each project by name.</li><li>The names of '
        'skills, subagents and MCP tools you use, and counts per session: prompts, tool calls, lines, commits, pull '
        'requests and tokens.</li><li>Never your prompts, text, commands, file contents or paths.</li></ul>'
        '<p>You, the managers of your team and the admins can see your numbers, by name.</p>'
        '<h2>Switch it off</h2><p>To stop all reporting from a machine, run:</p>'
        '<pre class="copy" data-copy>touch ~/.claude/usage-tracking/off</pre></section>', CHECK_COUNT, has, box),
        me, csrf, active="/setup")


def account(me, csrf, machines, flash=""):
    rows = j(*[t('<tr><td>{}</td><td>connected {}</td><td><form method="post" action="/account/revoke">{}'
                 '<input type="hidden" name="id" value="{}"><button class="link">Disconnect</button></form></td></tr>',
                 {"Darwin": "Mac"}.get(m["os"], m["os"]), datetime.date.fromtimestamp(m["created"]).isoformat(),
                 hidden(csrf), m["id"]) for m in machines])
    return page("Account", t(
        '<section class="narrow"><h1>{}</h1><p class="muted">{} · {}</p><h2>Machines</h2>{}<h2>Change your password'
        '</h2><form method="post" action="/account/password">{}{}{}<button>Change password</button></form></section>',
        me["name"], me["email"], me["role"], t("<table><tbody>{}</tbody></table>", rows) if machines else
        t('<p>No machine is connected. <a href="/setup">Set one up</a>.</p>'), hidden(csrf),
        field("Current password", "current", "password", "", 'autocomplete="current-password"'),
        field("New password", "password", "password", "", 'minlength="12" autocomplete="new-password"',
              "At least 12 characters. You are signed out everywhere.")), me, csrf, flash)


def people(me, csrf, everyone, teams, flash="", link=None):
    names = {x["id"]: x["name"] for x in teams}
    admin = me["role"] == "admin"
    show = t('<div class="card"><p>{}</p><pre class="copy" data-copy>{}</pre></div>', *link) if link else ""
    team_opts = [("", "No team")] + [(x["id"], x["name"]) for x in teams]
    roles = [("member", "Member"), ("manager", "Manager of the team"), ("admin", "Admin (sees all teams)")]
    invite = t('<section class="card"><h2>Invite someone</h2><form method="post" action="/people/invite">{}{}{}{}'
               '<button>Make an invite link</button></form><p class="muted">You send the link yourself. It works once, '
               'for 7 days.</p></section>', hidden(csrf), field("Name", "name"), field("Work email", "email", "email"),
               j(select("Role", "role", roles), select("Team", "team", team_opts)) if admin else
               t("<p>They join {} as a member.</p>", names.get(me["team"], "your team")))
    team_box = t('<section class="card"><h2>Teams</h2>{}<form method="post" action="/teams/add">{}{}'
                 '<button>Add team</button></form></section>', j(*[
                     t('<form method="post" action="/teams/edit" class="row">{}<input type="hidden" name="id" '
                       'value="{}"><input name="name" value="{}" aria-label="Team name" required>'
                       '<button name="do" value="rename" class="quiet">Rename</button>'
                       '<button name="do" value="delete" class="quiet">Delete</button></form>',
                       hidden(csrf), x["id"], x["name"]) for x in teams]),
                 hidden(csrf), field("New team", "name")) if admin else ""
    rows = []
    for u in everyone:
        edit = ""
        if admin:
            edit = t('<td><details><summary>Edit</summary><form method="post" action="/people/edit">{}'
                     '<input type="hidden" name="id" value="{}">{}{}{}<button>Save</button></form>'
                     '<form method="post" action="/people/reset">{}<input type="hidden" name="id" value="{}">'
                     '<button class="quiet">Make a new-password link</button></form>'
                     '<form method="post" action="/people/erase">{}<input type="hidden" name="id" value="{}">'
                     '<label class="field"><span>To delete this person and all their data, type their email</span>'
                     '<input name="confirm" autocomplete="off" required></label><button class="danger">Delete for good'
                     '</button></form></details></td>', hidden(csrf), u["id"], select("Role", "role", roles, u["role"]),
                     select("Team", "team", team_opts, u["team"]),
                     select("Access", "active", [("1", "On"), ("", "Off")], "1" if u["active"] else ""),
                     hidden(csrf), u["id"], hidden(csrf), u["id"])
        rows.append(t('<tr><td><a href="/person/{}">{}</a><br><span class="muted">{}</span></td><td>{}</td><td>{}</td>'
                      '<td>{}</td>{}</tr>', u["id"], u["name"], u["email"], names.get(u["team"], "–"), u["role"],
                      "on" if u["active"] else "off", edit))
    table = t('<section class="card wide"><h2>People</h2><div class="scroll"><table><thead><tr><th>Name</th>'
              '<th>Team</th><th>Role</th><th>Access</th>{}</tr></thead><tbody>{}</tbody></table></div></section>',
              Raw("<th></th>") if admin else "", j(*rows))
    return page("People", t('<h1>People</h1>{}<div class="grid2">{}{}{}</div>', show, invite, team_box, table),
                me, csrf, flash, "/people")


def teams_table(rows):
    """rows: [(team, people, active, totals, passed, counted)]"""
    body = j(*[t('<tr><td><a href="/team/{}">{}</a></td><td class=n>{} of {}</td><td class=n>{}</td><td class=n>{}</td>'
                 '<td class=n>{}</td><td class=n>{}</td><td class=n>{}</td><td class=n>{}</td></tr>', x["id"],
                 x["name"], a, n, num(s["sessions"]), num(s["prompts"]), num(s["tokens"]), money(s["cost"]),
                 num(s["commits"]), percent(p, c)) for x, n, a, s, p, c in rows])
    return t('<section class="card wide"><h3>Teams</h3><div class="scroll"><table><thead><tr><th>Team</th>'
             '<th class=n>Active people</th><th class=n>Sessions</th><th class=n>Prompts</th><th class=n>Tokens</th>'
             '<th class=n>Estimate</th><th class=n>Commits</th><th class=n>Checks that pass</th></tr></thead><tbody>{}'
             '</tbody></table></div></section>', body)
