"""Helper for install.sh: config.json writer, settings.json hook merge/unmerge, notice text.
Python 3.8+, stdlib only. Exits 1 with a message on stderr when it refuses; it never half-writes."""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import identity  # noqa: E402

HOSTS = {"us": "https://us.i.posthog.com", "eu": "https://eu.i.posthog.com"}
LOOPBACK = re.compile(r"^http://(127\.0\.0\.1|localhost)(:\d+)?$")


class Refuse(Exception):
    pass


def resolve_host(h):
    if h in HOSTS:
        return HOSTS[h]
    if re.match(r"^https://[A-Za-z0-9.-]+(:\d+)?$", h) or LOOPBACK.match(h):
        return h
    raise Refuse("--host must be us, eu or an https:// URL")


def _read_json_object(path):
    """None if the file is absent. Refuse if it is not a JSON object."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        raise Refuse("%s is not valid JSON; fix it and run again. Nothing was changed." % path)
    if not isinstance(d, dict):
        raise Refuse("%s is not a JSON object. Nothing was changed." % path)
    return d


def _atomic_write(path, obj, mode=None):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".usage-tracking-", dir=d)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(obj, f, indent=2)
            f.write("\n")
        if mode is None:
            mode = (os.stat(path).st_mode & 0o777) if os.path.exists(path) else 0o644
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _effective(cfg):
    """Shipped defaults overlaid with the user's config.json (empty key or host means unset)."""
    eff = dict(common.DEFAULTS)
    eff.update(common.load_json(os.path.join(common.PLUGIN_ROOT, "config", "defaults.json")))
    eff.update({k: v for k, v in cfg.items() if not (k in ("posthog_key", "posthog_host") and v == "")})
    return eff


def cmd_config(a):
    path = os.path.join(a.user_dir, "config.json")
    cfg = _read_json_object(path) or {}
    if a.team:
        if common.clean_name(a.team) != a.team:
            raise Refuse("--team may only contain letters, digits and _ . : @ / -")
        cfg["team"] = a.team
    if not isinstance(cfg.get("team"), str) or not cfg.get("team"):
        raise Refuse("--team <name> is required")
    if a.key:
        if not re.match(r"^phc_[A-Za-z0-9_]+$", a.key):
            raise Refuse("--key must start with phc_")
        cfg["posthog_key"] = a.key
    if a.host:
        cfg["posthog_host"] = resolve_host(a.host)
    if a.identity:
        cfg["identity"] = a.identity
    if a.email:
        e = identity.valid_email(a.email)
        if not e:
            raise Refuse("--email must be an email address")
        cfg["email"] = e
    if a.company_marketplace:
        names = []
        for n in a.company_marketplace:
            if not n or common.clean_name(n) != n:
                raise Refuse("--company-marketplace may only contain letters, digits and _ . : @ / -")
            if n not in names:
                names.append(n)
        cfg["company_marketplaces"] = names
    if a.dry_run:
        cfg["dry_run"] = True
    # Only overrides are stored. Key, host and identity come from the shipped defaults otherwise.
    cfg.setdefault("dry_run", False)
    eff = _effective(cfg)
    os.makedirs(a.user_dir, exist_ok=True)
    _atomic_write(path, cfg, 0o600)
    print("Wrote %s (team %s, host %s, identity %s, dry run %s, key %s)." % (
        path, cfg["team"], eff["posthog_host"], eff["identity"], cfg["dry_run"],
        "set" if eff["posthog_key"] else "not set"))


def cmd_whoami(a):
    """Print the email saved in config.json, or nothing."""
    print(identity.find_email({"user_dir": a.user_dir}, dict(os.environ))[0])


def cmd_hasteam(a):
    cfg = _read_json_object(os.path.join(a.user_dir, "config.json")) or {}
    t = cfg.get("team")
    print(t if isinstance(t, str) else "")


def cmd_notice(a):
    cfg = _read_json_object(os.path.join(a.user_dir, "config.json")) or {}
    dry = cfg.get("dry_run") is True
    eff = _effective(cfg)
    ctx = {"team": cfg.get("team") or "unknown", "host": str(eff.get("posthog_host") or "").rstrip("/"),
           "email": identity.valid_email(cfg.get("email")),
           "identity": "hashed_email" if eff.get("identity") == "hashed_email" else "email",
           "mode": "dry_run" if dry or not eff.get("posthog_key") else "send"}
    print(common.notice_text(ctx))


def _is_ours(h, hook_path):
    if not isinstance(h, dict):
        return False
    vals = [h.get("command")] + (h.get("args") if isinstance(h.get("args"), list) else [])
    return any(isinstance(v, str) and hook_path in v for v in vals)


def _load_settings(path):
    s = _read_json_object(path)
    if s is not None and "hooks" in s:
        h = s["hooks"]
        if not isinstance(h, dict) or any(not isinstance(v, list) for v in h.values()):
            raise Refuse("%s has a hooks section in an unexpected shape. Nothing was changed." % path)
    return s


def _backup(path):
    b = "%s.bak-%s" % (path, time.strftime("%Y%m%d%H%M%S"))
    n = 0
    while os.path.exists(b):
        n += 1
        b = "%s.bak-%s-%d" % (path, time.strftime("%Y%m%d%H%M%S"), n)
    shutil.copy2(path, b)
    return b


def cmd_check(a):
    _load_settings(a.settings)


def cmd_merge(a):
    ours = _read_json_object(a.hooks_json)
    if not ours or not isinstance(ours.get("hooks"), dict):
        raise Refuse("cannot read hooks from %s" % a.hooks_json)
    text = json.dumps(ours["hooks"]).replace("${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh", a.hook_path)
    new = json.loads(text)
    s = _load_settings(a.settings)
    existed = s is not None
    s = s or {}
    hooks = s.setdefault("hooks", {})
    added = []
    for ev, groups in new.items():
        cur = hooks.setdefault(ev, [])
        if any(_is_ours(h, a.hook_path) for g in cur if isinstance(g, dict)
               for h in (g.get("hooks") if isinstance(g.get("hooks"), list) else [])):
            continue
        cur.extend(groups)
        added.append(ev)
    if not added:
        print("Hooks already in %s; nothing changed." % a.settings)
        return
    bak = _backup(a.settings) if existed else None
    _atomic_write(a.settings, s)
    print("Added hooks (%s) to %s%s." % (", ".join(added), a.settings, "; backup %s" % bak if bak else ""))


def cmd_unmerge(a):
    s = _load_settings(a.settings)
    if not s or "hooks" not in s:
        print("No hooks in %s; nothing to remove." % a.settings)
        return
    hooks, removed = s["hooks"], 0
    for ev in list(hooks):
        groups, before = [], removed
        for g in hooks[ev]:
            inner = g.get("hooks") if isinstance(g, dict) and isinstance(g.get("hooks"), list) else None
            if inner is None:
                groups.append(g)
                continue
            keep = [h for h in inner if not _is_ours(h, a.hook_path)]
            removed += len(inner) - len(keep)
            if keep:
                g["hooks"] = keep
                groups.append(g)
            elif len(keep) == len(inner):
                groups.append(g)
        if groups:
            hooks[ev] = groups
        elif removed > before:
            del hooks[ev]
    if not removed:
        print("None of our hooks in %s; nothing changed." % a.settings)
        return
    if not hooks:
        del s["hooks"]
    bak = _backup(a.settings)
    _atomic_write(a.settings, s)
    print("Removed %d hook entries from %s; backup %s." % (removed, a.settings, bak))


def main(argv):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("config")
    c.add_argument("--user-dir", required=True)
    c.add_argument("--team", default="")
    c.add_argument("--key", default="")
    c.add_argument("--host", default="")
    c.add_argument("--email", default="")
    c.add_argument("--identity", choices=["hashed_email", "email"])
    c.add_argument("--company-marketplace", action="append", default=[])
    c.add_argument("--dry-run", action="store_true")
    for name in ("whoami", "hasteam"):
        sub.add_parser(name).add_argument("--user-dir", required=True)
    n = sub.add_parser("notice")
    n.add_argument("--user-dir", required=True)
    k = sub.add_parser("check")
    k.add_argument("--settings", required=True)
    for name in ("merge", "unmerge"):
        m = sub.add_parser(name)
        m.add_argument("--settings", required=True)
        m.add_argument("--hook-path", required=True)
        if name == "merge":
            m.add_argument("--hooks-json", required=True)
    a = p.parse_args(argv)
    try:
        {"config": cmd_config, "whoami": cmd_whoami, "hasteam": cmd_hasteam, "notice": cmd_notice, "check": cmd_check, "merge": cmd_merge, "unmerge": cmd_unmerge}[a.cmd](a)
    except Refuse as e:
        sys.stderr.write("install: %s\n" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
