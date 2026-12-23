"""Shared helpers: config, paths, identity, skills index, event schema. Python 3.8+, stdlib only."""
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from summary_schema import (MODEL_RE, SUMMARY_VERSION, PARSE_ERRORS, PERMISSION_MODES, SUMMARY_COUNT_CAPS,  # noqa: F401,E402
                            TOOL_RE, clean_model, cursor_prune, RUN_START_SLACK_MS, TOOL_COUNT_CAP, TOKEN_CAP, MODEL_KEYS, validate_summary, ts_ms, now_ms,
                            read_cursor, read_session_cursor, cursor_update)

NOTICE_VERSION = 6
VERSION = "0.4.1"  # fallback when ../.claude-plugin/plugin.json is absent (copied bin/ layout)
# Paths come from __file__, never CLAUDE_PLUGIN_ROOT, so the scripts work from the plugin cache and from
# ~/.claude/usage-tracking/bin/. In the copied layout the files below do not exist and the fallbacks apply.
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULTS = {"posthog_key": "phc_W59pgrb4dasXN3fIiFqPvF4nCSGLS4fH7MzYZEIemEt", "posthog_host": "https://us.i.posthog.com", "capture_path": "/i/v0/e/",
            "dry_run": False, "identity": "email", "company_marketplaces": [], "session_summary": True}
NAME_RE = re.compile(r"[A-Za-z0-9_.:@/-]{1,100}")
SPACED_RE = re.compile(r"[A-Za-z0-9 _.()&'-]{1,100}")
MAX_FILE_BYTES = 1024 * 1024
MAX_SKILLS = 500

COMMON_PROPS = (
    "team", "project", "session_id", "identity_mode", "plugin_version", "os", "remote",
    "in_subagent", "agent_type", "event_id", "$lib", "$geoip_disable", "$set",
)
ALLOWED_PROPS = {
    "session_started": COMMON_PROPS + ("source", "model"),
    "skills_loaded": COMMON_PROPS + ("skill_count", "skills", "skill_names", "skill_versions"),
    "skill_used": COMMON_PROPS + ("skill", "trigger", "source", "skill_hash", "skill_found", "skill_origin"),
    "subagent_used": COMMON_PROPS + ("subagent",),
    "mcp_tool_used": COMMON_PROPS + ("mcp_server", "mcp_tool", "mcp_server_source"),
    "session_ended": COMMON_PROPS + ("reason",),
    "session_summary": COMMON_PROPS + (
        "parse_version", "parse_ok", "parse_error", "span_s", "prompts", "assistant_turns", "tool_calls",
        "tools", "subagent_calls", "plan_mode_uses", "permission_mode", "lines_added", "lines_removed",
        "commits", "prs", "models", "subagent_tokens"),
}



def clean_name(s):
    if isinstance(s, str) and NAME_RE.fullmatch(s):
        return s
    return "invalid"


def readable_name(s):
    """clean_name for names people choose freely, such as a folder or an MCP server: "My Shop" -> "My-Shop"."""
    if clean_name(s) != "invalid" or not isinstance(s, str) or not SPACED_RE.fullmatch(s):
        return clean_name(s)
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", s).strip("-") or "invalid"


def summary_on(cfg, env):
    """USAGE_SUMMARY=0 or config session_summary false turns off the summary only."""
    if env.get("USAGE_SUMMARY") == "0":
        return False, "USAGE_SUMMARY=0"
    v = cfg.get("session_summary")
    if v is False or (isinstance(v, str) and v.strip().lower() in ("0", "false", "no", "off")):
        return False, "config session_summary is false"
    return True, "on"


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def home_dir(env):
    return env.get("HOME") or os.path.expanduser("~")


def user_dir(env):
    return os.path.join(home_dir(env), ".claude", "usage-tracking")


def data_dir(env):
    return env.get("CLAUDE_PLUGIN_DATA") or user_dir(env)


def plugin_version():
    v = load_json(os.path.join(PLUGIN_ROOT, ".claude-plugin", "plugin.json")).get("version")
    return clean_name(v) if isinstance(v, str) and v else VERSION


def _truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def _git(args, cwd, timeout=1):
    try:
        r = subprocess.run(["git"] + args, cwd=cwd, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=timeout)
        if r.returncode == 0:
            return r.stdout.decode("utf-8", "replace").strip()
    except Exception:
        pass
    return ""


def webapp_token(udir):
    try:
        with open(os.path.join(udir, "webapp-token"), "r") as f:
            tok = f.read(200).strip()
        return tok if re.fullmatch(r"chu_[A-Za-z0-9_-]{20,100}", tok) else ""
    except Exception:
        return ""


def find_usage_json(project_dir, home):
    """Walk up to the first .claude/usage.json. Returns (found, valid, data)."""
    d = os.path.abspath(project_dir or os.getcwd())
    home = os.path.abspath(home) if home else ""
    while True:
        p = os.path.join(d, ".claude", "usage.json")
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return True, True, data
            except Exception:
                pass
            return True, False, {}
        if os.path.exists(os.path.join(d, ".git")) or d == home:
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return False, False, {}


def project_dir_of(env, cwd=None):
    return env.get("CLAUDE_PROJECT_DIR") or cwd or os.getcwd()


def resolve_config(env, cwd=None):
    """Resolve mode and destination. No git calls and no disk writes."""
    udir, ddir = user_dir(env), data_dir(env)
    pdir = project_dir_of(env, cwd)
    cfg = dict(DEFAULTS)
    cfg.update(load_json(os.path.join(PLUGIN_ROOT, "config", "defaults.json")))
    # An empty key or host in config.json means "not set": keep the shipped default.
    cfg.update({k: v for k, v in load_json(os.path.join(udir, "config.json")).items()
                if not (k in ("posthog_key", "posthog_host") and v == "")})
    # Env wins even when set but empty: USAGE_POSTHOG_KEY="" means "no key" (nothing is sent).
    if "USAGE_POSTHOG_KEY" in env:
        cfg["posthog_key"] = env["USAGE_POSTHOG_KEY"]
    if "USAGE_POSTHOG_HOST" in env:
        cfg["posthog_host"] = env["USAGE_POSTHOG_HOST"]
    if env.get("USAGE_DRY_RUN"):
        cfg["dry_run"] = _truthy(env["USAGE_DRY_RUN"])
    key = cfg.get("posthog_key") if isinstance(cfg.get("posthog_key"), str) else ""
    host = cfg.get("posthog_host") if isinstance(cfg.get("posthog_host"), str) else ""
    path = cfg.get("capture_path") if isinstance(cfg.get("capture_path"), str) else "/i/v0/e/"
    if "USAGE_COMPANY_MARKETPLACES" in env:
        cfg["company_marketplaces"] = [x.strip() for x in env["USAGE_COMPANY_MARKETPLACES"].split(",")]
    cm = cfg.get("company_marketplaces")
    company = [x for x in cm if isinstance(x, str) and x and x == clean_name(x)] if isinstance(cm, list) else []
    identity = "hashed_email" if cfg.get("identity") == "hashed_email" else "email"
    dry = cfg.get("dry_run") is True
    found, valid, repo = find_usage_json(pdir, home_dir(env))
    ctx = {"project_dir": pdir, "user_dir": udir, "data_dir": ddir, "home": home_dir(env),
           "company_marketplaces": company, "key": key, "host": host.rstrip("/"), "capture_path": path, "identity": identity,
           "dry_run_file": env.get("USAGE_DRY_RUN_FILE") or os.path.join(ddir, "events.jsonl"),
           "repo": repo, "usage_found": found,
           "cfg_team": cfg.get("team") if isinstance(cfg.get("team"), str) else ""}
    # The team web app (setup.py) replaces PostHog on this machine. Its token has its own 0600 file.
    ctx["dest"] = "posthog"
    web = cfg.get("webapp_url") if isinstance(cfg.get("webapp_url"), str) else ""
    if web and "USAGE_POSTHOG_KEY" not in env and "USAGE_POSTHOG_HOST" not in env:
        key = webapp_token(udir)
        ctx.update({"dest": "webapp", "host": web.rstrip("/"), "key": key, "capture_path": "/api/v1/ingest"})
    if env.get("USAGE_TRACKING") == "0":
        mode, why = "off", "USAGE_TRACKING=0"
    elif env.get("DO_NOT_TRACK") == "1":
        mode, why = "off", "DO_NOT_TRACK=1"
    elif os.path.exists(os.path.join(udir, "off")):
        mode, why = "off", "opt-out file %s" % os.path.join(udir, "off")
    elif env.get("CI") and env.get("USAGE_TRACKING") != "1":
        mode, why = "off", "CI is set"
    elif found and not valid:
        mode, why = "off", ".claude/usage.json is not valid JSON"
    elif repo.get("enabled") is False:
        mode, why = "off", ".claude/usage.json has enabled: false"
    elif dry:
        mode, why = "dry_run", "dry run (local file only)"
    elif not key:
        mode, why = "off", "no %s configured" % ("web app token" if ctx["dest"] == "webapp" else "PostHog key")
    else:
        mode, why = "send", "key configured"
    ctx["mode"], ctx["reason"] = mode, why
    ctx["summary"], ctx["summary_reason"] = summary_on(cfg, env)
    ctx["local_file"] = os.path.join(udir, "my-usage.jsonl")
    return ctx


def resolve_tags(ctx):
    repo, pdir = ctx["repo"], ctx["project_dir"]
    team = repo.get("team") if isinstance(repo.get("team"), str) else ""
    team = team or ctx.get("cfg_team", "")
    project = repo.get("project") if isinstance(repo.get("project"), str) else ""
    if not project:
        url = _git(["remote", "get-url", "origin"], pdir)
        if url:
            project = re.split(r"[/:\\]", url.rstrip("/"))[-1]
            if project.endswith(".git"):
                project = project[:-4]
    if not project:
        top = _git(["rev-parse", "--show-toplevel"], pdir)
        project = os.path.basename(top or os.path.abspath(pdir))
    ctx["team"] = clean_name(team) if team else "unknown"
    ctx["project"] = readable_name(project)
    return ctx


def resolve_identity(ctx, env):
    """Sets distinct_id, identity_mode, identity_source and email. See identity.py for the order."""
    import identity
    return identity.resolve(ctx, env)


# ---------------------------------------------------------------- events

def _now():
    n = datetime.now(timezone.utc)
    return n.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (n.microsecond // 1000)


def _common(hi, ctx):
    p = {
        "team": ctx["team"], "project": ctx["project"],
        "session_id": clean_name(hi.get("session_id")),
        "identity_mode": ctx["identity_mode"], "plugin_version": plugin_version(),
        "os": {"darwin": "darwin", "linux": "linux"}.get(sys.platform, "other"),
        "remote": os.environ.get("CLAUDE_CODE_REMOTE") == "true",
        "in_subagent": "agent_id" in hi, "event_id": str(uuid.uuid4()),
        "$lib": "claude-usage-tracking", "$geoip_disable": True,
    }
    if hi.get("agent_type") is not None:
        p["agent_type"] = clean_name(hi.get("agent_type"))
    if ctx.get("email"):
        p["$set"] = {"email": ctx["email"]}
    return p


def is_relevant(hi):
    """Cheap check before resolving identity."""
    ev, tool = hi.get("hook_event_name"), hi.get("tool_name")
    if ev == "SessionStart":
        return hi.get("source") in ("startup", "resume", "clear", "fork")
    if ev == "UserPromptExpansion":
        return hi.get("expansion_type") == "slash_command"
    if ev == "PreToolUse":
        return isinstance(tool, str) and (tool in ("Skill", "Agent", "Task") or tool.startswith("mcp__"))
    return ev == "SessionEnd"


def build_events(hi, ctx):
    """Returns [(event_name, properties)]. Properties are built from nothing and filtered."""
    if not isinstance(hi, dict) or not is_relevant(hi):
        return []
    ev, tool = hi["hook_event_name"], hi.get("tool_name")
    tin = hi.get("tool_input") if isinstance(hi.get("tool_input"), dict) else {}
    import skills
    home, pdir = ctx.get("home") or os.path.expanduser("~"), ctx["project_dir"]
    company = ctx.get("company_marketplaces") or ()
    out = []
    if ev == "SessionStart":
        x = {"source": clean_name(hi.get("source"))}
        if hi.get("model") is not None:
            x["model"] = clean_model(hi.get("model"))
        out.append(("session_started", x))
        idx = skills.skills_index(pdir, home, company)
        out.append(("skills_loaded", {
            "skill_count": len(idx), "skills": idx,
            "skill_names": [s["name"] for s in idx],
            "skill_versions": ["%s@%s" % (s["name"], s["hash"]) for s in idx]}))
    elif ev == "UserPromptExpansion":
        name = clean_name(hi.get("command_name"))
        h, _src, origin = skills.lookup_full(name, pdir, home, company)
        if origin == "unknown":  # Claude Code says where a typed command comes from, also without a SKILL.md
            origin = skills.origin_of({"userSettings": "user", "projectSettings": "project"}.get(
                hi.get("command_source")))
        out.append(("skill_used", {
            "skill": name, "trigger": "user", "source": clean_name(hi.get("command_source")),
            "skill_hash": h, "skill_found": h is not None, "skill_origin": origin}))
    elif ev == "PreToolUse" and tool == "Skill":
        if isinstance(tin.get("skill"), str):
            name = clean_name(tin["skill"])
            h, src, origin = skills.lookup_full(name, pdir, home, company)
            out.append(("skill_used", {"skill": name, "trigger": "claude", "source": src,
                                       "skill_hash": h, "skill_found": h is not None,
                                       "skill_origin": origin}))
    elif ev == "PreToolUse" and tool in ("Agent", "Task"):
        st = tin.get("subagent_type")
        out.append(("subagent_used", {"subagent": clean_name(st) if isinstance(st, str) else "default"}))
    elif ev == "PreToolUse" and tool.startswith("mcp__"):
        srv = hi.get("mcp_server") if isinstance(hi.get("mcp_server"), dict) else {}
        server, _, mtool = tool[5:].partition("__")
        if isinstance(srv.get("name"), str):
            server = srv["name"]
        src = srv.get("source")
        out.append(("mcp_tool_used", {
            "mcp_server": readable_name(server), "mcp_tool": clean_name(mtool) if mtool else "unknown",
            "mcp_server_source": clean_name(src) if isinstance(src, str) else "unknown"}))
    elif ev == "SessionEnd":
        out.append(("session_ended", {"reason": clean_name(hi.get("reason"))}))
    events = []
    for name, extra in out:
        props = _common(hi, ctx)
        props.update(extra)
        allowed = ALLOWED_PROPS[name]
        props = {k: v for k, v in props.items() if k in allowed}
        events.append((name, props))
    return events


def wrap_event(name, props, ctx, ts=None):
    return {"event": name, "distinct_id": ctx["distinct_id"], "timestamp": ts or _now(),
            "properties": props}


# ---------------------------------------------------------------- notice

def notice_path(ctx):
    return os.path.join(ctx["user_dir"], "notice.json")


def read_notice(ctx):
    return load_json(notice_path(ctx))


def notice_current(n):
    v = n.get("version")
    return isinstance(v, int) and not isinstance(v, bool) and v >= NOTICE_VERSION


def write_notice(ctx, session_id):
    try:
        os.makedirs(ctx["user_dir"], exist_ok=True)
        with open(notice_path(ctx), "w") as f:
            json.dump({"version": NOTICE_VERSION, "shown_at": _now(), "session_id": session_id}, f)
    except Exception:
        pass


def notice_text(ctx):
    host = ctx["host"]
    if ctx["mode"] != "send":
        dest = "a local dry-run file only"
    elif host == "https://us.i.posthog.com":
        dest = "PostHog US (%s)" % host
    else:
        dest = "PostHog (%s)" % host
    import identity
    em = ctx.get("email") or (identity.find_email(ctx)[0] if ctx.get("user_dir") else "") or "no email set"
    who = ("the email you gave at install (%s), unhashed" % em if ctx["identity"] == "email"
           else "a hash of the email you gave at install (%s)" % em)
    proj = ", project: %s" % ctx["project"] if ctx.get("project") else ""
    if ctx.get("summary", True):
        what = (
            "the names of skills, subagents and MCP tools you use are sent to %s, identified by %s. "
            "When a session ends, the plugin also reads that session's transcript on your machine to count "
            "tool calls, lines changed, commits, PRs and tokens per model. It sends those counts and keeps "
            "a copy for you in ~/.claude/usage-tracking/my-usage.jsonl. Never sent or stored: prompts, "
            "text, commands, file contents, arguments, tool inputs, paths. Nothing is sent from this "
            "session. Turn off only the counts: USAGE_SUMMARY=0. Opt out of everything: " % (dest, who))
    else:
        what = (
            "the names of skills, subagents and MCP tools you use are sent to %s, identified by %s. "
            "Never sent: prompts, file contents, arguments, tool inputs, paths. Nothing is sent from this "
            "session. Opt out any time: " % (dest, who))
    return (
        "Usage tracking is installed for you (team: %s%s). From your next session, %sset USAGE_TRACKING=0, "
        "run /usage-tracking:usage-tracking off, or create ~/.claude/usage-tracking/off. "
        "Details: README.md" % (ctx["team"], proj, what))
