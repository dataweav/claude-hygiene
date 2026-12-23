"""Read the day documents and add them up."""
import datetime
from concurrent.futures import ThreadPoolExecutor

from .ingest import PROJECT_SUMS, SUMS
from .pricing import cost
from .vendor import CHECK_COUNT

MAPS = ("skills", "skill_kind", "subagents", "mcp", "mcp_tools", "tools", "mode_turns", "starts",
        "not_counted")
METRICS = (("sessions", "Sessions"), ("prompts", "Prompts"), ("tokens", "Tokens"), ("cost", "Estimated cost"),
           ("lines", "Lines changed"), ("commits", "Commits"), ("tool_calls", "Tool calls"))


def date_range(days, today=None):
    # One day ahead of UTC: for part of the day, people east of Greenwich are already on tomorrow's date.
    end = today or (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=14)).date()
    return [(end - datetime.timedelta(days=i)).isoformat() for i in range(days, -1, -1)]


def _add_models(into, models):
    for m, row in models.items():
        t = into.setdefault(m, [0, 0, 0, 0])
        for i in range(4):
            t[i] += row[i]


def finish(t):
    """Fill the numbers that follow from the others."""
    t["tokens"] = sum(sum(r) for r in t["models"].values())
    t["cost"], t["unpriced"] = cost(t["models"])
    t["lines"] = t["lines_added"] + t["lines_removed"]
    return t


def empty():
    t = {k: 0 for k in SUMS}
    t.update({m: {} for m in MAPS})
    t.update({"sessions": 0, "summaries": 0, "active_days": 0, "models": {}, "projects": {}, "skills_installed": 0,
              "last_day": "", "last_at": "", "people": {m: {} for m in MAPS}})
    return t


def _kinds_missing(d):
    """Skill uses stored before the kind of each skill was: a plugin skill has a colon in its name."""
    left = dict(d.get("skills", {}))
    for k, n in d.get("skill_kind", {}).items():
        name = k.partition(" ")[2] if " " in k else k
        left[name] = left.get(name, 0) - n
    return {("third_party " if ":" in k else "unknown ") + k: n for k, n in left.items() if n > 0}


def skill_rows(t, company=()):
    """[(skill, kind, uses, people)], most used first. company: plugin or skill names that the admin listed."""
    out, company = {}, set(company)
    for k, n in t["skill_kind"].items():
        kind, _, name = k.partition(" ")
        if not name:
            kind, name = "unknown", k  # "other", when a day has too many different names
        if name in company or name.split(":", 1)[0] in company:
            kind = "company"
        out[name, kind] = out.get((name, kind), 0) + n
    return sorted(((name, kind, n, t["people"]["skills"].get(name, 1)) for (name, kind), n in out.items()),
                  key=lambda r: (-r[2], r[0]))


def kind_totals(rows):
    out = {}
    for _, kind, n, _ in rows:
        out[kind] = out.get(kind, 0) + n
    return out


def periods(days, today=None):
    """(the chosen days, the same number of days before them)"""
    both = date_range(2 * days + 1, today)
    return both[days + 1:], both[:days + 1]


def total(docs):
    """Add up [(day, document)] of one person. A session that runs over midnight counts once."""
    t, sessions = empty(), set()
    for day, d in docs:
        sessions.update(d.get("sessions", []))
        for k in SUMS:
            t[k] += d.get(k, 0)
        for m in MAPS:
            for k, n in d.get(m, {}).items():
                t[m][k] = t[m].get(k, 0) + n
        for k, n in _kinds_missing(d).items():
            t["skill_kind"][k] = t["skill_kind"].get(k, 0) + n
        t["last_at"] = max(t["last_at"], d.get("last_at", ""))
        _add_models(t["models"], d.get("models", {}))
        for name, p in d.get("projects", {}).items():
            q = t["projects"].setdefault(name, dict({k: 0 for k in PROJECT_SUMS}, starts=0, models={}))
            for k in PROJECT_SUMS + ("starts",):
                q[k] += p.get(k, 0)
            _add_models(q["models"], p.get("models", {}))
        t["summaries"] += d.get("summaries", 0)
        t["skills_installed"] = d.get("skills_installed", t["skills_installed"])
        t["active_days"] += 1
        t["last_day"] = max(t["last_day"], day)
    t["sessions"] = len(sessions)
    return finish(t)


def merge(totals):
    """Add up the totals of several people."""
    out = empty()
    for t in totals:
        for k in SUMS + ("sessions", "summaries", "active_days"):
            out[k] += t[k]
        for m in MAPS:
            for k, n in t[m].items():
                out[m][k] = out[m].get(k, 0) + n
                out["people"][m][k] = out["people"][m].get(k, 0) + 1
        _add_models(out["models"], t["models"])
        for name, p in t["projects"].items():
            q = out["projects"].setdefault(name, dict({k: 0 for k in PROJECT_SUMS}, starts=0, models={}))
            for k in PROJECT_SUMS + ("starts",):
                q[k] += p[k]
            _add_models(q["models"], p["models"])
        out["last_day"] = max(out["last_day"], t["last_day"])
        out["last_at"] = max(out["last_at"], t["last_at"])
    return finish(out)


def load_days(store, uid, days):
    return [(i.sk, i) for i in store.query("DAY#" + uid, days[0], days[-1])]


def load_many(store, uids, days):
    """{uid: (usage docs, hygiene docs)}"""
    def one(uid):
        return uid, (load_days(store, uid, days), store.query("HYG#" + uid))
    with ThreadPoolExecutor(max_workers=8) as ex:
        return dict(ex.map(one, uids))


def series(people_docs, days, metric):
    """[(day, value)] over all people."""
    by = {d: [] for d in days}
    for docs in people_docs:
        for day, d in docs:
            if day in by:
                by[day].append(total([(day, d)])[metric])
    return [(d, sum(v)) for d, v in by.items()]


# ------------------------------------------------------------------ hygiene

def report_score(r):
    v = list(r["checks"].values())
    return v.count("passed"), v.count("passed") + v.count("failed")


def newest_reports(docs):
    """The newest report of each project, most recent first."""
    out = {}
    for d in docs:  # oldest first
        out[d["project"]] = d
    return sorted(out.values(), key=lambda d: d["last"]["at"], reverse=True)


def person_hygiene(docs):
    """One person over the newest report of each project. A check is failed if it fails in any project."""
    newest = newest_reports(docs)
    checks, passed, counted = {}, 0, 0
    for d in newest:
        p, c = report_score(d["last"])
        passed, counted = passed + p, counted + c
        for n, o in d["last"]["checks"].items():
            if o == "failed" or n not in checks or (o == "passed" and checks[n] == "not_counted"):
                checks[n] = o
    fixed = sum(1 for d in docs for n, o in d["last"]["checks"].items()
                if o == "passed" and d["first"]["checks"].get(n) == "failed")
    return {"projects": newest, "checks": checks, "passed": passed, "counted": counted, "fixed": fixed,
            "open": sorted((int(n) for n, o in checks.items() if o == "failed")),
            "last": max((d["last"]["at"] for d in newest), default=""),
            "level": max((d["last"]["level"] for d in newest), default=0)}


def hygiene_trend(docs_lists, days):
    """[(day, percent or None)]: checks passed out of checks counted, over the last report of each project and day."""
    by = {d: [0, 0] for d in days}
    for docs in docs_lists:
        for d in docs:
            if d["day"] in by:
                p, c = report_score(d["last"])
                by[d["day"]][0] += p
                by[d["day"]][1] += c
    return [(d, round(100.0 * p / c) if c else None) for d, (p, c) in by.items()]


def failing(people):
    """[(check number, people who fail it)] over {uid: person_hygiene}, most people first."""
    rows = [(n, sum(1 for h in people if h["checks"].get(str(n)) == "failed")) for n in range(1, CHECK_COUNT + 1)]
    return sorted((r for r in rows if r[1]), key=lambda r: (-r[1], r[0]))
