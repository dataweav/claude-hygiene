"""Who the events belong to. Python 3.8+, stdlib only. Never uses the git email.

Order: USAGE_USER (env) > `email` in config.json > Claude Code's signed-in account (.claude.json)
> cached `claude auth status --json` (account.json) > random anon id.
The hook's sync path only reads files. `claude` is run only by refresh_cache(), called from the detached
sender (send.py), at most once per 24 h.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import uuid

import common

MAX_CLAUDE_JSON = 32 * 1024 * 1024
# Fast path for big files: the account block normally has no nested braces before emailAddress.
FAST_EMAIL = re.compile(rb'"oauthAccount"\s*:\s*\{[^{}]*?"emailAddress"\s*:\s*"([^"\\]{1,254})"')
CACHE_TTL = 24 * 3600
AUTH_TIMEOUT = 4
STATUS_SOURCES = ("env", "config_email", "claude_account", "claude_auth_cache", "anonymous")


def valid_email(v):
    """A string with '@', no whitespace, sane length. Returns lowercased address or ''."""
    if isinstance(v, str):
        v = v.strip()
        if 3 <= len(v) <= 254 and "@" in v and not re.search(r"\s", v):
            return v.lower()
    return ""


def claude_json_path(env):
    cdir = env.get("CLAUDE_CONFIG_DIR")
    if cdir:
        return os.path.join(cdir, ".claude.json")
    return os.path.join(common.home_dir(env), ".claude.json")


def account_email(env):
    """oauthAccount.emailAddress from Claude Code's own state file. Undocumented shape: tolerate anything."""
    try:
        with open(claude_json_path(env), "rb") as f:
            raw = f.read(MAX_CLAUDE_JSON + 1)
        if len(raw) > MAX_CLAUDE_JSON:
            return ""
        m = FAST_EMAIL.search(raw)
        if m:
            e = valid_email(m.group(1).decode("utf-8", "replace"))
            if e:
                return e
        d = json.loads(raw.decode("utf-8", "replace"))
        acct = d.get("oauthAccount") if isinstance(d, dict) else None
        return valid_email(acct.get("emailAddress")) if isinstance(acct, dict) else ""
    except Exception:
        return ""


def cache_path(udir):
    return os.path.join(udir, "account.json")


def cached_email(udir):
    return valid_email(common.load_json(cache_path(udir)).get("email"))


def cache_stale(udir, now=None):
    ts = common.load_json(cache_path(udir)).get("checked_at")
    if not isinstance(ts, (int, float)) or isinstance(ts, bool):
        return True
    return (now or time.time()) - ts > CACHE_TTL or ts > (now or time.time()) + 60


def _email_from_status(d):
    if not isinstance(d, dict):
        return ""
    acct = d.get("account") if isinstance(d.get("account"), dict) else {}
    for v in (d.get("email"), d.get("emailAddress"), acct.get("email")):
        if valid_email(v):
            return valid_email(v)
    return ""


def refresh_cache(env, udir, budget=AUTH_TIMEOUT):
    """Run `claude auth status --json` (4 s max) when the cache is missing or older than 24 h.
    Only when `claude` is on PATH. Failures are ignored; a failed try is recorded so it is not repeated
    on every send. Called from the detached sender only, never from the hook's sync path."""
    try:
        if not cache_stale(udir):
            return
        exe = shutil.which("claude", path=env.get("PATH"))
        if not exe:
            return
        email = ""
        try:
            r = subprocess.run([exe, "auth", "status", "--json"], stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                               timeout=max(0.5, min(AUTH_TIMEOUT, budget)))
            if r.returncode == 0:
                email = _email_from_status(json.loads(r.stdout.decode("utf-8", "replace")))
        except Exception:
            pass
        os.makedirs(udir, exist_ok=True)
        tmp = cache_path(udir) + ".tmp%d" % os.getpid()
        with open(tmp, "w") as f:
            json.dump({"email": email, "checked_at": int(time.time())}, f)
        os.replace(tmp, cache_path(udir))
    except Exception:
        pass


def _anon_id(udir):
    p = os.path.join(udir, "anon-id")
    anon = ""
    try:
        with open(p, "r") as f:
            anon = f.read().strip()
    except Exception:
        pass
    if not re.match(r"^[0-9a-f-]{36}$", anon):
        anon = str(uuid.uuid4())
        try:
            os.makedirs(udir, exist_ok=True)
            with open(p, "w") as f:
                f.write(anon)
        except Exception:
            pass
    return anon


def find_email(ctx, env):
    """Returns (email, source); source is one of STATUS_SOURCES minus env/anonymous, or ('', 'anonymous')."""
    e = valid_email(common.load_json(os.path.join(ctx["user_dir"], "config.json")).get("email"))
    if e:
        return e, "config_email"
    e = account_email(env)
    if e:
        return e, "claude_account"
    e = cached_email(ctx["user_dir"])
    if e:
        return e, "claude_auth_cache"
    return "", "anonymous"


def resolve(ctx, env):
    """Sets distinct_id, identity_mode, identity_source and email (email only in email mode).
    identity_mode is the source name; in hashed mode it is 'hashed:<source>' (env is never hashed)."""
    ctx["email"] = ""
    if env.get("USAGE_USER"):
        ctx["distinct_id"], ctx["identity_mode"], ctx["identity_source"] = env["USAGE_USER"], "env", "env"
        return ctx
    email, src = find_email(ctx, env)
    ctx["identity_source"] = src
    if not email:
        ctx["distinct_id"], ctx["identity_mode"] = _anon_id(ctx["user_dir"]), "anonymous"
    elif ctx["identity"] == "email":
        ctx["distinct_id"], ctx["identity_mode"], ctx["email"] = email, src, email
    else:
        h = hashlib.sha256(("claude-usage-v1:" + email).encode("utf-8")).hexdigest()
        ctx["distinct_id"], ctx["identity_mode"] = h[:32], "hashed:" + src
    return ctx
