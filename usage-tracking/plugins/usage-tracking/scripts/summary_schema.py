"""session_summary schema, timestamps and the per-session cursor. Python 3.8+, stdlib only.
Lazy imports of common avoid a cycle (common imports this module for its constants)."""
import json
import os
import re
import time
import uuid
from datetime import datetime


def _common():
    import common
    return common


# Every int is >= 0 and <= its cap. Anything off the schema drops the whole event (validate_summary).
SUMMARY_VERSION = 1
MODEL_RE = re.compile(r"claude-[a-z0-9.-]{1,60}")  # always applied with fullmatch (no trailing newline)
TOOL_RE = re.compile(r"[A-Z][A-Za-z]{1,39}")
_MODEL_TAG_RE = re.compile(r"\[[^\[\]]*\]\Z")
_MODEL_PREFIX_RE = re.compile(r"(?:(?:us|eu|apac|global|au|jp|ca)\.)?anthropic\.")
_MODEL_VERSION_RE = re.compile(r"-v\d+:\d+\Z")
PARSE_ERRORS = ("none", "too_big", "timeout", "bad_lines", "no_file")
PERMISSION_MODES = ("default", "plan", "acceptEdits", "auto", "dontAsk", "bypassPermissions", "other")
SUMMARY_COUNT_CAPS = {"span_s": 86400, "prompts": 100000, "assistant_turns": 100000, "tool_calls": 100000,
                      "subagent_calls": 100000, "plan_mode_uses": 100000, "lines_added": 10000000,
                      "lines_removed": 10000000, "commits": 10000000, "prs": 10000000,
                      "subagent_tokens": 10000000000}
TOOL_COUNT_CAP = 100000
TOKEN_CAP = 10000000000
MODEL_KEYS = ("model", "input_tokens", "output_tokens", "cache_read_tokens", "cache_creation_tokens")


def clean_model(s):
    """Normalise a model id, then check it. An ARN (it can hold an account number) or anything else is `other`."""
    try:
        if not isinstance(s, str) or len(s) > 200 or "arn:" in s or re.search(r"\d{12}", s):
            return "other"
        s = _MODEL_TAG_RE.sub("", s)
        s = _MODEL_PREFIX_RE.sub("", s, count=1) if _MODEL_PREFIX_RE.match(s) else s
        s = _MODEL_VERSION_RE.sub("", s)
        return s if MODEL_RE.fullmatch(s) else "other"
    except Exception:
        return "other"


def _int_in(v, cap):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= cap


def validate_summary(props):
    """True only if a session_summary property dict matches the schema exactly: no other key, right types,
    every int within its cap. Checked key by key, also inside `tools` and `models`. One failure drops the event."""
    try:
        if not isinstance(props, dict):
            return False
        import common
        allowed = common.ALLOWED_PROPS["session_summary"]
        if any(k not in allowed for k in props):
            return False
        if props.get("parse_version") != SUMMARY_VERSION or isinstance(props.get("parse_version"), bool):
            return False
        ok = props.get("parse_ok")
        if not isinstance(ok, bool) or props.get("parse_error") not in PARSE_ERRORS:
            return False
        counts = set(SUMMARY_COUNT_CAPS) | {"tools", "permission_mode", "models"}
        if not ok:
            return props["parse_error"] != "none" and not (set(props) & counts)
        if props["parse_error"] != "none" or not counts <= set(props):
            return False
        for k, cap in SUMMARY_COUNT_CAPS.items():
            if not _int_in(props[k], cap):
                return False
        if props["permission_mode"] not in PERMISSION_MODES:
            return False
        tools = props["tools"]
        if not isinstance(tools, dict) or len(tools) > 30:
            return False
        for name, n in tools.items():
            if not (isinstance(name, str) and (name in ("mcp", "other") or TOOL_RE.fullmatch(name))):
                return False
            if not _int_in(n, TOOL_COUNT_CAP):
                return False
        models = props["models"]
        if not isinstance(models, list) or len(models) > 5:
            return False
        for m in models:
            if not isinstance(m, dict) or set(m) != set(MODEL_KEYS):
                return False
            if not (isinstance(m["model"], str) and (m["model"] == "other" or MODEL_RE.fullmatch(m["model"]))):
                return False
            if not all(_int_in(m[k], TOKEN_CAP) for k in MODEL_KEYS[1:]):
                return False
        return True
    except Exception:
        return False


def now_ms():
    return int(time.time() * 1000)


def ts_ms(v):
    """ISO 8601 text (Z or an offset) -> integer milliseconds since the epoch, or None."""
    if not isinstance(v, str) or len(v) > 40:
        return None
    m = _TS_RE.match(v)
    if not m:
        return None
    try:
        y, mo, d, h, mi, se = (int(m.group(i)) for i in range(1, 7))
        days = (datetime(y, mo, d) - datetime(1970, 1, 1)).days
        frac = int((m.group(7) or "0")[:3].ljust(3, "0"))
        off = 0
        if m.group(8) and m.group(8) != "Z":
            sign = 1 if m.group(8)[0] == "+" else -1
            digits = m.group(8)[1:].replace(":", "")
            off = sign * (int(digits[:2]) * 3600 + int(digits[2:]) * 60)
        return ((days * 86400 + h * 3600 + mi * 60 + se - off) * 1000) + frac
    except Exception:
        return None


_TS_RE = re.compile(r"^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.(\d+))?(Z|[+-]\d\d:?\d\d)?$")


# cursors/<session id>.json: {"run_start": ms, "last_ts": ms, "seen": ms}. One small file per session, so two
# processes working on different sessions never overwrite each other. No path, no text.
CURSOR_KEEP_MS = 30 * 86400 * 1000
RUN_START_SLACK_MS = 2000
_CURSOR_KEYS = ("run_start", "last_ts", "seen")


def cursor_dir(ctx):
    return os.path.join(ctx["data_dir"], "cursors")


def cursor_file(ctx, session_id):
    """File for one session. The name is the cleaned id with any other character replaced; no path inside."""
    name = re.sub(r"[^A-Za-z0-9_-]", "_", _common().clean_name(session_id))
    return os.path.join(cursor_dir(ctx), name + ".json")


def read_cursor(ctx):
    """{session name: entry} for every file in cursors/. Never raises."""
    out = {}
    try:
        d = cursor_dir(ctx)
        for fn in os.listdir(d):
            if fn.endswith(".json"):
                e = _common().load_json(os.path.join(d, fn))
                if isinstance(e, dict):
                    out[fn[:-5]] = e
    except Exception:
        pass
    return out


def read_session_cursor(ctx, session_id):
    e = _common().load_json(cursor_file(ctx, session_id))
    return e if isinstance(e, dict) else {}


def cursor_update(ctx, session_id, **fields):
    """Merge fields into one session's file (temp file, then os.replace). Never raises."""
    try:
        e = dict(read_session_cursor(ctx, session_id))
        e.update(fields)
        e["seen"] = now_ms()
        e = {k: e[k] for k in _CURSOR_KEYS if isinstance(e.get(k), int) and not isinstance(e.get(k), bool)}
        os.makedirs(cursor_dir(ctx), exist_ok=True)
        path = cursor_file(ctx, session_id)
        tmp = "%s.tmp%d.%s" % (path, os.getpid(), uuid.uuid4().hex[:8])
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(e, f)
        os.replace(tmp, path)
    except Exception:
        pass


def cursor_prune(ctx):
    """Remove cursor files unseen for 30 days (SessionStart). Never raises."""
    try:
        now = time.time()
        d = cursor_dir(ctx)
        for fn in os.listdir(d):
            p = os.path.join(d, fn)
            try:
                if now - os.path.getmtime(p) > CURSOR_KEEP_MS / 1000.0:
                    os.remove(p)
            except OSError:
                pass
    except Exception:
        pass
