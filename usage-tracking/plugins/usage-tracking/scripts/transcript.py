"""Transcript reader: find the session files and count. Counts only; no text, command or path is kept.

The transcript format is internal to Claude Code and may change. Everything here is defensive: a wrong
type or a missing key skips that line. Python 3.8+, stdlib only.
"""
import os
import re
import stat
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

MAX_READ_BYTES = 50 * 1024 * 1024
MAX_SUBAGENT_FILES = 200
PARSE_SECONDS = 20
SID_PATH_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
ENV_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=\S*\s+")
_WORD = r"""(?:"[^"]*"|'[^']*'|[^\s"'])+"""
# Any number of git's own flags may come before `commit`: -c name=value, -C dir, --no-pager.
COMMIT_RE = re.compile(r"git(?:\s+(?:-[Cc]\s+" + _WORD + r"|--[a-z][a-z-]*(?:=" + _WORD + r")?))*\s+commit(?:\s|\Z)")
NOT_TOOLS = ("SubagentHandback",)  # bookkeeping entries of Claude Code, not calls a person or Claude made
PR_RE = re.compile(r"gh\s+pr\s+create(?:\s|\Z)")
USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
NOT_PROMPT = ("<command-", "<local-command", "<bash-", "[Request interrupted", "<task-notification")


def stable_wait_ms(env):
    """Gap between the two size checks. USAGE_STABLE_MS exists for tests."""
    try:
        return max(0, min(int(env.get("USAGE_STABLE_MS", "500")), 2000))
    except ValueError:
        return 500


# ---------------------------------------------------------------- finding the files

def safe_transcript(path, env):
    """The real path of the transcript, or None. It must be a regular .jsonl file (not a symlink) under
    <claude config dir>/projects."""
    try:
        if not isinstance(path, str) or not path or len(path) > 4096 or "\0" in path:
            return None
        if os.path.islink(path):
            return None
        cfg = env.get("CLAUDE_CONFIG_DIR") or os.path.join(common.home_dir(env), ".claude")
        root = os.path.realpath(os.path.join(cfg, "projects"))
        real = os.path.realpath(path)
        if not real.endswith(".jsonl") or os.path.commonpath([root, real]) != root or real == root:
            return None
        if not stat.S_ISREG(os.lstat(real).st_mode):
            return None
        return real
    except Exception:
        return None


def subagent_files(real, session_id):
    """dirname(transcript)/<session_id>/subagents/*.jsonl, then subagents/workflows/<run>/*.jsonl.
    Regular files, no symlinks, at most MAX_SUBAGENT_FILES."""
    out = []
    try:
        if not SID_PATH_RE.match(session_id):
            return out
        d = os.path.join(os.path.dirname(real), session_id, "subagents")
        for part in (os.path.join(os.path.dirname(real), session_id), d):
            if os.path.islink(part) or not os.path.isdir(part):
                return out
        dirs, runs = [d], os.path.join(d, "workflows")
        if os.path.isdir(runs) and not os.path.islink(runs):
            dirs += [p for p in (os.path.join(runs, n) for n in sorted(os.listdir(runs)))
                     if os.path.isdir(p) and not os.path.islink(p)]
        for folder in dirs:
            for name in sorted(os.listdir(folder)):
                if len(out) >= MAX_SUBAGENT_FILES:
                    return out
                p = os.path.join(folder, name)
                if name.endswith(".jsonl") and stat.S_ISREG(os.lstat(p).st_mode):
                    out.append(p)
    except Exception:
        pass
    return out


def wait_stable(path, env):
    """The transcript is written asynchronously: wait until its size is the same twice, 500 ms apart, max 3 s."""
    gap = stable_wait_ms(env) / 1000.0
    end = time.time() + 3
    try:
        size = os.path.getsize(path)
        while True:
            time.sleep(gap)
            now = os.path.getsize(path)
            if now == size or time.time() >= end:
                return
            size = now
    except Exception:
        pass


# ---------------------------------------------------------------- counting

def _lines(s):
    return len(s.splitlines()) if isinstance(s, str) and s else 0


def _split_command(cmd):
    """Split on unquoted && || ; and newlines. Quotes are tracked so `echo "a; b"` stays one part."""
    parts, cur, q, i = [], [], None, 0
    while i < len(cmd):
        ch = cmd[i]
        if q:
            if ch == q:
                q = None
            elif ch == "\\" and q == '"' and i + 1 < len(cmd):
                cur.append(ch)
                i += 1
                ch = cmd[i]
            cur.append(ch)
        elif ch in "\"'":
            q = ch
            cur.append(ch)
        elif ch == "\\" and i + 1 < len(cmd):
            cur.append(ch)
            i += 1
            cur.append(cmd[i])
        elif ch in ";\n" or cmd.startswith("&&", i) or cmd.startswith("||", i):
            parts.append("".join(cur))
            cur = []
            if ch not in ";\n":
                i += 1
        else:
            cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return parts


def _command_kinds(cmd):
    """(commit, pr) as 0 or 1 each for one Bash call. Matched locally; the command is never kept."""
    if not isinstance(cmd, str):
        return (0, 0)
    cmd = cmd.split("<<", 1)[0]
    commit = pr = 0
    for part in _split_command(cmd):
        c = part.strip(" \t\r()")
        for _ in range(8):
            n = ENV_WORD_RE.sub("", c, count=1) if ENV_WORD_RE.match(c) else c
            if n == c:
                break
            c = n.lstrip()
        if COMMIT_RE.match(c) and "--dry-run" not in c:
            commit = 1
        elif PR_RE.match(c):
            pr = 1
    return (commit, pr)


def _effect(name, inp):
    """(lines_added, lines_removed, commits, prs) a tool call would make if it succeeded."""
    if not isinstance(inp, dict):
        return (0, 0, 0, 0)
    if name == "Edit":
        return (_lines(inp.get("new_string")), _lines(inp.get("old_string")), 0, 0)
    if name == "MultiEdit":
        a = r = 0
        edits = inp.get("edits")
        for e in edits if isinstance(edits, list) else ():
            if isinstance(e, dict):
                a += _lines(e.get("new_string"))
                r += _lines(e.get("old_string"))
        return (a, r, 0, 0)
    if name == "Write":
        return (_lines(inp.get("content")), 0, 0, 0)
    if name == "NotebookEdit":
        return (_lines(inp.get("new_source")), 0, 0, 0)
    if name == "Bash":
        c, p = _command_kinds(inp.get("command"))
        return (0, 0, c, p)
    return (0, 0, 0, 0)


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


class _State:
    def __init__(self, start):
        self.start = start
        self.first = self.last = None
        self.in_window = 0
        self.assistant_lines = self.usage_lines = 0
        self.prompts = 0
        self.turns = set()
        self.tool_ids = set()
        self.tools = {}
        self.tool_calls = self.subagent_calls = self.plan_mode_uses = 0
        self.pending = {}  # tool_use id -> effect, only when it is not all zero
        self.added = self.removed = self.commits = self.prs = 0
        self.msgs = {}  # message id -> (model, in, out, cache_read, cache_creation, sidechain)

    def tool_use(self, b):
        name = b.get("name")
        if not isinstance(name, str) or name in NOT_TOOLS:
            return
        tid = b.get("id")
        if isinstance(tid, str):
            if tid in self.tool_ids:
                return
            self.tool_ids.add(tid)
        self.tool_calls += 1
        key = "mcp" if name.startswith("mcp__") else name if common.TOOL_RE.fullmatch(name) else "other"
        self.tools[key] = self.tools.get(key, 0) + 1
        if name in ("Agent", "Task"):
            self.subagent_calls += 1
        elif name == "ExitPlanMode":
            self.plan_mode_uses += 1
        eff = _effect(name, b.get("input"))
        if any(eff) and isinstance(tid, str):
            self.pending[tid] = eff

    def tool_result(self, b):
        if b.get("is_error") is True:
            return
        eff = self.pending.pop(b.get("tool_use_id"), None) if isinstance(b.get("tool_use_id"), str) else None
        if eff:
            self.added += eff[0]
            self.removed += eff[1]
            self.commits += eff[2]
            self.prs += eff[3]


def _blocks(content):
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _is_prompt(obj, msg, side):
    if side or obj.get("isMeta") is True or obj.get("isCompactSummary") is True:
        return False
    c = msg.get("content")
    if isinstance(c, str):
        text = c
    elif isinstance(c, list) and c and all(isinstance(b, dict) and b.get("type") in ("text", "image", "document")
                                           for b in c):
        text = "".join(b.get("text") for b in c if b.get("type") == "text" and isinstance(b.get("text"), str))
    else:
        return False
    t = text.lstrip()
    return bool(t) and not t.startswith(NOT_PROMPT)


def _line(obj, st, from_subagent_file):
    """Count one parsed transcript line. Lines before the window start are ignored (but tool calls are
    remembered so a result inside the window can still be matched)."""
    ts = common.ts_ms(obj.get("timestamp"))
    kind = obj.get("type")
    msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
    side = from_subagent_file or obj.get("isSidechain") is True
    if kind == "assistant" and (ts is None or ts < st.start):
        # remember the call only so that a later result can be matched; it is not counted
        for b in _blocks(msg.get("content")):
            if b.get("type") == "tool_use" and isinstance(b.get("id"), str):
                eff = _effect(b.get("name"), b.get("input"))
                if any(eff):
                    st.pending[b["id"]] = eff
        return
    if ts is None or ts < st.start:
        return
    st.in_window += 1
    st.first = ts if st.first is None else min(st.first, ts)
    st.last = ts if st.last is None else max(st.last, ts)
    if kind == "assistant":
        st.assistant_lines += 1
        mid = msg.get("id") if isinstance(msg.get("id"), str) else obj.get("uuid")
        if isinstance(mid, str):
            u = msg.get("usage") if isinstance(msg.get("usage"), dict) else None
            if u is not None:
                if any(isinstance(u.get(k), int) and not isinstance(u.get(k), bool) for k in USAGE_KEYS):
                    st.usage_lines += 1
                st.msgs[mid] = (msg.get("model"), _int(u.get("input_tokens")), _int(u.get("output_tokens")),
                                _int(u.get("cache_read_input_tokens")),
                                _int(u.get("cache_creation_input_tokens")), side)
            if not side:
                st.turns.add(mid)
        for b in _blocks(msg.get("content")):
            if b.get("type") == "tool_use":
                st.tool_use(b)
    elif kind == "user":
        for b in _blocks(msg.get("content")):
            if b.get("type") == "tool_result":
                st.tool_result(b)
        if _is_prompt(obj, msg, side):
            st.prompts += 1


def _models(msgs):
    agg = {}
    for model, i, o, cr, cc, _side in msgs.values():
        if model == "<synthetic>":
            continue
        name = common.clean_model(model)
        a = agg.setdefault(name, [0, 0, 0, 0])
        a[0] += i
        a[1] += o
        a[2] += cr
        a[3] += cc
    ranked = sorted(agg.items(), key=lambda kv: (-kv[1][1], kv[0]))
    if len(ranked) > 5:
        keep, rest = ranked[:4], ranked[4:]
        d = dict(keep)
        tot = d.setdefault("other", [0, 0, 0, 0])
        for _n, a in rest:
            for j in range(4):
                tot[j] += a[j]
        ranked = sorted(d.items(), key=lambda kv: (-kv[1][1], kv[0]))
    cap = common.TOKEN_CAP
    return [{"model": n, "input_tokens": min(a[0], cap), "output_tokens": min(a[1], cap),
             "cache_read_tokens": min(a[2], cap), "cache_creation_tokens": min(a[3], cap)} for n, a in ranked]


def parse_files(files, start_ms, max_bytes=None, seconds=PARSE_SECONDS):
    """files: [(path, is_subagent_file)]. Returns (counts, error, window_end_ms).
    counts is a dict of validated numbers, or None with error in too_big|timeout|bad_lines|no_file.
    counts is also None, error 'none', when nothing lies inside the window."""
    import json
    limit = MAX_READ_BYTES if max_bytes is None else max_bytes
    try:
        if sum(os.path.getsize(p) for p, _s in files) > limit:
            return None, "too_big", None
    except OSError:
        return None, "no_file", None
    st = _State(start_ms)
    total = bad = read = 0
    deadline = time.monotonic() + seconds
    for path, sub in files:
        try:
            f = open(path, "rb")
        except OSError:
            return None, "no_file", None
        with f:
            for raw in f:
                read += len(raw)
                if read > limit:
                    return None, "too_big", None
                total += 1
                if total % 500 == 0 and time.monotonic() > deadline:
                    return None, "timeout", None
                if not raw.strip():
                    total -= 1
                    continue
                try:
                    obj = json.loads(raw)
                except Exception:
                    bad += 1
                    continue
                if not isinstance(obj, dict):
                    bad += 1
                    continue
                try:
                    _line(obj, st, sub)
                except Exception:
                    pass  # a line of the wrong shape is skipped
    if total and bad * 2 > total:
        return None, "bad_lines", None
    if not st.in_window:
        return None, "none", None
    if st.assistant_lines and not st.usage_lines:
        return None, "bad_lines", None  # the format changed: do not pass a parse without token data as good
    side_tokens = sum(m[1] + m[2] for m in st.msgs.values() if m[5] and m[0] != "<synthetic>")
    caps = common.SUMMARY_COUNT_CAPS
    tools = dict(st.tools)
    if len(tools) > 30:
        ranked = sorted(((k, v) for k, v in tools.items() if k != "other"), key=lambda kv: (-kv[1], kv[0]))
        tools = dict(ranked[:29])
        tools["other"] = st.tools.get("other", 0) + sum(v for _k, v in ranked[29:])
    counts = {
        "span_s": min((st.last - st.first) // 1000, caps["span_s"]),
        "prompts": min(st.prompts, caps["prompts"]),
        "assistant_turns": min(len(st.turns), caps["assistant_turns"]),
        "tool_calls": min(st.tool_calls, caps["tool_calls"]),
        "tools": {k: min(v, common.TOOL_COUNT_CAP) for k, v in tools.items()},
        "subagent_calls": min(st.subagent_calls, caps["subagent_calls"]),
        "plan_mode_uses": min(st.plan_mode_uses, caps["plan_mode_uses"]),
        "lines_added": min(st.added, caps["lines_added"]),
        "lines_removed": min(st.removed, caps["lines_removed"]),
        "commits": min(st.commits, caps["commits"]),
        "prs": min(st.prs, caps["prs"]),
        "models": _models(st.msgs),
        "subagent_tokens": min(side_tokens, caps["subagent_tokens"]),
    }
    return counts, "none", st.last
