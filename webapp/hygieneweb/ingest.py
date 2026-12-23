"""What the machines send. Everything is checked against a strict schema and added to one document per person and day.

The day document also holds the ids of the events in it, so an event that arrives twice is counted once, and the
count and the id are written in the same step."""
import datetime
import re

from .store import update
from .vendor import CHECK_COUNT, common, schema

MAX_EVENTS = 200
MAX_KEYS = 300        # different names per map and day; the rest becomes "other"
KEEP_DAYS = 400
ID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
DAY_RE = re.compile(r"\d{4}-\d\d-\d\d")
SUMS = ("prompts", "assistant_turns", "tool_calls", "subagent_calls", "plan_mode_uses", "lines_added",
        "lines_removed", "commits", "prs", "span_s", "subagent_tokens")
PROJECT_SUMS = ("prompts", "tool_calls", "lines_added", "lines_removed", "commits", "prs", "span_s")
EVENTS = tuple(common.ALLOWED_PROPS)
SKILL_KINDS = ("company", "third_party", "personal", "unknown")
OUTCOMES = ("passed", "failed", "not_counted")


def _ttl(day):
    d = datetime.date.fromisoformat(day) + datetime.timedelta(days=KEEP_DAYS)
    return int(datetime.datetime(d.year, d.month, d.day, tzinfo=datetime.timezone.utc).timestamp())


def _day(raw, now=None):
    """The person's own day for the event: within a day of its UTC time, at most 30 days old, never the future."""
    ms = common.ts_ms(raw.get("timestamp"))
    if ms is None:
        return None
    now = now or datetime.datetime.now(datetime.timezone.utc)
    utc = datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc)
    if not now - datetime.timedelta(days=30) <= utc <= now + datetime.timedelta(minutes=10):
        return None
    day = raw.get("day")
    try:
        if isinstance(day, str) and DAY_RE.fullmatch(day) and \
                abs((datetime.date.fromisoformat(day) - utc.date()).days) <= 1:
            return day
    except ValueError:
        pass
    return utc.date().isoformat()


def _name(v):
    return v if isinstance(v, str) and common.NAME_RE.fullmatch(v) else "invalid"


def _bump(d, key, n=1):
    if key not in d and len(d) >= MAX_KEYS:
        key = "other"
    d[key] = d.get(key, 0) + n


def _project(doc, p):
    ps = doc.setdefault("projects", {})
    name = _name(p.get("project"))
    if name not in ps and len(ps) >= MAX_KEYS:
        name = "other"
    return ps.setdefault(name, {})


def _models(into, models):
    for m in models:
        row = into.setdefault(m["model"], [0, 0, 0, 0])
        for i, k in enumerate(schema.MODEL_KEYS[1:]):
            row[i] += m[k]


def apply_event(doc, name, p):
    """Add one checked event to a day document."""
    sid = _name(p.get("session_id"))[:36]
    ses = doc.setdefault("sessions", [])
    if sid != "invalid" and sid not in ses and len(ses) < 2000:
        ses.append(sid)
    if name == "skill_used":
        _bump(doc.setdefault("skills", {}), _name(p.get("skill")))
        kind = p.get("skill_origin") if p.get("skill_origin") in SKILL_KINDS else "unknown"
        _bump(doc.setdefault("skill_kind", {}), "%s %s" % (kind, _name(p.get("skill"))))
    elif name == "subagent_used":
        _bump(doc.setdefault("subagents", {}), _name(p.get("subagent")))
    elif name == "mcp_tool_used":
        _bump(doc.setdefault("mcp", {}), _name(p.get("mcp_server")))
        _bump(doc.setdefault("mcp_tools", {}), "%s: %s" % (_name(p.get("mcp_server")), _name(p.get("mcp_tool"))))
    elif name == "skills_loaded":
        n = p.get("skill_count")
        if isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 1000:
            doc["skills_installed"] = n
    elif name == "session_started":
        _bump(doc.setdefault("starts", {}), _name(p.get("source")))
        pr = _project(doc, p)
        pr["starts"] = pr.get("starts", 0) + 1
    elif name == "session_summary":
        doc["summaries"] = doc.get("summaries", 0) + 1
        if not p["parse_ok"]:
            _bump(doc.setdefault("not_counted", {}), p["parse_error"])
            return
        for k in SUMS:
            doc[k] = doc.get(k, 0) + p[k]
        for t, n in p["tools"].items():
            _bump(doc.setdefault("tools", {}), t, n)
        # Weighted by turns: a long session sends several summaries, so counting them would count it again and again.
        _bump(doc.setdefault("mode_turns", {}), p["permission_mode"], p["assistant_turns"])
        _models(doc.setdefault("models", {}), p["models"])
        pr = _project(doc, p)
        for k in PROJECT_SUMS:
            pr[k] = pr.get(k, 0) + p[k]
        _models(pr.setdefault("models", {}), p["models"])


def _clean_event(raw):
    """(day, id, name, properties, time) or None."""
    if not isinstance(raw, dict) or raw.get("event") not in EVENTS or not isinstance(raw.get("properties"), dict):
        return None
    p, day = raw["properties"], _day(raw)
    eid = p.get("event_id")
    if day is None or not isinstance(eid, str) or not ID_RE.fullmatch(eid):
        return None
    if raw["event"] == "session_summary" and not schema.validate_summary(p):
        return None
    return day, eid.replace("-", "")[:16], raw["event"], p, raw["timestamp"]


def _clean_hygiene(raw):
    if not isinstance(raw, dict) or raw.get("kind") not in ("setup", "daily", "recheck"):
        return None
    day, rid, checks = _day(raw), raw.get("report_id"), raw.get("checks")
    if day is None or not isinstance(rid, str) or not ID_RE.fullmatch(rid) or not isinstance(checks, list):
        return None
    if not 1 <= len(checks) <= CHECK_COUNT:
        return None
    out = {}
    for c in checks:
        if not isinstance(c, dict) or not isinstance(c.get("n"), int) or isinstance(c.get("n"), bool) or \
                not 1 <= c["n"] <= CHECK_COUNT or c.get("outcome") not in OUTCOMES:
            return None
        out[str(c["n"])] = c["outcome"]
    level = raw.get("level")
    level = level if isinstance(level, int) and not isinstance(level, bool) and 0 <= level <= 3 else 0
    return day, {"id": rid, "at": raw["timestamp"], "kind": raw["kind"], "project": _name(raw.get("project")),
                 "level": level, "checks": out}


def _add_report(store, uid, day, r):
    """One document per person, project and day: the first report of the day and the newest one."""
    def change(d):
        small = {k: r[k] for k in ("id", "at", "kind", "level", "checks")}
        if r["id"] in d.get("ids", []):
            return False
        d["ids"] = (d.get("ids", []) + [r["id"]])[-50:]
        d["project"], d["day"] = r["project"], day
        ms = common.ts_ms(r["at"])
        if "first" not in d or ms < common.ts_ms(d["first"]["at"]):
            d["first"] = small
        if "last" not in d or ms >= common.ts_ms(d["last"]["at"]):
            d["last"] = small
    update(store, "HYG#" + uid, "%s#%s" % (day, r["project"]), change, ttl=_ttl(day))


def ingest(store, uid, body):
    """Returns {"accepted": n, "refused": n}. Raises ValueError when the request itself has the wrong shape."""
    events, reports = body.get("events", []), body.get("hygiene", [])
    if not isinstance(events, list) or not isinstance(reports, list) or len(events) + len(reports) > MAX_EVENTS:
        raise ValueError("wrong shape")
    days, good = {}, 0
    for raw in events:
        c = _clean_event(raw)
        if c:
            good += 1
            days.setdefault(c[0], []).append(c[1:])
    for day, items in days.items():
        def change(doc, items=items):
            ids = doc.setdefault("ids", [])
            seen, new = set(ids), False
            for eid, name, p, at in items:
                if eid in seen or len(ids) >= 12000:
                    continue
                seen.add(eid)
                ids.append(eid)
                apply_event(doc, name, p)
                if common.ts_ms(at) > (common.ts_ms(doc.get("last_at")) or 0):
                    doc["last_at"] = at
                new = True
            return new
        update(store, "DAY#" + uid, day, change, ttl=_ttl(day))
    for raw in reports:
        c = _clean_hygiene(raw)
        if c:
            good += 1
            _add_report(store, uid, *c)
    return {"accepted": good, "refused": len(events) + len(reports) - good}
