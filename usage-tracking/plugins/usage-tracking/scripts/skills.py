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


def _plugin_entries(home):
    """{plugin: [(installPath, marketplace)]}. The marketplace is the part after "@" in the key."""
    out = {}
    try:
        plugins = load_json(os.path.join(home, ".claude", "plugins", "installed_plugins.json")).get("plugins")
        for key, entries in (plugins or {}).items():
            plugin, _, market = str(key).partition("@")
            for e in (entries if isinstance(entries, list) else []):
                ip = e.get("installPath") if isinstance(e, dict) else None
                if isinstance(ip, str) and ip:
                    out.setdefault(plugin, []).append((ip, market))
    except Exception:
        return {}
    return out


def origin_of(source, plugin="", market="", company=()):
    """Category label: personal, company, third_party or unknown. Not personal data."""
    if source == "user":
        return "personal"
    if source == "project":
        return "company"
    if source == "plugin":
        names = set(str(c).lower() for c in (company or ()) if isinstance(c, str))
        if (market and market.lower() in names) or (plugin and plugin.lower() in names):
            return "company"
        return "third_party"
    return "unknown"


def skills_index(project_dir, home=None, company=()):
    home = home or os.path.expanduser("~")
    found = []
    try:
        for name, p in _skill_dirs(os.path.join(home, ".claude", "skills")):
            found.append((name, p, "user", "personal"))
        for base in _project_skill_bases(project_dir, home):
            for name, p in _skill_dirs(base):
                found.append((name, p, "project", "company"))
        for plugin, entries in sorted(_plugin_entries(home).items()):
            for ip, market in entries:
                for name, p in _skill_dirs(os.path.join(ip, "skills"), plugin + ":"):
                    found.append((name, p, "plugin", origin_of("plugin", plugin, market, company)))
    except Exception:
        pass
    out = []
    for name, p, src, origin in found[:MAX_SKILLS]:
        h = _hash_file(p)
        if h:
            out.append({"name": clean_name(name), "hash": h, "source": src, "skill_origin": origin})
    out.sort(key=lambda s: (s["name"], s["source"]))
    return out


def lookup_full(name, project_dir, home, company=()):
    """Returns (hash, source, skill_origin) or (None, 'unknown', 'unknown')."""
    nope = (None, "unknown", "unknown")
    if not isinstance(name, str) or name != clean_name(name) or name.startswith(".") or ".." in name:
        return nope
    cands = []
    if ":" in name:
        plugin, skill = name.split(":", 1)
        if "/" in plugin or "/" in skill or not skill:
            return nope
        for ip, market in _plugin_entries(home).get(plugin, []):
            origin = origin_of("plugin", plugin, market, company)
            cands.append((os.path.join(ip, "skills", skill, "SKILL.md"), "plugin", origin))
            nope = (None, "plugin", origin)  # a plugin command, or a skill in a folder of another name
    elif "/" not in name:
        for base in _project_skill_bases(project_dir, home):
            cands.append((os.path.join(base, name, "SKILL.md"), "project", "company"))
        cands.append((os.path.join(home, ".claude", "skills", name, "SKILL.md"), "user", "personal"))
        for base in _project_skill_bases(project_dir, home):
            cands.append((os.path.join(os.path.dirname(base), "commands", name + ".md"), "project", "company"))
        cands.append((os.path.join(home, ".claude", "commands", name + ".md"), "user", "personal"))
    for p, src, origin in cands:
        h = _hash_file(p) if os.path.isfile(p) else None
        if h:
            return h, src, origin
    return nope


def lookup(name, project_dir, home):
    """Returns (hash, source) or (None, 'unknown')."""
    h, src, _origin = lookup_full(name, project_dir, home)
    return h, src


def resolve_skill(name, project_dir, home=None):
    h, _ = lookup(name, project_dir, home or os.path.expanduser("~"))
    return h, h is not None
