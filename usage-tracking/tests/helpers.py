"""Test harness: sandboxed run of the real hook entry point."""
import json
import os
import shutil
import subprocess
import tempfile
import sys
import time

from fake_posthog import FakePostHog, closed_port

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLUGIN = os.path.join(ROOT, "plugins", "usage-tracking")
SCRIPTS = os.path.join(PLUGIN, "scripts")
HOOK = os.path.join(SCRIPTS, "hook.sh")
SH = shutil.which("sh") or "/bin/sh"
sys.path.insert(0, SCRIPTS)
import common  # noqa: E402
FIXTURES = os.path.join(HERE, "fixtures")
EMAIL = "Canary.Person@example.test"
CANARIES = ("CANARY_PROMPT", "CANARY_ARGS", "CANARY_PATH", "toolu_CANARY_ID", "canary.person@example.test")


def _loopback_host(host):
    import urllib.parse
    h = urllib.parse.urlparse(host).hostname or ""
    return h == "localhost" or h.startswith("127.")


def assert_safe_env(env):
    """Guard: the shipped defaults point at a real PostHog host. No test subprocess may be able to reach it.
    Raises when the effective host is not loopback and the plugin would actually send (hosts that
    send.host_allowed refuses never connect, so those are fine)."""
    cfg = common.resolve_config(env, env.get("CLAUDE_PROJECT_DIR"))
    host = cfg["host"]
    if cfg["mode"] == "send" and not _loopback_host(host):
        import send
        if send.host_allowed(host):
            raise AssertionError("test would send to a non-loopback host: %r" % host)


def fixture_text(name):
    for ext in (".json", ".txt", ""):
        p = os.path.join(FIXTURES, name + ext)
        if os.path.isfile(p):
            with open(p) as f:
                return f.read()
    raise KeyError(name)


def fixture(name):
    return json.loads(fixture_text(name))


class Sandbox:
    def __init__(self, behaviour="ok", usage=None, seed_notice=True, server=True, git=True, user_config=None,
                 account="decoy.account@example.test", email=EMAIL):
        self.tmp = tempfile.mkdtemp(prefix="usagetest-")
        self.home = os.path.join(self.tmp, "home")
        self.data = os.path.join(self.tmp, "data")
        self.proj = os.path.join(self.tmp, "proj")
        self.hook = HOOK
        self.udir = os.path.join(self.home, ".claude", "usage-tracking")
        for d in (self.home, self.data, self.proj):
            os.makedirs(d)
        self.server = FakePostHog(behaviour) if server else None
        if git:
            self.git("init", "-q")
            self.git("config", "user.email", "git.person@git-only.test")  # must never be used for identity
        if account:  # decoy: a Claude account email that must never be read
            self.write_claude_json({"oauthAccount": {"emailAddress": account}})
        self.fake_claude()
        if usage is not False:
            self.write_usage(usage if usage is not None else {"team": "platform", "project": "billing-api"})
        if user_config is not None or email:
            cfg = dict(user_config or {})
            if email and "email" not in cfg:
                cfg["email"] = email  # the canary email lives in config.json, as install.sh writes it
            os.makedirs(self.udir, exist_ok=True)
            with open(os.path.join(self.udir, "config.json"), "w") as f:
                json.dump(cfg, f)
        if seed_notice:
            self.seed_notice()

    def git(self, *a):
        subprocess.run(["git"] + list(a), cwd=self.proj, check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, env=dict(os.environ, HOME=self.home))

    def write_claude_json(self, obj, path=None):
        with open(path or os.path.join(self.home, ".claude.json"), "w") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))

    def fake_claude(self, output=None, delay=0, rc=0):
        """A stand-in `claude` first on PATH. Appends a line to self.claude_marker each time it runs.
        The real claude is never reachable from a sandbox run."""
        self.bindir = os.path.join(self.tmp, "claude-stub-bin")
        self.claude_marker = os.path.join(self.tmp, "claude-called")
        os.makedirs(self.bindir, exist_ok=True)
        p = os.path.join(self.bindir, "claude")
        body = "#!/bin/sh\necho \"$@\" >> '%s'\n" % self.claude_marker
        if delay:
            body += "sleep %s\n" % delay
        if output is not None:
            body += "cat <<'EOF_JSON'\n%s\nEOF_JSON\n" % (output if isinstance(output, str) else json.dumps(output))
        body += "exit %d\n" % rc
        with open(p, "w") as f:
            f.write(body)
        os.chmod(p, 0o755)

    def claude_calls(self):
        try:
            with open(self.claude_marker) as f:
                return [l.strip() for l in f if l.strip()]
        except FileNotFoundError:
            return []

    def write_usage(self, obj):
        os.makedirs(os.path.join(self.proj, ".claude"), exist_ok=True)
        with open(os.path.join(self.proj, ".claude", "usage.json"), "w") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))

    def seed_notice(self, session_id="sess-earlier", version=None):
        os.makedirs(self.udir, exist_ok=True)
        with open(os.path.join(self.udir, "notice.json"), "w") as f:
            json.dump({"version": version or common.NOTICE_VERSION, "shown_at": "2026-01-01T00:00:00.000Z", "session_id": session_id}, f)

    def write_skill(self, where, name, text="# skill\n"):
        base = {"user": os.path.join(self.home, ".claude", "skills"),
                "project": os.path.join(self.proj, ".claude", "skills")}.get(where, where)
        d = os.path.join(base, name)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "SKILL.md"), "w") as f:
            f.write(text)
        return os.path.join(d, "SKILL.md")

    def env(self, **over):
        e = {"PATH": self.bindir + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.home,
             "CLAUDE_PLUGIN_DATA": self.data, "CLAUDE_PROJECT_DIR": self.proj,
             "USAGE_POSTHOG_KEY": "phc_test", "USAGE_SYNC": "1",
             "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
        e["USAGE_POSTHOG_HOST"] = self.server.url if self.server else "http://127.0.0.1:%d" % closed_port()
        for k, v in over.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        return e

    def run(self, name_or_text, check=True, stdin=None, **over):
        """Run hook.sh with a fixture (by name) or raw text on stdin. Returns (rc, out, err, elapsed)."""
        text = stdin if stdin is not None else fixture_text(name_or_text)
        env = self.env(**over)
        assert_safe_env(env)
        t = time.time()
        r = subprocess.run([SH, self.hook], input=text.encode(), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env, timeout=30)
        res = (r.returncode, r.stdout.decode(), r.stderr.decode(), time.time() - t)
        if check:
            assert res[0] == 0, "exit code %s" % res[0]
            assert res[2] == "", "stderr: %r" % res[2]
        return res

    def run_py(self, args, **over):
        """Run a script with the sandbox env (usagectl etc.), under the same loopback guard."""
        env = self.env(**over)
        assert_safe_env(env)
        return subprocess.run([sys.executable] + list(args), env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=20)

    @property
    def requests(self):
        return self.server.requests if self.server else []

    def bodies(self):
        return [r["body"] for r in self.requests]

    def dry_file(self):
        return os.path.join(self.data, "events.jsonl")

    def dry_events(self, path=None):
        try:
            with open(path or self.dry_file()) as f:
                return [json.loads(l) for l in f if l.strip()]
        except FileNotFoundError:
            return []

    def read(self, rel_to_data):
        try:
            with open(os.path.join(self.data, rel_to_data)) as f:
                return f.read()
        except FileNotFoundError:
            return None

    def all_files(self):
        out = []
        for base in (self.data, self.udir):
            for r, _d, fs in os.walk(base):
                out += [os.path.join(r, f) for f in fs]
        return out

    def wait_for(self, fn, timeout=8):
        end = time.time() + timeout
        while time.time() < end:
            v = fn()
            if v:
                return v
            time.sleep(0.05)
        return fn()

    def close(self):
        if self.server:
            self.server.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)


def strip(props):
    return {k: v for k, v in props.items() if k not in ("event_id",)}
