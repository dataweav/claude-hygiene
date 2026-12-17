"""Who the events belong to. Python 3.8+, stdlib only. Never uses the git email or the Claude account.

Order: USAGE_USER (env) > `email` in config.json (given at install) > random anon id.
Claude Code's own files (.claude.json) are never read and `claude` is never run: some accounts are shared.
"""
import hashlib
import os
import re
import uuid

import common

STATUS_SOURCES = ("env", "config_email", "anonymous")


def valid_email(v):
    """A string with '@', no whitespace, sane length. Returns lowercased address or ''."""
    if isinstance(v, str):
        v = v.strip()
        if 3 <= len(v) <= 254 and "@" in v and not re.search(r"\s", v):
            return v.lower()
    return ""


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


def find_email(ctx, env=None):
    """Returns (email, 'config_email') from config.json, or ('', 'anonymous'). Reads one file; nothing else."""
    e = valid_email(common.load_json(os.path.join(ctx["user_dir"], "config.json")).get("email"))
    return (e, "config_email") if e else ("", "anonymous")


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
