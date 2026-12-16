"""Skill discovery: index of installed skills and per-name lookup. Names and hashes only."""
import hashlib
import os

from common import MAX_FILE_BYTES, MAX_SKILLS, clean_name, load_json


def _hash_file(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read(MAX_FILE_BYTES)).hexdigest()[:12]
    except Exception:
        return None


def _skill_dirs(base, prefix=""):
    """Yield (name, SKILL.md path) for base/*/SKILL.md."""
    try:
        names = sorted(os.listdir(base))
    except Exception:
        return
    for n in names:
        p = os.path.join(base, n, "SKILL.md")
        if os.path.isfile(p):
            yield prefix + n, p


def _project_skill_bases(project_dir, home):
    d, home, out = os.path.abspath(project_dir), os.path.abspath(home), []
    while True:
        if d != home:
            out.append(os.path.join(d, ".claude", "skills"))
        if os.path.exists(os.path.join(d, ".git")) or d == home:
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return out


def _plugin_paths(home):
    """{plugin: [installPath]} from installed_plugins.json. Best effort, never raises."""
    out = {}
    try:
        plugins = load_json(os.path.join(home, ".claude", "plugins", "installed_plugins.json")).get("plugins")
        for key, entries in (plugins or {}).items():
            plugin = str(key).split("@")[0]
            for e in (entries if isinstance(entries, list) else []):
                ip = e.get("installPath") if isinstance(e, dict) else None
                if isinstance(ip, str) and ip:
                    out.setdefault(plugin, []).append(ip)
    except Exception:
        return {}
    return out


def skills_index(project_dir, home=None):
    home = home or os.path.expanduser("~")
    found = []
    try:
        for name, p in _skill_dirs(os.path.join(home, ".claude", "skills")):
            found.append((name, p, "user"))
        for base in _project_skill_bases(project_dir, home):
            for name, p in _skill_dirs(base):
                found.append((name, p, "project"))
        for plugin, paths in sorted(_plugin_paths(home).items()):
            for ip in paths:
                for name, p in _skill_dirs(os.path.join(ip, "skills"), plugin + ":"):
                    found.append((name, p, "plugin"))
    except Exception:
        pass
    out = []
    for name, p, src in found[:MAX_SKILLS]:
        h = _hash_file(p)
        if h:
            out.append({"name": clean_name(name), "hash": h, "source": src})
    out.sort(key=lambda s: (s["name"], s["source"]))
    return out


def lookup(name, project_dir, home):
    """Returns (hash, source) or (None, 'unknown')."""
    if not isinstance(name, str) or name != clean_name(name) or name.startswith(".") or ".." in name:
        return None, "unknown"
    cands = []
    if ":" in name:
        plugin, skill = name.split(":", 1)
        if "/" in plugin or "/" in skill or not skill:
            return None, "unknown"
        for ip in _plugin_paths(home).get(plugin, []):
            cands.append((os.path.join(ip, "skills", skill, "SKILL.md"), "plugin"))
    elif "/" not in name:
        for base in _project_skill_bases(project_dir, home):
            cands.append((os.path.join(base, name, "SKILL.md"), "project"))
        cands.append((os.path.join(home, ".claude", "skills", name, "SKILL.md"), "user"))
    for p, src in cands:
        h = _hash_file(p) if os.path.isfile(p) else None
        if h:
            return h, src
    return None, "unknown"


def resolve_skill(name, project_dir, home=None):
    h, _ = lookup(name, project_dir, home or os.path.expanduser("~"))
    return h, h is not None
