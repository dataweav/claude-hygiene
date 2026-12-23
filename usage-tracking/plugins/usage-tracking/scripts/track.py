"""Hook entry point (parent): read stdin, decide, build events, hand off, exit 0 always."""
import json
import os
import signal
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PART_MS = 60 * 1000


def _gate(ctx, session_id):
    """Notice must have been shown at the current version, in an earlier session."""
    n = common_mod.read_notice(ctx)
    return common_mod.notice_current(n) and n.get("session_id") != session_id


def _hand_off(payload, sync):
    if sync:
        import send
        send.send_payload(payload)
        return
    p = subprocess.Popen([sys.executable, os.path.join(HERE, "send.py")], stdin=subprocess.PIPE,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, close_fds=True)
    p.stdin.write(json.dumps(payload).encode("utf-8"))
    p.stdin.close()


def _part_due(ctx, sid):
    """A long session reports its counts as it goes, at most once a minute."""
    e = common_mod.read_session_cursor(ctx, sid)
    if not isinstance(e.get("run_start"), int):
        return False
    last = e.get("last_ts")
    return not isinstance(last, int) or common_mod.now_ms() - last >= PART_MS


def _job(hi, sid):
    """What the child needs for SessionEnd. The transcript path is only handed over, never read here."""
    def text(k, n=4096):
        v = hi.get(k)
        return v if isinstance(v, str) and len(v) <= n else None
    return {"session_id": sid, "transcript_path": text("transcript_path"), "cwd": text("cwd"),
            "reason": common_mod.clean_name(hi.get("reason")), "permission_mode": text("permission_mode", 40),
            "agent_id": "agent_id" in hi, "agent_type": text("agent_type", 100)}


def main():
    global common_mod
    import common as common_mod
    env = os.environ
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    hi = json.loads(raw) if raw.strip() else None
    if not isinstance(hi, dict):
        return
    ctx = common_mod.resolve_config(env, hi.get("cwd") if isinstance(hi.get("cwd"), str) else None)
    if ctx["mode"] == "off":
        return
    ev = hi.get("hook_event_name")
    if ev == "Stop":  # only the web app setup adds this hook
        sid = common_mod.clean_name(hi.get("session_id"))
        if ctx["dest"] == "webapp" and "agent_id" not in hi and _gate(ctx, sid) and _part_due(ctx, sid):
            _hand_off({"debug": env.get("USAGE_DEBUG") == "1", "job": dict(_job(hi, sid), part=True)},
                      env.get("USAGE_SYNC") == "1")
        return
    if ev != "SessionEnd":  # SessionEnd has a 1 s budget: no git here, the child does the tags
        common_mod.resolve_tags(ctx)
    sid = common_mod.clean_name(hi.get("session_id"))
    if hi.get("hook_event_name") == "SessionStart" and not common_mod.notice_current(common_mod.read_notice(ctx)):
        common_mod.write_notice(ctx, sid)
        sys.stdout.write(json.dumps({"systemMessage": common_mod.notice_text(ctx)}))
        sys.stdout.flush()
    if not common_mod.is_relevant(hi) or not _gate(ctx, sid):
        return
    debug = env.get("USAGE_DEBUG") == "1"
    if ev == "SessionEnd":
        _hand_off({"debug": debug, "job": _job(hi, sid)}, env.get("USAGE_SYNC") == "1")
        return
    if ev == "SessionStart" and ctx["summary"]:
        common_mod.cursor_prune(ctx)
        common_mod.cursor_update(ctx, sid, run_start=common_mod.now_ms() - common_mod.RUN_START_SLACK_MS)
    common_mod.resolve_identity(ctx, env)
    built = common_mod.build_events(hi, ctx)
    if not built:
        return
    ts = common_mod._now()
    events = [common_mod.wrap_event(n, p, ctx, ts) for n, p in built]
    payload = {"mode": ctx["mode"], "dest": ctx["dest"], "host": ctx["host"], "key": ctx["key"],
               "capture_path": ctx["capture_path"], "dry_run_file": ctx["dry_run_file"],
               "data_dir": ctx["data_dir"], "user_dir": ctx["user_dir"],
               "debug": debug, "events": events}
    _hand_off(payload, env.get("USAGE_SYNC") == "1")


if __name__ == "__main__":
    try:
        signal.signal(signal.SIGALRM, lambda *a: os._exit(0))
        signal.alarm(10 if os.environ.get("USAGE_SYNC") == "1" else 2)
        main()
    except BaseException:
        pass
    try:
        sys.stdout.flush()
    except BaseException:
        pass
    os._exit(0)
