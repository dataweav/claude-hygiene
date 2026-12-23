"""Session summary (child process, SessionEnd): read the transcript on this machine, send counts only.
Nothing from the file leaves except validated counts. No text, command or path is written to any file or log."""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import transcript  # noqa: E402

MAX_LOCAL_BYTES = 2 * 1024 * 1024


def _debug(ctx, debug, line):
    if debug:
        try:
            os.makedirs(ctx["data_dir"], exist_ok=True)
            with open(os.path.join(ctx["data_dir"], "debug.log"), "a") as f:
                f.write(line + "\n")
        except Exception:
            pass


def build_summary(hi, job, ctx, env, debug=False):
    """Returns (properties, window_end_ms or None) or None when nothing should be sent."""
    sid = hi["session_id"]
    entry = common.read_session_cursor(ctx, sid)
    run_start = entry.get("run_start")
    if not isinstance(run_start, int) or isinstance(run_start, bool):
        return None  # no SessionStart seen for this run: send nothing
    last_ts = entry.get("last_ts") if isinstance(entry.get("last_ts"), int) else 0
    shown = common.ts_ms(common.read_notice(ctx).get("shown_at")) or 0
    start = max(run_start, last_ts, shown)
    props = common._common(hi, ctx)
    props["event_id"] = str(uuid.uuid5(uuid.NAMESPACE_OID, "%s:%s:%d" % (ctx["distinct_id"], sid, start)))
    props["parse_version"] = common.SUMMARY_VERSION
    real = transcript.safe_transcript(job.get("transcript_path"), env)
    if real is None:
        counts, err, end = None, "no_file", None
    else:
        transcript.wait_stable(real, env)
        files = [(real, False)] + [(p, True) for p in transcript.subagent_files(real, sid)]
        counts, err, end = transcript.parse_files(files, start)
    if err == "none" and counts is None:
        return None  # nothing new since the last summary
    if counts is None:
        props.update({"parse_ok": False, "parse_error": err})
        if err != "no_file":  # tried this window; do not read it again next time
            return props, common.now_ms()
        return props, None
    pm = job.get("permission_mode")
    props.update(counts)
    props.update({"parse_ok": True, "parse_error": "none",
                  "permission_mode": pm if pm in common.PERMISSION_MODES else "other"})
    return props, end + 1


def run_job(payload, env=None):
    """SessionEnd in the child: session_ended, then the summary. Never raises.
    With "part" the session goes on (Stop hook): only the counts since the last summary are sent."""
    import send
    env = os.environ if env is None else env
    job = payload.get("job") if isinstance(payload.get("job"), dict) else {}
    debug = bool(payload.get("debug"))
    ctx = common.resolve_config(env, job.get("cwd") if isinstance(job.get("cwd"), str) else None)
    if ctx["mode"] == "off":
        return
    common.resolve_tags(ctx)
    common.resolve_identity(ctx, env)
    hi = {"hook_event_name": "SessionEnd", "session_id": common.clean_name(job.get("session_id")),
          "reason": job.get("reason")}
    if job.get("agent_id"):
        hi["agent_id"] = True
    if isinstance(job.get("agent_type"), str):
        hi["agent_type"] = job["agent_type"]
    ts = common._now()
    events = [] if job.get("part") else [common.wrap_event(n, p, ctx, ts) for n, p in common.build_events(hi, ctx)]
    local = None
    if ctx.get("summary"):
        try:
            built = build_summary(hi, job, ctx, env, debug)
            if built:
                props, cursor_ts = built
                props = {k: v for k, v in props.items() if k in common.ALLOWED_PROPS["session_summary"]}
                if common.validate_summary(props):
                    local = common.wrap_event("session_summary", props, ctx, ts)
                    events.append(local)
                    if cursor_ts is not None:  # before sending: each part is sent at most once
                        common.cursor_update(ctx, hi["session_id"], last_ts=cursor_ts)
                    _debug(ctx, debug, "%s session_summary parse_ok=%s" % (ts, props["parse_ok"]))
                else:
                    _debug(ctx, debug, "%s session_summary dropped by validation" % ts)
        except Exception:
            local = None
    if not events:
        return
    if local:
        send.append_events(ctx["local_file"], [local], MAX_LOCAL_BYTES)
        try:
            os.chmod(ctx["local_file"], 0o600)
        except OSError:
            pass
    send.send_payload({"mode": ctx["mode"], "dest": ctx["dest"], "host": ctx["host"], "key": ctx["key"],
                       "capture_path": ctx["capture_path"], "dry_run_file": ctx["dry_run_file"],
                       "data_dir": ctx["data_dir"], "user_dir": ctx["user_dir"], "debug": debug,
                       "events": events})
