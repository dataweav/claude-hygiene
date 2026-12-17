#!/usr/bin/env python3
"""Weekly usage report for a manager. Python 3.9+, standard library only.

Reads PostHog events from a file (or fetches them with --posthog) and prints: what to do this week,
a per-person skill pivot, and a skills table. Names and counts only. See REPORT.md.

  python3 usage-tracking/report.py --events events.jsonl
  python3 usage-tracking/report.py --posthog --project-id 12345 --out week.md
"""
import argparse
import collections
import csv
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

MAX_COLUMNS = 12
MAX_ACTIONS = 5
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


# ---------------------------------------------------------------- accept rates

def _count(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def read_accept_rates(path):
    """Returns ({email: (accepted, rejected)}, skipped_records). Field names follow the docs and are unchecked
    against a live response, so every access is defensive."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    recs = data if isinstance(data, list) else (data.get("data") if isinstance(data, dict) else None)
    totals, skipped = {}, 0
    for r in recs if isinstance(recs, list) else []:
        actor = r.get("actor") if isinstance(r, dict) else None
        email = actor.get("email_address") if isinstance(actor, dict) else None
        actions = r.get("tool_actions") if isinstance(r, dict) else None
        if (not isinstance(email, str) or "@" not in email or not PERSON_RE.match(email.strip().lower())
                or not isinstance(actions, dict)):
            skipped += 1
            continue
        acc = rej = 0
        for tool in actions.values():
            if isinstance(tool, dict):
                acc += _count(tool.get("accepted"))
                rej += _count(tool.get("rejected"))
        a, b = totals.get(email.strip().lower(), (0, 0))
        totals[email.strip().lower()] = (a + acc, b + rej)
    return totals, skipped


# ---------------------------------------------------------------- analysis

def analyse(events, days=7, team="", end=None, accept=None, accept_threshold=0.98, accept_min=20):
    end = end or datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    events = [e for e in events if e["ts"] <= end and (not team or e["props"].get("team") == team)]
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
    a = {"start": start, "end": end, "days": days, "active": active, "uses": uses, "origin": origin,
         "total": total, "order": order, "loaded": loaded, "have_loaded": bool(loaded_all), "notes": []}
    a["flags"] = _flags(a, accept, accept_threshold, accept_min, team, active)
    if accept and team and not {x.lower() for x in active} & set(accept):
        a["notes"].append("The accept-rate file is keyed by email and the events are not (identity mode hashed_email), "
                          "so the accept-rate flag could not be worked out with --team.")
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


def _flags(a, accept, threshold, min_decisions, team, active):
    groups = {"accept": [], "shared": [], "loaded": [], "personal": []}
    if accept:
        mine = {x.lower() for x in active} if team else None
        for who, (acc, rej) in sorted(accept.items()):
            n = acc + rej
            if n >= min_decisions and acc / n >= threshold and (mine is None or who in mine):
                groups["accept"].append((n, "%s accepts %d%% of Claude's edits (%d of %s). "
                    "Ask them to review the changes before accepting. Auto-accept modes also give this result, "
                    "so check with them first." % (who, int(100.0 * acc / n + 0.5), acc, plural(n, "decision"))))
    uses, origin = a["uses"], a["origin"]
    for s in a["order"]:
        users = uses.get(s, {})
        have = len(a["loaded"].get(s, ()))
        if len(users) == 1 and len(active) >= 2:
            who = next(iter(users))
            if origin[s] == "company":
                groups["shared"].append((a["total"][s], "%s is shared but only %s uses it. Ask them to show it to "
                    "the team, or move it to their personal skills." % (s, who)))
            elif origin[s] == "third_party" and have >= 2:
                groups["shared"].append((a["total"][s], "%s is a third-party skill that %s installed and only %s "
                    "uses. Ask whether the others who have it installed know what it does, or remove it."
                    % (s, plural(have, "person", "people"), who)))
        if origin[s] == "company" and have >= LOADED_MIN_PEOPLE and not users:
            groups["loaded"].append((have, "%s is loaded for %s and nobody used it. "
                "Ask the team if they need it, or remove it." % (s, plural(have, "person", "people"))))
        if origin[s] == "personal":
            for who, n in users.items():
                if n >= SHARE_MIN_USES:
                    groups["personal"].append((n, "%s used their personal skill %s %s. Ask them if it "
                        "should become a company skill." % (who, s, plural(n, "time"))))
    lines = []
    ranked = [sorted(groups[k], key=lambda t: -t[0]) for k in ("accept", "shared", "loaded", "personal")]
    for i in range(max(len(r) for r in ranked)):  # one from each kind first, so no kind crowds out the rest
        for r in ranked:
            if i < len(r):
                lines.append(r[i][1])
    return lines


# ---------------------------------------------------------------- output

def pivot(a):
    used = [s for s in a["order"] if a["total"][s] > 0]
    cols, rest = used[:MAX_COLUMNS], used[MAX_COLUMNS:]
    rows = []
    for who in a["active"]:
        vals = [a["uses"][s].get(who, 0) if s in a["uses"] else 0 for s in cols]
        other = sum(a["uses"][s].get(who, 0) for s in rest if s in a["uses"])
        rows.append([who] + vals + ([other] if rest else []) + [sum(vals) + other])
    rows.sort(key=lambda r: (-r[-1], r[0]))
    head = ["Person"] + cols + (["other"] if rest else []) + ["Total"]
    if rows:
        rows.append(["Total"] + [sum(r[i] for r in rows) for i in range(1, len(head))])
    return head, rows


def skills_table(a):
    head = ["Skill", "Origin", "People who used it", "Total uses", "People who have it loaded"]
    rows = []
    for s in a["order"]:
        rows.append([s, a["origin"][s], len(a["uses"].get(s, ())), a["total"][s],
                     len(a["loaded"].get(s, ())) if a["have_loaded"] else "n/a"])
    return head, rows


def _md_table(head, rows):
    esc = lambda v: str(v).replace("|", "\\|")
    lines = ["| " + " | ".join(esc(h) for h in head) + " |", "| " + " | ".join(["-"] * len(head)) + " |"]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def render_md(a, notes=()):
    day = lambda d: d.strftime("%Y-%m-%d")
    out = ["# Skill usage report", "", "Window: %s to %s (%s). %s active." % (
        day(a["start"]), day(a["end"]), plural(a["days"], "day"), plural(len(a["active"]), "person", "people")), "", "## What to do this week", ""]
    flags = a["flags"]
    if flags:
        out += ["%d. %s" % (i + 1, t) for i, t in enumerate(flags[:MAX_ACTIONS])]
        if len(flags) > MAX_ACTIONS:
            out += ["", "_%s not shown. Run it again after these are done._" % plural(len(flags) - MAX_ACTIONS, "more flag")]
    else:
        out.append("Nothing to flag this week.")
    head, rows = pivot(a)
    out += ["", "## Who used which skill (uses in the window)", ""]
    out.append(_md_table(head, rows) if rows else "No activity in the window.")
    head, rows = skills_table(a)
    out += ["", "## Skills", ""]
    if rows:
        out.append(_md_table(head, rows[:MAX_TABLE_ROWS]))
        if len(rows) > MAX_TABLE_ROWS:
            out += ["", "_%s. Use --format csv to see all._" % plural(len(rows) - MAX_TABLE_ROWS, "more skill")]
        if not a["have_loaded"]:
            out += ["", "_No skills_loaded events found, so the loaded column is n/a._"]
    else:
        out.append("No skills used or loaded.")
    out += ["", "_Origin: personal = the person's own skills, company = shared in the repo or from a company "
            "marketplace, third_party = any other plugin, unknown = not found on the machine._"]
    for n in list(notes) + a.get("notes", []):
        out += ["", "_%s_" % n]
    return "\n".join(out) + "\n"


def render_csv(a, notes=()):
    buf = io.StringIO()
    w0 = csv.writer(buf, lineterminator="\n")

    class _Safe(object):
        def writerow(self, row):
            w0.writerow([_csv_cell(c) for c in row])

        def writerows(self, rows):
            for r in rows:
                self.writerow(r)
    w = _Safe()
    w.writerow(["# What to do this week"])
    for t in a["flags"][:MAX_ACTIONS] or ["Nothing to flag this week."]:
        w.writerow([t])
    for title, (head, rows) in (("# Who used which skill", pivot(a)), ("# Skills", skills_table(a))):
        w.writerow([])
        w.writerow([title])
        w.writerow(head)
        w.writerows(rows)
    for n in list(notes) + a.get("notes", []):
        w.writerow([])
        w.writerow(["# " + n])
    return buf.getvalue()


# ---------------------------------------------------------------- command line

def main(argv=None, post=None, now=None):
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
    p.add_argument("--accept-rates", metavar="FILE", help="JSON from the Claude Code Analytics API")
    p.add_argument("--accept-threshold", type=float, default=0.98)
    p.add_argument("--accept-min", type=int, default=20)
    a = p.parse_args(argv)
    if a.days < 1:
        p.error("--days must be 1 or more")
    notes = []
    try:
        if a.posthog:
            key = os.environ.get("POSTHOG_PERSONAL_API_KEY", "")
            if not key or not a.project_id:
                p.error("--posthog needs the POSTHOG_PERSONAL_API_KEY environment variable and --project-id")
            events, skipped = fetch_posthog(a.host, a.project_id, key, a.days, a.team, post)
        else:
            events, skipped = read_events(a.events)
        accept = None
        if a.accept_rates:
            accept, bad = read_accept_rates(a.accept_rates)
            if bad:
                notes.append("%s could not be read and %s skipped." % (
                    plural(bad, "accept-rate record"), "was" if bad == 1 else "were"))
    except urllib.error.HTTPError as e:
        sys.stderr.write("report: PostHog answered with HTTP %d. Check the key, project id and host.\n" % e.code)
        return 1
    except (OSError, ValueError) as e:
        sys.stderr.write("report: %s\n" % e)
        return 1
    if skipped:
        notes.append("%s could not be read and %s skipped." % (plural(skipped, "event"), "was" if skipped == 1 else "were"))
    res = analyse(events, a.days, a.team, now, accept, a.accept_threshold, a.accept_min)
    text = (render_md if a.format == "md" else render_csv)(res, notes)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
