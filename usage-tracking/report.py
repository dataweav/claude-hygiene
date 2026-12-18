#!/usr/bin/env python3
"""Weekly usage report for the owner, and a personal view with --me. Python 3.9+, standard library only.

Reads PostHog events from a file (or fetches them with --posthog) and prints: what to do this week,
a per-person skill pivot, and a skills table. Names and counts only. Reads Claude's own numbers from a file. See REPORT.md.

  python3 usage-tracking/report.py --events events.jsonl
  python3 usage-tracking/report.py --posthog --project-id 12345 --out week.md
"""
import argparse
import collections
import csv
import hashlib
import io
import json
import os
import re
import shlex
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

MAX_COLUMNS = 12
TOP_N = 3
MAX_TABLE_ROWS = 30
SHARE_MIN_USES = 5
LOADED_MIN_PEOPLE = 2
FETCH_LIMIT = 100000
LOADED_LOOKBACK_DAYS = 30
ORIGINS = ("personal", "company", "third_party", "unknown")
TEAM_RE = re.compile(r"^[A-Za-z0-9_.:@/-]{1,100}$")
SKILL_RE = TEAM_RE
PERSON_RE = re.compile(r"^[A-Za-z0-9_.+@-]{1,200}$")
LOOPBACK = ("localhost", "127.0.0.1", "::1")
TS_RE = re.compile(r"^(\d{4})-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d)(?::(\d\d))?(?:\.\d+)?)?\s*(Z|[+-]\d\d:?\d\d)?$")

# Column order of the PostHog query and of rows read from an exported query result.
COLUMNS = ("event", "distinct_id", "timestamp", "skill", "skill_origin", "skill_names", "skills", "team", "event_id")


def plural(n, one, many=None):
    """'1 event', '2 events'."""
    return "%d %s" % (n, one if n == 1 else (many or one + "s"))


def host_allowed(host):
    """https for any host; http only for localhost, 127.0.0.1 or ::1 (the same rule as the plugin's send.py)."""
    try:
        u = urllib.parse.urlparse(host)
        name = u.hostname
    except ValueError:
        return False
    return bool(name) and (u.scheme == "https" or (u.scheme == "http" and name in LOOPBACK))


def _csv_cell(v):
    """Stop a spreadsheet from running a cell as a formula."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v


# ---------------------------------------------------------------- reading events

def parse_ts(v):
    """ISO text to an aware UTC datetime, or None. Naive times count as UTC."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        try:
            return datetime.fromtimestamp(v / 1000.0 if v > 1e11 else v, timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    m = TS_RE.match(v.strip()) if isinstance(v, str) else None
    if not m:
        return None
    y, mo, d, h, mi, s, tz = m.groups()
    try:
        t = datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0), int(s or 0), tzinfo=timezone.utc)
    except ValueError:
        return None
    if tz and tz != "Z":
        sign = -1 if tz[0] == "-" else 1
        digits = tz[1:].replace(":", "")
        t -= sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
    return t


def _maybe_json(v):
    if isinstance(v, str) and v[:1] in "[{":
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def _row_to_event(columns, row):
    rec = dict(zip(columns, row))
    props = {}
    for k in COLUMNS[3:]:
        if rec.get(k) not in (None, ""):
            props[k] = rec[k]
    return {"event": rec.get("event"), "distinct_id": rec.get("distinct_id"),
            "timestamp": rec.get("timestamp"), "properties": props}


def _unwrap(data):
    """Find the list of events in a parsed JSON value."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        cols, res = data.get("columns"), data.get("results")
        if isinstance(cols, list) and isinstance(res, list) and all(isinstance(r, list) for r in res):
            return [_row_to_event(cols, r) for r in res]
        for k in ("results", "events", "data"):
            if isinstance(data.get(k), list):
                return data[k]
        if "event" in data:
            return [data]
    return []


def _names_ok(props):
    """True when every skill name and the team in an event pass the strict patterns. Names are untrusted:
    the PostHog project key is public, so anyone can post events."""
    team = props.get("team")
    if team not in (None, "") and not (isinstance(team, str) and TEAM_RE.match(team)):
        return False
    one = props.get("skill")
    if one not in (None, "") and not (isinstance(one, str) and SKILL_RE.match(one)):
        return False
    for key in ("skill_names", "skills"):
        lst = _maybe_json(props.get(key))
        if lst in (None, ""):
            continue
        if not isinstance(lst, list):
            return False
        for item in lst:
            n = item.get("name") if isinstance(item, dict) and key == "skills" else item
            if not (isinstance(n, str) and SKILL_RE.match(n)):
                return False
    return True


def normalise(raw):
    """Keep only events with a safe name, person and a time. Returns (events, skipped_count)."""
    out, skipped = [], 0
    for e in raw:
        if not isinstance(e, dict):
            skipped += 1
            continue
        props = _maybe_json(e.get("properties"))
        props = props if isinstance(props, dict) else {}
        # a flat row (from a query export) may carry the properties at the top level
        for k in COLUMNS[3:]:
            if k not in props and e.get(k) not in (None, ""):
                props[k] = e[k]
        name, who, ts = e.get("event"), e.get("distinct_id"), parse_ts(e.get("timestamp"))
        if not isinstance(name, str) or not isinstance(who, str) or ts is None:
            skipped += 1
            continue
        if not PERSON_RE.match(who) or not _names_ok(props):
            skipped += 1
            continue
        if props.get("skill_origin") not in (None, "") and props["skill_origin"] not in ORIGINS:
            props["skill_origin"] = "unknown"
        out.append({"event": name, "who": who, "ts": ts, "props": props})
    return out, skipped


def read_events(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    try:
        return normalise(_unwrap(json.loads(text)))
    except ValueError:
        pass
    raw, bad = [], 0
    for line in text.splitlines():
        if line.strip():
            try:
                raw += _unwrap(json.loads(line))
            except ValueError:
                bad += 1
    events, skipped = normalise(raw)
    return events, skipped + bad


# ---------------------------------------------------------------- PostHog fetch

def build_query(days, team=""):
    if team and not TEAM_RE.match(team):
        raise ValueError("--team may only contain letters, digits and _ . : @ / -")
    days, look = int(days), max(int(days), LOADED_LOOKBACK_DAYS)
    where_team = " AND properties.team = '%s'" % team if team else ""
    return (
        "SELECT event, distinct_id, timestamp, properties.skill, properties.skill_origin, "
        "properties.skill_names, properties.skills, properties.team, properties.event_id "
        "FROM events WHERE ((event IN ('skill_used', 'session_started') AND timestamp >= now() - INTERVAL %d DAY) "
        "OR (event = 'skills_loaded' AND timestamp >= now() - INTERVAL %d DAY))%s "
        "ORDER BY timestamp LIMIT %d" % (days, look, where_team, FETCH_LIMIT))


def post_query(host, project_id, api_key, query, timeout=60):
    """The only network call. POSTs one HogQL query and returns the parsed JSON answer. Never prints the key."""
    url = "%s/api/projects/%s/query/" % (host.rstrip("/"), project_id)
    body = json.dumps({"query": {"kind": "HogQLQuery", "query": query}}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": "Bearer " + api_key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_posthog(host, project_id, api_key, days, team="", post=None):
    """Returns (events, skipped). `post` is a stand-in for post_query in tests."""
    if not host_allowed(host):
        raise ValueError("--host must be an https:// address (http only for localhost)")
    if not re.match(r"^\d+$", str(project_id)):
        raise ValueError("--project-id must be a number")
    res = (post or post_query)(host, project_id, api_key, build_query(days, team))
    rows = _unwrap(res) if isinstance(res, dict) else []
    events, skipped = normalise(rows)
    if len(rows) >= FETCH_LIMIT:
        sys.stderr.write("report: PostHog returned the maximum of %d rows; the report may be incomplete. "
                         "Try a smaller --days.\n" % FETCH_LIMIT)
    return events, skipped


# ---------------------------------------------------------------- Claude's own numbers (file input only)

HASH_RE = re.compile(r"^[0-9a-f]{32}$")
ACADEMY = {
    "accept": ("The 4 Ds of AI Fluency - Behavioral Indicators", "5 min",
               "https://academy.claude.com/tutorials/the-4-ds-of-ai-fluency-behavioral-indicators"),
    "first_skill": ("Creating your first skill", "4 min", "https://academy.claude.com/tutorials/creating-your-first-skill"),
    "explore": ("Explore what Claude can do for you", "15 min",
                "https://academy.claude.com/use-cases/explore-what-claude-can-do-for-you"),
    "skills": ("Teach Claude your way of working using skills", "10 min",
               "https://academy.claude.com/tutorials/teach-claude-your-way-of-working-using-skills"),
}
COSTS_URL = "https://code.claude.com/docs/en/costs"
KIND_ORDER = ("accept", "cost", "dropped", "nouse", "shared", "loaded", "personal")
PRIVATE = ("personal", "unknown")  # origins whose names only their own person may see
COST_PER_DAY_LIMIT = 30.0
DROP_MIN_BEFORE = 4
OWNER_NOTE = ("From Anthropic's docs, not checked by us: the Analytics API field names (cost amount in cents; "
              "api_actor records without an email are skipped), the $30 per active day figure, and whether the "
              "Analytics API is on your plan.")


def _count(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else 0.0


def _analytics_records(data):
    """Records in a parsed JSON value: a page {"data": [...]}, a list of records, a list of pages, or one record."""
    if not isinstance(data, list):
        if isinstance(data, dict) and isinstance(data.get("data"), list):
            return list(data["data"])
        return [data] if isinstance(data, dict) and "actor" in data else []
    out = []
    for x in data:  # a list of records, or a list of pages
        if isinstance(x, dict) and isinstance(x.get("data"), list):
            out += x["data"]
        else:
            out.append(x)  # an unreadable item is kept so it is counted as skipped
    return out


def read_analytics(path):
    """Returns (records, skipped). One record per readable line: {email, date, sessions, acc, rej, cents}.
    Field names follow Anthropic's docs and are unchecked against a live answer, so every access is defensive.
    api_actor records (API keys, no person) and records without a usable email are skipped."""
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    bad_lines = 0
    try:
        recs = _analytics_records(json.loads(text))
    except ValueError:
        recs, lines = [], [x for x in text.splitlines() if x.strip()]
        for line in lines:
            try:
                recs += _analytics_records(json.loads(line))
            except ValueError:
                bad_lines += 1
        if lines and bad_lines == len(lines):
            raise ValueError("%s is not JSON" % path)
    out, skipped = [], bad_lines
    for r in recs:
        actor = r.get("actor") if isinstance(r, dict) else None
        email = actor.get("email_address") if isinstance(actor, dict) else None
        actions, core, models = ((r.get(k) if isinstance(r, dict) else None)
                                 for k in ("tool_actions", "core_metrics", "model_breakdown"))
        if (not isinstance(email, str) or "@" not in email or not PERSON_RE.match(email.strip().lower())
                or actor.get("type") == "api_actor"
                or not (isinstance(actions, dict) or isinstance(core, dict) or isinstance(models, list))):
            skipped += 1
            continue
        acc = rej = 0
        for tool in actions.values() if isinstance(actions, dict) else ():
            if isinstance(tool, dict):
                acc += _count(tool.get("accepted"))
                rej += _count(tool.get("rejected"))
        cents = 0.0
        for m in models if isinstance(models, list) else ():
            cost = m.get("estimated_cost") if isinstance(m, dict) else None
            cents += _num(cost.get("amount")) if isinstance(cost, dict) else 0.0
        ts = parse_ts(r.get("date"))
        out.append({"email": email.strip().lower(), "date": ts.date() if ts else None,
                    "sessions": _count(core.get("num_sessions")) if isinstance(core, dict) else 0,
                    "acc": acc, "rej": rej, "cents": cents})
    return out, skipped


def read_accept_rates(path):
    """Old name, kept. Returns ({email: (accepted, rejected)}, skipped_records)."""
    recs, skipped = read_analytics(path)
    totals = {}
    for r in recs:
        a, b = totals.get(r["email"], (0, 0))
        totals[r["email"]] = (a + r["acc"], b + r["rej"])
    return totals, skipped


def _agg(recs, lo, hi, undated):
    """Sum records dated after day `lo` and up to day `hi` (dates). Undated records count when `undated`."""
    out = {}
    for r in recs:
        d = r["date"]
        if (d is None and not undated) or (d is not None and not (lo < d <= hi)):
            continue
        t = out.setdefault(r["email"], {"sessions": 0, "acc": 0, "rej": 0, "cents": 0.0, "dates": set()})
        t["sessions"] += r["sessions"]
        t["acc"] += r["acc"]
        t["rej"] += r["rej"]
        t["cents"] += r["cents"]
        if d is not None and (r["sessions"] > 0 or r["cents"] > 0):
            t["dates"].add(d)
    return out


def email_hash(email):
    """The id the plugin sends in hashed_email mode (see plugins/usage-tracking/scripts/identity.py)."""
    return hashlib.sha256(("claude-usage-v1:" + email).encode("utf-8")).hexdigest()[:32]


# ---------------------------------------------------------------- analysis

def analyse(events, days=7, team="", end=None, accept=None, accept_threshold=0.98, accept_min=20,
            analytics=None, view="owner", me="", labels=None, _inner=False):
    end = end or datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    me = (me or "").strip().lower()
    recs = list(analytics or [])
    for who, (acc, rej) in sorted((accept or {}).items()):  # the old {email: (accepted, rejected)} shape
        recs.append({"email": who, "date": None, "sessions": 0, "acc": acc, "rej": rej, "cents": 0.0})
    emails = {r["email"] for r in recs} | ({me} if me else set())
    hashed = {email_hash(e): e for e in emails}
    mapped = []
    for e in events:  # a hashed id that matches a known email becomes that email; nothing else changes
        w = e["who"]
        nw = w.lower() if w.lower() in emails else hashed.get(w, w)
        mapped.append(e if nw == w else dict(e, who=nw))
    if labels is None:
        unknown = sorted({e["who"] for e in mapped if HASH_RE.match(e["who"]) and e["who"] not in emails})
        labels = {h: "person %d (hashed id)" % (i + 1) for i, h in enumerate(unknown)}
    events = [e for e in mapped if e["ts"] <= end and (not team or e["props"].get("team") == team)]
    seen, uniq = set(), []
    for e in events:  # the same event can arrive twice (file plus export)
        eid = e["props"].get("event_id")
        if isinstance(eid, str) and eid:
            if eid in seen:
                continue
            seen.add(eid)
        uniq.append(e)
    win = [e for e in uniq if e["ts"] > start]
    active = sorted({e["who"] for e in win})
    uses = collections.defaultdict(lambda: collections.Counter())  # skill -> person -> count
    origins = collections.defaultdict(collections.Counter)
    look_start = end - timedelta(days=max(days, LOADED_LOOKBACK_DAYS))
    loaded_all = {}  # person -> {skill: origin}, the union of every skills_loaded event in the lookback
    for e in uniq:  # each event lists the project skills of one repo, so the latest one alone is not enough
        if e["event"] == "skills_loaded" and e["ts"] > look_start:
            mine = loaded_all.setdefault(e["who"], {})
            for name, o in _loaded_skills(e["props"]).items():
                if mine.get(name, "unknown") == "unknown":
                    mine[name] = o
    for e in win:
        p = e["props"]
        if e["event"] == "skill_used" and isinstance(p.get("skill"), str) and p["skill"]:
            uses[p["skill"]][e["who"]] += 1
            if p.get("skill_origin") in ORIGINS:
                origins[p["skill"]][p["skill_origin"]] += 1
    loaded = collections.defaultdict(set)  # skill -> people
    for who, sk in loaded_all.items():
        for name, origin in sk.items():
            loaded[name].add(who)
            if origin in ORIGINS:
                origins[name][origin] += 1
    names = set(uses) | set(loaded)
    origin = {n: _pick_origin(origins.get(n)) for n in names}
    total = {n: sum(uses[n].values()) if n in uses else 0 for n in names}
    order = sorted(names, key=lambda n: (-total[n], -len(loaded.get(n, ())), n))
    team_people = {e["who"] for e in uniq}
    cur = _agg(recs, start.date(), end.date(), not _inner)
    before = _agg(recs, (start - timedelta(days=days)).date(), start.date(), False)
    if team:  # with --team only people seen in that team's events
        cur = {k: v for k, v in cur.items() if k in team_people}
        before = {k: v for k, v in before.items() if k in team_people}
    a = {"start": start, "end": end, "days": days, "active": active, "uses": uses, "origin": origin,
         "total": total, "order": order, "loaded": loaded, "have_loaded": bool(loaded_all), "notes": [],
         "cur": cur, "before": before, "labels": labels, "view": view, "me": me, "have_analytics": bool(recs),
         "session_people": sorted({e["who"] for e in win if e["event"] == "session_started"}),
         "cfg": (accept_threshold, accept_min), "prev": None, "n_people": 0}
    a["n_people"] = len(set(active) | {p for p, r in cur.items() if r["sessions"] > 0})
    if recs and team and not team_people & {r["email"] for r in recs}:
        a["notes"].append("The Claude analytics file is keyed by email and the events are not (identity mode hashed_email), "
                          "so the numbers from that file could not be worked out with --team.")
    if me and not (me in team_people or me in cur or me in before):
        a["notes"].append("Nothing was found for %s in these files. Check the spelling of the address. If the "
                          "events were sent with hashed_email, the address must be the one given at install." % me)
    if not _inner and any(r["date"] is None for r in (analytics or ())):
        a["notes"].append("Some Claude analytics records have no date. They were counted in this week only, never "
                          "in last week.")
    a["signals"] = signals(a, view, me, with_drop=True)
    a["flags"] = [s["what"] for s in a["signals"]]
    a["top"] = top_signals(a["signals"])
    if not _inner:
        pstart = start - timedelta(days=days)
        has = any(pstart < e["ts"] <= start for e in uniq) or bool(before)
        if has:
            a["prev"] = analyse(events=mapped, days=days, team=team, end=start, accept=accept,
                                accept_threshold=accept_threshold, accept_min=accept_min, analytics=analytics,
                                view=view, me=me, labels=labels, _inner=True)
        a["closure"] = closure_lines(a)
    return a


def _loaded_skills(p):
    out = {}
    skills = _maybe_json(p.get("skills"))
    for s in skills if isinstance(skills, list) else []:
        if isinstance(s, dict) and isinstance(s.get("name"), str):
            out[s["name"]] = s.get("skill_origin") if s.get("skill_origin") in ORIGINS else "unknown"
    names = _maybe_json(p.get("skill_names"))
    for n in names if isinstance(names, list) else []:
        if isinstance(n, str):
            out.setdefault(n, "unknown")
    return out


def _pick_origin(counter):
    """Most common origin that is not 'unknown'; 'unknown' when nothing better was seen."""
    if counter:
        known = [(c, o) for o, c in counter.items() if o != "unknown"]
        if known:
            return max(known, key=lambda t: (t[0], -ORIGINS.index(t[1])))[1]
    return "unknown"


# ---------------------------------------------------------------- signals

def _sig(kind, who, skill, count, label, what, to, message, lesson=None, pointer=None, helper=None):
    return {"kind": kind, "key": (kind, who, skill), "count": count, "label": label, "what": what, "to": to,
            "message": message, "lesson": ACADEMY[lesson] if lesson else None, "pointer": pointer, "helper": helper}


def signals(a, view="owner", me="", with_drop=True):
    """Every signal for one view, most useful first inside each kind. `view` is 'owner' or 'me'. In the owner view
    personal skills are never named, and the count-only signals say how many people, not who."""
    owner = view != "me"
    nm = lambda p: a["labels"].get(p, p)
    mine = lambda p: owner or p == me
    uses, origin, active = a["uses"], a["origin"], a["active"]
    thr, min_dec = a["cfg"]
    out = []
    for who, r in sorted(a["cur"].items()):
        n = r["acc"] + r["rej"]
        if mine(who) and n > 0 and n >= min_dec and r["acc"] / n >= thr:
            pct = int(100.0 * r["acc"] / n + 0.5)
            tail = "(%d of %s)" % (r["acc"], plural(n, "decision"))
            if owner:
                out.append(_sig("accept", who, None, n, "%s accepts almost every edit" % nm(who),
                    "%s accepts %d%% of Claude's edits %s. Auto-accept modes also give this result, so check with "
                    "them first." % (nm(who), pct, tail), nm(who),
                    "Hi, a small idea: read Claude's changes before you accept them, because that is where mistakes "
                    "get caught. If you use auto-accept on purpose, ignore this. Here is a short lesson on checking "
                    "Claude's work.", lesson="accept"))
            else:
                out.append(_sig("accept", who, None, n, "you accept almost every edit",
                    "You accept %d%% of Claude's edits %s. Auto-accept modes also give this result." % (pct, tail),
                    "you", "Before you accept the next change, read it. If you use auto-accept on purpose, ignore "
                    "this. Here is a short lesson on checking Claude's work.", lesson="accept"))
        days_n = len(r["dates"])
        if mine(who) and days_n and r["cents"] / 100.0 / days_n > COST_PER_DAY_LIMIT:
            per = r["cents"] / 100.0 / days_n
            sub = "about $%.0f per active day (%s)" % (per, plural(days_n, "active day"))
            if owner:
                out.append(_sig("cost", who, None, per, "%s: cost per active day is high" % nm(who),
                    "%s's Claude Code cost is %s. Anthropic's costs page says most users stay under $30 per active "
                    "day. Check with them." % (nm(who), sub), nm(who),
                    "Hi, your Claude Code use costs %s. Could we look together at which model you pick for which "
                    "job? A lighter model often does the simple jobs well." % sub,
                    pointer="Check model choice. Costs page: " + COSTS_URL))
            else:
                out.append(_sig("cost", who, None, per, "your cost per active day is high",
                    "Your Claude Code cost is %s. Anthropic's costs page says most users stay under $30 per active day."
                    % sub, "you", "Check which model you use for which job. A lighter model often does the simple "
                    "jobs well.", pointer="Check model choice. Costs page: " + COSTS_URL))
    if with_drop:
        dropped = []
        for who, b in sorted(a["before"].items()):
            now = a["cur"].get(who, {"sessions": 0})["sessions"]
            if b["sessions"] >= DROP_MIN_BEFORE and now * 2 <= b["sessions"]:
                dropped.append((who, now, b["sessions"]))
        if owner and dropped:
            out.append(_sig("dropped", "", None, len(dropped), "sessions dropped for %s" % plural(len(dropped), "person", "people"),
                "%s had half or fewer Claude Code sessions than the week before." % plural(len(dropped), "person", "people"),
                "everyone", "Is anything getting in the way of using Claude Code? If you got stuck, tell me what you "
                "were trying to do. Here is a lesson with ideas for what Claude can do for you.", lesson="explore"))
        elif not owner:
            for who, now, b in dropped:
                if who == me:
                    out.append(_sig("dropped", who, None, 1, "your sessions dropped",
                        "You had %s, down from %d the week before." % (plural(now, "Claude Code session"), b), "you",
                        "If something got in the way, write down what you wanted Claude to do and could not. Here is "
                        "a lesson with ideas for what Claude can do for you.", lesson="explore"))
    named = lambda p: p not in a["labels"] and not HASH_RE.match(p)  # a hashed id is never named as a helper
    skill_users = {p for c in uses.values() for p in c}
    nouse = [p for p in a["session_people"] if p not in skill_users]
    shared_users = sorted(p for p in skill_users if named(p)
                          and any(origin.get(s) in ("company", "third_party") and p in c for s, c in uses.items()))
    helper = shared_users[0] if shared_users else None
    if owner and nouse:
        out.append(_sig("nouse", "", None, len(nouse), "%s used no skill" % plural(len(nouse), "active person", "active people"),
            "%s started Claude Code but used no skill." % plural(len(nouse), "person", "people"), "everyone",
            "Have you tried a skill yet? A skill teaches Claude a task once, so you do not explain it every time. "
            "This short lesson shows how to make your first one.", lesson="first_skill",
            helper=nm(helper) if helper else None))
    elif not owner and me in nouse:
        out.append(_sig("nouse", me, None, 1, "you used no skill",
            "You used Claude Code this week but no skill.", "you",
            "Pick one task you explain to Claude again and again, and turn it into a skill. This short lesson shows "
            "how.", lesson="first_skill", helper=nm(helper) if helper else None))
    for s in a["order"]:
        users = uses.get(s, {})
        have = a["loaded"].get(s, set())
        if len(users) == 1 and len(active) >= 2:
            who = next(iter(users))
            if origin[s] == "company" and mine(who):
                if owner:
                    out.append(_sig("shared", who, s, a["total"][s], "%s: only %s uses it" % (s, nm(who)),
                        "%s is shared but only %s uses it." % (s, nm(who)), nm(who),
                        "Hi, you are the only one using the shared skill %s. Could you show it to the team? If it is "
                        "not meant to be shared, we can move it to your personal skills." % s, helper=nm(who) if named(who) else None))
                else:
                    out.append(_sig("shared", who, s, a["total"][s], "%s: only you use it" % s,
                        "You are the only one who uses the shared skill %s." % s, "the team",
                        "I use the shared skill %s and I think others could too. Want a 10 minute demo?" % s,
                        helper="you"))
            elif origin[s] == "third_party" and len(have) >= 2 and mine(who):
                n_have = plural(len(have), "person", "people")
                if owner:
                    out.append(_sig("shared", who, s, a["total"][s], "%s: only %s uses it" % (s, nm(who)),
                        "%s is a third-party skill that %s installed and only %s uses." % (s, n_have, nm(who)),
                        "everyone who has it",
                        "Do you know what the %s skill does? Only %s uses it. If you do not need it, you can remove it."
                        % (s, nm(who)), helper=nm(who) if named(who) else None))
                else:
                    out.append(_sig("shared", who, s, a["total"][s], "%s: only you use it" % s,
                        "%s is a third-party skill that %s installed and only you use." % (s, n_have), "the team",
                        "I use the %s skill. If you have it installed, want to see what it does?" % s, helper="you"))
        if origin[s] == "company" and len(have) >= LOADED_MIN_PEOPLE and not users and (owner or me in have):
            out.append(_sig("loaded", "", s, len(have), "%s: loaded, not used" % s,
                "%s is loaded for %s and nobody used it." % (s, plural(len(have), "person", "people")), "everyone",
                "Does anyone need the %s skill? Nobody used it this week. If you do, tell me what you ask Claude when "
                "you want it: Claude picks a skill by its description, so a skill nobody uses often needs a "
                "description in the words people say. If you do not need it, say so and we will remove it. This "
                "lesson shows how skills work." % s, lesson="skills"))
        if not owner and origin[s] == "personal" and users.get(me, 0) >= SHARE_MIN_USES:
            n = users[me]
            out.append(_sig("personal", me, s, n, "your skill %s is worth sharing" % s,
                "You used your personal skill %s %s." % (s, plural(n, "time")), "your owner",
                "I use my skill %s a lot. Could we make it a company skill so the team can use it?" % s,
                lesson="skills"))
    out.sort(key=lambda s: (KIND_ORDER.index(s["kind"]), -s["count"], s["key"][1], s["key"][2] or ""))
    return out


def top_signals(sigs, n=3):
    """The top n, one from each kind first so no kind crowds out the rest."""
    by = [[s for s in sigs if s["kind"] == k] for k in KIND_ORDER]
    out = []
    for i in range(max([len(r) for r in by] or [0])):
        for r in by:
            if i < len(r):
                out.append(r[i])
    return out[:n]


def closure_one(sig, a):
    """'Closed', 'Still open' or "Can't tell" for one signal of last week, looking at this week's data `a`."""
    keys = {s["key"] for s in a["signals"]}
    if sig["key"] in keys:
        return "Still open"
    kind, who, skill = sig["key"]
    if kind == "accept":
        r = a["cur"].get(who)
        return "Closed" if r and r["acc"] + r["rej"] >= a["cfg"][1] else "Can't tell"
    if kind == "cost":
        r = a["cur"].get(who)
        return "Closed" if r and r["dates"] else "Can't tell"
    if kind == "nouse":
        if who:
            return "Closed" if who in a["session_people"] else "Can't tell"
        return "Closed" if a["session_people"] else "Can't tell"
    if kind == "shared":
        users = a["uses"].get(skill, {})
        if len(users) >= 2 or (skill in a["origin"] and a["origin"][skill] not in ("company", "third_party")):
            return "Closed"
        return "Can't tell"
    if kind == "loaded":
        if a["uses"].get(skill):
            return "Closed"
        if a["have_loaded"] and len(a["loaded"].get(skill, ())) < LOADED_MIN_PEOPLE:
            return "Closed"
        return "Can't tell"
    if kind == "personal":
        return "Closed" if a["origin"].get(skill) not in (None, "personal") else "Can't tell"
    return "Can't tell"


def closure_lines(a):
    """What to print about last week's top 3: ('none', why) or ('lines', [(state, label)])."""
    p = a["prev"]
    if p is None:
        return ("none", "Last week's top 3: no data for the week before, so there is nothing to compare.")
    if not p["top"]:
        return ("none", "Last week's top 3: nothing was flagged last week.")
    return ("lines", [(closure_one(s, a), s["label"]) for s in p["top"]])


# ---------------------------------------------------------------- output

def _visible(a, s):
    """May this skill name be printed in this view? Owner: never a personal skill. Personal: only your own."""
    if a["view"] != "me":
        return a["origin"][s] not in PRIVATE
    return a["origin"][s] not in PRIVATE or a["me"] in a["uses"].get(s, ()) or a["me"] in a["loaded"].get(s, ())


def pivot(a, view=None):
    """view None: everything as is. 'owner': personal skills as one count column. 'me': only your row."""
    used = [s for s in a["order"] if a["total"][s] > 0]
    people = a["active"]
    hidden = []
    if view == "owner":
        hidden = [s for s in used if a["origin"][s] in PRIVATE]
        used = [s for s in used if a["origin"][s] not in PRIVATE]
    elif view == "me":
        people = [p for p in people if p == a["me"]]
        used = [s for s in used if a["me"] in a["uses"][s]]
    cols, rest = used[:MAX_COLUMNS], used[MAX_COLUMNS:]
    rows = []
    for who in people:
        vals = [a["uses"][s].get(who, 0) if s in a["uses"] else 0 for s in cols]
        other = sum(a["uses"][s].get(who, 0) for s in rest if s in a["uses"])
        pers = [sum(a["uses"][s].get(who, 0) for s in hidden)] if hidden else []
        if view == "owner" and sum(vals) + other == 0:
            continue  # a row of zeros would name someone who used no shared skill
        rows.append([a["labels"].get(who, who)] + vals + ([other] if rest else []) + pers + [sum(vals) + other + sum(pers)])
    rows.sort(key=lambda r: (-r[-1], r[0]))
    head = ["Person"] + cols + (["other"] if rest else []) + (["Personal skill uses"] if hidden else []) + ["Total"]
    if rows:
        rows.append(["Total"] + [sum(r[i] for r in rows) for i in range(1, len(head))])
    return head, rows


def skills_table(a, view=None):
    head = ["Skill", "Origin", "People who used it", "Total uses", "People who have it loaded"]
    rows = []
    for s in a["order"]:
        if view and not _visible(a, s):
            continue
        rows.append([s, a["origin"][s], len(a["uses"].get(s, ())), a["total"][s],
                     len(a["loaded"].get(s, ())) if a["have_loaded"] else "n/a"])
    return head, rows


def _hidden_count(a):
    return len([s for s in a["order"] if not _visible(a, s)])


def _md_table(head, rows):
    esc = lambda v: str(v).replace("|", "\\|")
    lines = ["| " + " | ".join(esc(h) for h in head) + " |", "| " + " | ".join(["-"] * len(head)) + " |"]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def who_sees_what(a):
    if a["view"] == "me":
        return ("Who sees what: this page is about you only (%s). It holds your own skill names. Keep it, "
                "or share it with your owner if you choose." % a["me"])
    return ("Who sees what: the owner view shows counts, shared skills and Claude's own numbers. Personal skills "
            "show only as a count. Each person can get their own view with --me.")


def too_small(a, team_min):
    """True when the owner view should be only a note."""
    return a["view"] != "me" and a["n_people"] < team_min


def _quote_args(args):
    return " ".join(shlex.quote(x) for x in args)


def me_command(argv):
    """The same command with --me added, without --out."""
    keep, skip = [], False
    for x in argv:
        if skip:
            skip = False
        elif x in ("--out", "--me"):
            skip = True
        elif not x.startswith(("--out=", "--me=")):
            keep.append(x)
    return "python3 usage-tracking/report.py " + _quote_args(keep + ["--me", "you@example.com"])


def signal_lines(i, s):
    """One signal as 'What happened' and 'Next step' lines (plain text, no markup)."""
    to = "everyone" if s["to"] == "everyone" else s["to"]
    lines = ["%d. What happened: %s" % (i, s["what"]),
             "   Next step, a message to %s: \"%s\"" % (to, s["message"])]
    if s["lesson"]:
        lines.append("   Lesson: %s (%s) %s" % (s["lesson"][0], s["lesson"][1], s["lesson"][2]))
    if s["pointer"]:
        lines.append("   Pointer: %s" % s["pointer"])
    if s["helper"]:
        lines.append("   Can help: %s" % s["helper"])
    return lines


def closure_text(a):
    kind, body = a["closure"]
    if kind == "none":
        return [body]
    return ["Last week's top 3:"] + ["- %s: %s" % (state, label) for state, label in body]


def render_md(a, notes=(), team_min=3, argv=()):
    day = lambda d: d.strftime("%Y-%m-%d")
    out = ["# Skill usage report", "", "Window: %s to %s (%s). %s active." % (
        day(a["start"]), day(a["end"]), plural(a["days"], "day"), plural(a["n_people"] if a["view"] != "me" else len(a["active"]), "person", "people")),
        "", who_sees_what(a), ""]
    view = "me" if a["view"] == "me" else "owner"
    if too_small(a, team_min):
        out += ["## Team view", "",
                "Fewer than %d people were active, so the team view is off. A personal view shows one person's own "
                "numbers and skill names. Each person can run it for themselves:" % team_min, "",
                "    " + me_command(argv), "", "To turn the team view on sooner, add --team-min N."]
        for n in list(notes) + a.get("notes", []):
            out += ["", "_%s_" % n]
        return "\n".join(out) + "\n"
    sigs = a["signals"]
    out += ["## What to do this week", ""]
    if sigs:
        for i, s in enumerate(a["top"]):
            out += signal_lines(i + 1, s) + [""]
        if len(sigs) > len(a["top"]):
            out += ["_%s not shown. Run it again after these are done._" % plural(len(sigs) - len(a["top"]), "more signal"), ""]
    else:
        out += ["Nothing to flag this week.", ""]
    out += closure_text(a)
    head, rows = pivot(a, view)
    out += ["", "## Who used which skill (uses in the window)", ""]
    out.append(_md_table(head, rows) if rows else "No activity in the window.")
    head, rows = skills_table(a, view)
    out += ["", "## Skills", ""]
    if rows:
        out.append(_md_table(head, rows[:MAX_TABLE_ROWS]))
        if len(rows) > MAX_TABLE_ROWS:
            out += ["", "_%s. Use --format csv to see all._" % plural(len(rows) - MAX_TABLE_ROWS, "more skill")]
        if not a["have_loaded"]:
            out += ["", "_No skills_loaded events found, so the loaded column is n/a._"]
    else:
        out.append("No skills used or loaded.")
    if view == "owner" and _hidden_count(a):
        n = _hidden_count(a)
        out += ["", "_%s not listed. The owner view never shows personal or unknown skill names._"
                % plural(n, "personal or unknown skill is", "personal or unknown skills are")]
    out += ["", "_Origin: personal = the person's own skills, company = shared in the repo or from a company "
            "marketplace, third_party = any other plugin, unknown = not found on the machine._"]
    if a["have_analytics"]:
        out += ["", "_%s_" % OWNER_NOTE]
    for n in list(notes) + a.get("notes", []):
        out += ["", "_%s_" % n]
    return "\n".join(out) + "\n"


def render_csv(a, notes=(), team_min=3, argv=()):
    buf = io.StringIO()
    w0 = csv.writer(buf, lineterminator="\n")

    class _Safe(object):
        def writerow(self, row):
            w0.writerow([_csv_cell(c) for c in row])

        def writerows(self, rows):
            for r in rows:
                self.writerow(r)
    w = _Safe()
    view = "me" if a["view"] == "me" else "owner"
    w.writerow([who_sees_what(a)])
    if too_small(a, team_min):
        w.writerow(["# Team view"])
        w.writerow(["Fewer than %d people were active, so the team view is off. Each person can run: %s"
                    % (team_min, me_command(argv))])
    else:
        w.writerow(["# What to do this week"])
        w.writerow(["What happened", "Next step (message)", "Lesson or pointer", "Can help"])
        for s in a["top"] or [None]:
            if s is None:
                w.writerow(["Nothing to flag this week."])
            else:
                lk = ("%s %s" % (s["lesson"][0], s["lesson"][2])) if s["lesson"] else (s["pointer"] or "")
                w.writerow([s["what"], s["message"], lk, s["helper"] or ""])
        for line in closure_text(a):
            w.writerow([line])
        for title, (head, rows) in (("# Who used which skill", pivot(a, view)), ("# Skills", skills_table(a, view))):
            w.writerow([])
            w.writerow([title])
            w.writerow(head)
            w.writerows(rows)
    for n in list(notes) + a.get("notes", []):
        w.writerow([])
        w.writerow(["# " + n])
    return buf.getvalue()


# ---------------------------------------------------------------- command line

def _one_or_more(v):
    try:
        n = int(v)
    except ValueError:
        raise argparse.ArgumentTypeError("%r is not a whole number" % v)
    if n < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return n


def main(argv=None, post=None, now=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(description="Skill usage report from PostHog events.")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--events", metavar="FILE", help="PostHog events (JSON array, JSON lines or the plugin dry-run file)")
    src.add_argument("--posthog", action="store_true", help="fetch with the PostHog query API (needs POSTHOG_PERSONAL_API_KEY)")
    p.add_argument("--project-id", help="PostHog project number (with --posthog)")
    p.add_argument("--host", default="https://us.posthog.com", help="PostHog host (default https://us.posthog.com)")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--team", default="", help="only events with this team tag")
    p.add_argument("--format", choices=["md", "csv"], default="md")
    p.add_argument("--out", metavar="FILE")
    p.add_argument("--claude-analytics", "--accept-rates", dest="claude_analytics", metavar="FILE",
                   help="JSON saved from the Claude Code Analytics API (--accept-rates is the old name)")
    p.add_argument("--accept-threshold", type=float, default=0.98)
    p.add_argument("--accept-min", type=_one_or_more, default=20, help="fewest decisions to count (1 or more)")
    p.add_argument("--me", metavar="EMAIL", help="personal view: only this person's rows, with their own skill names")
    p.add_argument("--team-min", type=int, default=3, metavar="N",
                   help="the owner view needs at least N active people (default 3)")
    a = p.parse_args(argv)
    if a.days < 1:
        p.error("--days must be 1 or more")
    if a.me is not None and not (PERSON_RE.match(a.me.strip()) and "@" in a.me):
        p.error("--me needs an email address")
    notes = []
    try:
        if a.posthog:
            key = os.environ.get("POSTHOG_PERSONAL_API_KEY", "")
            if not key or not a.project_id:
                p.error("--posthog needs the POSTHOG_PERSONAL_API_KEY environment variable and --project-id")
            events, skipped = fetch_posthog(a.host, a.project_id, key, 2 * a.days, a.team, post)
        else:
            events, skipped = read_events(a.events)
        analytics = None
        if a.claude_analytics:
            analytics, bad = read_analytics(a.claude_analytics)
            if bad:
                notes.append("%s could not be read and %s skipped." % (
                    plural(bad, "Claude analytics record"), "was" if bad == 1 else "were"))
    except urllib.error.HTTPError as e:
        sys.stderr.write("report: PostHog answered with HTTP %d. Check the key, project id and host.\n" % e.code)
        return 1
    except (OSError, ValueError) as e:
        sys.stderr.write("report: %s\n" % e)
        return 1
    if skipped:
        notes.append("%s could not be read and %s skipped." % (plural(skipped, "event"), "was" if skipped == 1 else "were"))
    res = analyse(events, a.days, a.team, now, None, a.accept_threshold, a.accept_min, analytics=analytics,
                  view="me" if a.me else "owner", me=a.me or "")
    text = (render_md if a.format == "md" else render_csv)(res, notes, a.team_min, argv)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
