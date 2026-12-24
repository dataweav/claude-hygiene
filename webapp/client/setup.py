"""Claude Hygiene setup for one person on one machine. Python 3.9+, stdlib only. macOS and Linux.

  python3 setup.py --server https://... --code <one-time code>   install, connect, check this folder
  python3 setup.py --uninstall                                   remove the hooks and scripts

What it changes: it writes ~/.claude/usage-tracking/ (scripts, settings and a private token) and adds hook
entries to ~/.claude/settings.json after a backup. If the older usage-tracking plugin is installed, it is
uninstalled first, so that nothing is counted twice. It touches nothing else.
"""
import argparse
import glob
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile

PLUGIN_REF = "usage-tracking@usage-tracking"
HOME = os.environ.get("HOME") or os.path.expanduser("~")
UDIR = os.path.join(HOME, ".claude", "usage-tracking")
BIN = os.path.join(UDIR, "bin")
SETTINGS = os.path.join(HOME, ".claude", "settings.json")
OPEN_MS = 7 * 86400 * 1000  # a session without a word for a week is not open
FILE_OK = re.compile(r"^[a-z_]+\.(py|sh|json)$")


class Stop(Exception):
    pass


def server_ok(url):
    u = urllib.parse.urlparse(url)
    local = u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost")
    return bool(u.hostname) and (u.scheme == "https" or local) and u.path in ("", "/") and not u.query


def request(url, body=None):
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "User-Agent": "claude-hygiene-setup"})
    handlers = [urllib.request.ProxyHandler({})] if url.startswith("http://") else []
    try:
        with urllib.request.build_opener(*handlers).open(req, timeout=20) as r:
            return r.read(10 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read(65536).decode("utf-8")).get("error")
        except Exception:
            why = None
        raise Stop(why or "the server answered %d" % e.code)
    except urllib.error.URLError as e:
        raise Stop("could not reach the server (%s)" % e.reason)


def unpack(data, folder):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if not FILE_OK.match(name):
                raise Stop("the download holds an unexpected file; nothing was changed")
            with open(os.path.join(folder, name), "wb") as f:
                f.write(z.read(name))


def installer(folder):
    """The settings.json merge code that the plugin's own installer uses: backup, atomic write, refuse bad JSON."""
    sys.path.insert(0, folder)
    import installer as mod
    return mod


def remove_plugin():
    path = os.path.join(HOME, ".claude", "plugins", "installed_plugins.json")
    try:
        with open(path) as f:
            there = PLUGIN_REF in (json.load(f).get("plugins") or {})
    except (OSError, ValueError, AttributeError):
        there = False
    if not there:
        return
    done = shutil.which("claude") and subprocess.run(
        ["claude", "plugin", "uninstall", PLUGIN_REF], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=60).returncode == 0
    if not done:
        raise Stop("the older usage-tracking plugin is installed and could not be removed. Run "
                   "`claude plugin uninstall %s`, then paste a new setup prompt" % PLUGIN_REF)
    print("Removed the older usage-tracking plugin, so nothing is counted twice.")


def write_private(path, text):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))  # mkstemp makes the file 0600
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def count_open_sessions(common):
    """Sessions that are open now ran no SessionStart hook of ours, so their counts would never be sent. Record this
    moment as their start: what came before setup is not counted. Only file names and dates are read."""
    ctx = common.resolve_config(dict(os.environ, HOME=HOME))
    root = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(HOME, ".claude"), "projects")
    now = common.now_ms()
    for f in glob.glob(os.path.join(glob.escape(root), "*", "*.jsonl")):
        sid = os.path.basename(f)[:-6]
        try:
            recent = now - os.path.getmtime(f) * 1000 < OPEN_MS
        except OSError:
            continue
        if recent and "run_start" not in common.read_session_cursor(ctx, sid):
            common.cursor_update(ctx, sid, run_start=now)


def install(server, code):
    server = server.rstrip("/")
    if not server_ok(server):
        raise Stop("--server must be the https address of your web app")
    with tempfile.TemporaryDirectory() as tmp:
        unpack(request(server + "/client.zip"), tmp)
        inst = installer(tmp)
        try:
            inst._load_settings(SETTINGS)  # refuse a broken settings file before anything changes
            config = inst._read_json_object(os.path.join(UDIR, "config.json")) or {}
        except inst.Refuse as e:
            raise Stop(str(e))
        remove_plugin()
        who = json.loads(request(server + "/api/v1/enroll", {"code": code, "os": platform.system()[:20]}))
        os.makedirs(BIN, exist_ok=True)
        for name in os.listdir(tmp):
            if FILE_OK.match(name) and name != "hooks.json":
                shutil.copyfile(os.path.join(tmp, name), os.path.join(BIN, name))
        write_private(os.path.join(UDIR, "webapp-token"), who["token"] + "\n")
        config.update({"webapp_url": server, "team": who["team"] or "unknown", "dry_run": False})
        config.pop("email", None)  # the token says who this is
        inst._atomic_write(os.path.join(UDIR, "config.json"), config, 0o600)
        # Our own older entries go first, so that running setup again also updates the hooks.
        for sub, extra in (("unmerge", []), ("merge", ["--hooks-json", os.path.join(tmp, "hooks.json")])):
            if sub == "unmerge" and not os.path.exists(SETTINGS):
                continue
            if inst.main([sub, "--settings", SETTINGS, "--hook-path", BIN + "/hook.sh"] + extra):
                raise Stop("the hooks could not be written to %s" % SETTINGS)
    # The setup prompt showed the notice and the user agreed, so counting starts at this moment.
    sys.path.insert(0, BIN)
    import common
    common.write_notice({"user_dir": UDIR}, "setup")
    count_open_sessions(common)
    print("Connected as %s (%s), team %s." % (who["name"], who["email"], who["team"] or "none yet"))
    print("Usage is counted from now on, also in the sessions that are open. Your numbers: %s/me" % server)
    if os.path.exists(os.path.join(UDIR, "off")):
        print("Note: tracking is switched off on this machine (%s). Delete that file to switch it on." %
              os.path.join(UDIR, "off"))
    print("Switch off at any time: touch %s\n" % os.path.join(UDIR, "off"))
    sys.stdout.flush()  # before the check prints, so that the lines come out in order
    return subprocess.call([sys.executable, os.path.join(BIN, "daily.py"), "setup"])


def uninstall():
    if os.path.exists(os.path.join(BIN, "hook.sh")):
        if os.path.exists(SETTINGS) and installer(BIN).main(
                ["unmerge", "--settings", SETTINGS, "--hook-path", BIN + "/hook.sh"]):
            raise Stop("the hooks could not be removed from %s" % SETTINGS)
        shutil.rmtree(BIN)
        for name in ("webapp-token", "outbox.jsonl", "daily.json"):
            if os.path.exists(os.path.join(UDIR, name)):
                os.remove(os.path.join(UDIR, name))
        cfg = os.path.join(UDIR, "config.json")
        with open(cfg) as f:
            config = json.load(f)
        config.pop("webapp_url", None)
        write_private(cfg, json.dumps(config, indent=2) + "\n")
    print("Removed. Your data in the web app stays until an admin deletes it.")
    return 0


def main():
    p = argparse.ArgumentParser(description="Set up Claude Hygiene on this machine.")
    p.add_argument("--server")
    p.add_argument("--code")
    p.add_argument("--uninstall", action="store_true")
    a = p.parse_args()
    if sys.version_info < (3, 9) or os.name != "posix":
        raise Stop("Python 3.9 or newer on macOS or Linux is needed")
    if a.uninstall:
        return uninstall()
    if not a.server or not a.code:
        p.error("--server and --code are needed; copy the whole prompt from the Set up page")
    return install(a.server, a.code)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Stop as e:
        sys.stderr.write("setup: %s.\n" % str(e).rstrip("."))
        sys.exit(1)
