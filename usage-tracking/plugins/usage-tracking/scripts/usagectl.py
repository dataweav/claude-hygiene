"""usagectl: status | on | off | tail [n]. Local control for usage tracking."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def status(ctx, env):
    common.resolve_tags(ctx)
    n = common.read_notice(ctx)
    last = common.load_json(os.path.join(ctx["data_dir"], "last_send.json"))
    lines = [
        "mode: %s" % ctx["mode"], "reason: %s" % ctx["reason"],
        "team: %s" % ctx["team"], "project: %s" % ctx["project"],
        "identity: %s" % ctx["identity"], "host: %s" % (ctx["host"] or "(none)"),
        "destination: %s" % ("team web app" if ctx["dest"] == "webapp" else "PostHog"),
        "key set: %s" % ("yes" if ctx["key"] else "no"),
        "notice: %s" % ("shown (version %s, session %s)" % (n.get("version"), n.get("session_id"))
                        if n else "not shown yet"),
        "last send: %s" % (json.dumps(last) if last else "none"),
        "dry-run file: %s" % ctx["dry_run_file"],
        "session summary: %s" % ("on" if ctx["summary"] and ctx["mode"] != "off" else
                                 "off (%s)" % (ctx["summary_reason"] if not ctx["summary"] else ctx["reason"])),
        "local copy of summaries: %s" % ctx["local_file"],
    ]
    print("\n".join(lines))


def main(argv):
    env = os.environ
    ctx = common.resolve_config(env)
    cmd = argv[1] if len(argv) > 1 else "status"
    off = os.path.join(ctx["user_dir"], "off")
    if cmd == "status":
        status(ctx, env)
    elif cmd == "off":
        os.makedirs(ctx["user_dir"], exist_ok=True)
        open(off, "a").close()
        print("Usage tracking is off for this machine (created %s)." % off)
    elif cmd == "on":
        if os.path.exists(off):
            os.remove(off)
        print("Usage tracking opt-out file removed. Tracking is back on where a key or dry run is configured.")
    elif cmd == "tail":
        try:
            n = int(argv[2]) if len(argv) > 2 else 10
        except ValueError:
            n = 10
        try:
            with open(ctx["dry_run_file"], "r") as f:
                print("".join(f.readlines()[-max(n, 1):]), end="")
        except Exception:
            print("No dry-run file at %s" % ctx["dry_run_file"])
    else:
        print("usage: usagectl.py status | on | off | tail [n]")


if __name__ == "__main__":
    try:
        main(sys.argv)
    except BaseException as e:
        print("usagectl error: %s" % type(e).__name__)
    sys.exit(0)
