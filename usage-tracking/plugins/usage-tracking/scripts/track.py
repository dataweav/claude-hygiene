"""Hook entry point (parent): read stdin, decide, build events, hand off, exit 0 always."""
import json
import os
import signal
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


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
    common_mod.resolve_tags(ctx)
    sid = common_mod.clean_name(hi.get("session_id"))
    if hi.get("hook_event_name") == "SessionStart" and not common_mod.notice_current(common_mod.read_notice(ctx)):
        common_mod.write_notice(ctx, sid)
        sys.stdout.write(json.dumps({"systemMessage": common_mod.notice_text(ctx)}))
        sys.stdout.flush()
    if not common_mod.is_relevant(hi) or not _gate(ctx, sid):
        return
    common_mod.resolve_identity(ctx, env)
    built = common_mod.build_events(hi, ctx)
    if not built:
        return
    ts = common_mod._now()
    events = [common_mod.wrap_event(n, p, ctx, ts) for n, p in built]
    payload = {"mode": ctx["mode"], "host": ctx["host"], "key": ctx["key"],
               "capture_path": ctx["capture_path"], "dry_run_file": ctx["dry_run_file"],
               "data_dir": ctx["data_dir"], "user_dir": ctx["user_dir"],
               "refresh_account": ctx.get("identity_source") in ("anonymous", "claude_auth_cache"),
               "debug": env.get("USAGE_DEBUG") == "1", "events": events}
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
