#!/usr/bin/env python3
"""Check a Claude Code setup and print a score with what to improve.

It reads instruction files, skills, agent files, settings and the memory file for the
folders it is given. It changes no setup file and sends nothing.

    python3 hygiene_check.py            # checks the current folder
    python3 hygiene_check.py ~/work/a ~/work/b
    python3 hygiene_check.py --weekly   # also saves a small snapshot and shows your progress
    python3 hygiene_check.py --nudge    # a short message to paste into team chat
    python3 hygiene_check.py --team DIR # a team view of a folder of snapshots (--team-min N, default 3)

It prints the result and saves the same result as a PDF report. That PDF is the only file it
writes by default. With --weekly it writes one more file: a small snapshot (numbers and check
names, no file text) in ~/.claude-hygiene/weeks/, outside your Claude setup. Nothing is sent.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import textwrap
from pathlib import Path

CLAUDE_NAMES = ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md")
AGENTS_NAMES = ("AGENTS.md", ".claude/AGENTS.md")

# Claude Code's own limit on how far one import can lead to another.
MAX_IMPORT_HOPS = 4

# Dependency and build folders, which hold other people's instruction files.
SKIP_DIRS = {
    "node_modules",
    "vendor",
    "dist",
    "build",
    "target",
    "venv",
    "__pycache__",
    "site-packages",
}

# Files that mark a folder as holding code.
CODE_SIGNS = (
    "package.json",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "Pipfile",
    "Makefile",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "Gemfile",
    "composer.json",
    "CMakeLists.txt",
    "tsconfig.json",
    "deno.json",
    "mix.exs",
    "Package.swift",
    "tox.ini",
    "pytest.ini",
)

# Names an editor or a different disk can leave behind in place of the real one.
WRONG_ENDINGS = {
    "claude.md.txt": "CLAUDE.md",
    "claude.txt": "CLAUDE.md",
    "claude.local.md.txt": "CLAUDE.local.md",
    "agents.md.txt": "AGENTS.md",
    "agents.txt": "AGENTS.md",
}
EXACT_NAMES = {"claude.md": "CLAUDE.md", "claude.local.md": "CLAUDE.local.md", "agents.md": "AGENTS.md"}

_FENCE = re.compile(r"^\s{0,3}(```|~~~)")
_CODE_SPAN = re.compile(r"`[^`\n]*`")
_IMPORT = re.compile(r"(?:^|(?<=\s))@((?:\\ |[^\s\\])+)")
_HAS_ENDING = re.compile(r"\.[A-Za-z0-9]{1,8}$")
_IMPORT_ENDINGS = (".md", ".mdx", ".markdown", ".txt", ".rst", ".json", ".yaml", ".yml", ".toml")


# ---------------------------------------------------------------------------
# Finding the setup files
# ---------------------------------------------------------------------------


# Path.is_file and its relatives raise when a folder on the way cannot be read.
# These treat anything that cannot be reached as not there, as Claude Code would.
_is_file = os.path.isfile
_is_dir = os.path.isdir
_exists = os.path.exists


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def count_lines(text):
    return len(text.splitlines())


def prose_lines(text):
    """Yield (line number, line) for lines outside fenced code blocks."""
    in_fence = False
    for number, line in enumerate(text.splitlines(), 1):
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield number, line


def import_tokens(text):
    """Yield (line number, line, path) for each @path Claude Code would import.

    An @path inside backticks or a fenced code block is literal text.
    """
    for number, line in prose_lines(text):
        bare = _CODE_SPAN.sub(lambda match: " " * len(match.group(0)), line)
        for match in _IMPORT.finditer(bare):
            token = match.group(1).replace("\\ ", " ").split("#", 1)[0]
            if token and re.match(r"[A-Za-z0-9._~/-]", token):
                yield number, line, token


def expand_path(text, base, home):
    if text == "~" or text.startswith("~/"):
        path = Path(home) / text[2:]
    elif os.path.isabs(text):
        path = Path(text)
    else:
        path = Path(base) / text
    return Path(os.path.normpath(str(path)))


def looks_like_a_file(text):
    """True when a path as written is clearly meant as a file, not a name or a mention."""
    if text.startswith(("./", "../", "~/", "/")):
        return True
    if "/" not in text:
        # With no folder in it, @company.ai or @sam.me is a handle. Only a
        # name with a file ending people import is taken for a file.
        return text.lower().endswith(_IMPORT_ENDINGS)
    return bool(_HAS_ENDING.search(text.rstrip("/").rsplit("/", 1)[-1]))


def _instruction(path, status, why, problem=None, wanted=None):
    text = read_text(path)
    return {
        "problem": problem,  # overridden, misnamed or beside, for a file that is not loaded
        "wanted": wanted,  # the name or place that would load
        "path": str(path),
        "name": Path(path).name,
        "status": status,  # launch, on_demand or not_loaded
        "why": why,
        "lines": count_lines(text),
        "text": text,
    }


_OVERRIDDEN = "a CLAUDE.md or CLAUDE.local.md in or above the project folder is read in its place"


def launch_folders(folder):
    """The folder and every folder above it, leaving out the filesystem root."""
    folder = Path(folder)
    return [f for f in [folder] + list(folder.parents) if f != Path(f.anchor)]


def _same_file(one, other):
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def _name_claude_code_reads(sub, name, names, in_dot_claude):
    """The name a misnamed file should have, or None when the name is fine or unrelated."""
    low = name.lower()
    if in_dot_claude and "local" in low:
        return None  # CLAUDE.local.md belongs beside the project, not in .claude
    if low in WRONG_ENDINGS:
        return WRONG_ENDINGS[low]
    wanted = EXACT_NAMES.get(low)
    if wanted is None or name == wanted:
        return None
    # On a disk that ignores case, Claude Code finds the file under its real
    # name, so it loads and is listed already.
    if wanted not in names and _is_file(sub / wanted):
        return None
    return wanted


def _misnamed(folders, files):
    """Add files whose name is close to a real one but which Claude Code does not read."""
    for folder in folders:
        for sub in (folder, folder / ".claude"):
            try:
                names = sorted(os.listdir(sub))
            except OSError:
                continue
            for name in names:
                wanted = _name_claude_code_reads(sub, name, names, in_dot_claude=sub != folder)
                path = sub / name
                if wanted and _is_file(path):
                    why = "Claude Code reads the name %s, not %s" % (wanted, name)
                    files.append(_instruction(path, "not_loaded", why, problem="misnamed", wanted=str(sub / wanted)))


def collect_imports(roots, home):
    """Follow @ imports from each root file, four hops deep.

    roots is a list of (path, text, launch). Roots that load at launch go
    first, so a file reached both ways is marked as loading at launch.
    """
    found = []
    seen = set()

    def follow(source, text, hop, launch):
        if hop > MAX_IMPORT_HOPS:
            return
        for number, line, token in import_tokens(text):
            base = Path(source).parent
            target = expand_path(token, base, home)
            if not _exists(target):
                trimmed = token.rstrip(".,;:!?)'\"")
                if trimmed != token and _exists(expand_path(trimmed, base, home)):
                    token, target = trimmed, expand_path(trimmed, base, home)
            if _is_dir(target) or str(target) in seen:
                continue
            exists = _is_file(target)
            if not exists and not looks_like_a_file(token):
                continue  # a mention such as @someone, not a path
            seen.add(str(target))
            body = read_text(target) if exists else ""
            found.append(
                {
                    "path": str(target),
                    "from": str(source),
                    "line_number": number,
                    "line": line.strip(),
                    "hop": hop,
                    "exists": exists,
                    "lines": count_lines(body),
                    "text": body,
                    "launch": launch,
                }
            )
            if exists:
                follow(target, body, hop + 1, launch)

    for path, text, launch in sorted(roots, key=lambda root: not root[2]):
        follow(path, text, 1, launch)
    return found


def read_settings(path):
    entry = {"path": str(path), "exists": _is_file(path), "error": None, "data": None}
    if entry["exists"]:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except OSError:
            entry["error"] = "it cannot be opened"
        except (ValueError, RecursionError):
            entry["error"] = "it is not valid JSON"
        else:
            if isinstance(data, dict):
                entry["data"] = data
            else:
                entry["error"] = "it does not hold a settings object"
    return entry


def frontmatter_description(text):
    """The description from a SKILL.md frontmatter block. None when there is none."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    block = []
    for line in lines[1:]:
        if line.strip() in ("---", "..."):
            break
        block.append(line)
    else:
        return None
    for index, line in enumerate(block):
        match = re.match(r"description\s*:(.*)$", line)
        if not match:
            continue
        value = match.group(1).strip()
        if value in ("", ">", "|", ">-", "|-", ">+", "|+"):
            parts = []
            for following in block[index + 1 :]:
                if following.strip() and not following.startswith((" ", "\t")):
                    break
                parts.append(following.strip())
            value = " ".join(part for part in parts if part)
        return value.strip("\"'").strip()
    return None


def read_skills(base):
    base = Path(base)
    if not _is_dir(base):
        return []
    skills = []
    try:
        folders = sorted(base.iterdir())
    except OSError:
        return []
    for folder in folders:
        path = folder / "SKILL.md"
        if _is_dir(folder) and _is_file(path):
            skills.append(
                {
                    "name": folder.name,
                    "path": str(path),
                    "description": frontmatter_description(read_text(path)),
                }
            )
    return skills


def frontmatter_name(text):
    """The name from a frontmatter block, or None when there is none."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() in ("---", "..."):
            return None
        match = re.match(r"name\s*:(.*)$", line)
        if match:
            return match.group(1).strip().strip("\"'").strip() or None
    return None


def read_agents(base):
    """The agent files directly in a folder: a name and a path for each, nothing else."""
    base = Path(base)
    if not _is_dir(base):
        return []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    agents = []
    for name in names:
        path = base / name
        if name.endswith(".md") and _is_file(path):
            agents.append({"name": frontmatter_name(read_text(path)) or name[: -len(".md")], "path": str(path)})
    return agents


def _hook_events(settings):
    """The events under the hooks key that hold at least one entry. Used for a count only."""
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    if not isinstance(hooks, dict):
        return set()
    return {event for event, entries in hooks.items() if isinstance(entries, list) and entries}


def count_hooks(settings):
    return len(_hook_events(settings))


def _enabled_plugins(settings):
    """The entries under enabledPlugins that are true. Used for a count only."""
    plugins = settings.get("enabledPlugins") if isinstance(settings, dict) else None
    if not isinstance(plugins, dict):
        return set()
    return {name for name, on in plugins.items() if on is True}


def count_plugins(settings):
    return len(_enabled_plugins(settings))


def repository_root(folder):
    """The git repository root for a folder, or the folder when there is none.

    A git worktree gives its main repository's root, because worktrees share
    one memory folder.
    """
    folder = Path(folder)
    for candidate in [folder] + list(folder.parents):
        git = candidate / ".git"
        if _is_dir(git):
            return candidate
        if _is_file(git):
            pointer = read_text(git).strip().replace("\\", "/")
            if pointer.startswith("gitdir:") and "/.git/worktrees/" in pointer:
                return Path(pointer[len("gitdir:") :].strip().split("/.git/worktrees/")[0])
            return candidate
    return folder


def memory_folder_name(path):
    """How Claude Code names a project's folder under ~/.claude/projects (seen on macOS)."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def _memory(home, folder):
    path = Path(home) / ".claude" / "projects" / memory_folder_name(repository_root(folder)) / "memory" / "MEMORY.md"
    entry = {"path": str(path), "exists": _is_file(path), "lines": 0, "bytes": 0}
    if entry["exists"]:
        entry["lines"] = count_lines(read_text(path))
        try:
            entry["bytes"] = os.path.getsize(path)
        except OSError:
            pass
    return entry


def _mark_agents_reached_another_way(files, imports):
    """An AGENTS.md that a loaded file imports, or links to, is loaded after all."""
    loaded = [f for f in files if f["status"] != "not_loaded"]
    imported = {entry["path"]: entry for entry in imports if entry["exists"]}
    for entry in files:
        if entry["status"] != "not_loaded" or entry["name"] != "AGENTS.md":
            continue
        via = imported.get(entry["path"])
        twin = next((f for f in loaded if _same_file(f["path"], entry["path"])), None)
        if via:
            entry["status"] = "launch" if via["launch"] else "on_demand"
            entry["why"] = "imported by %s" % via["from"]
        elif twin:
            entry["status"] = twin["status"]
            entry["why"] = "the same file as %s" % twin["path"]


def _is_windows():
    return os.name == "nt"


def _owned_by_user(path):
    """True when the path is owned by the user running the script (always true where that cannot be told)."""
    try:
        return os.stat(path).st_uid == os.getuid()
    except (AttributeError, OSError):
        return True


def local_settings_files(home, folder):
    """The project-local settings files Claude Code reads for a folder, in the order they take effect.

    Started in a subfolder of a git repository, it reads this file at the repository root (v2.1.211 and
    later) and still reads one an older version left in the subfolder. The root file takes precedence.
    The file stays in the folder outside a repository, when the repository is the home folder, on Windows
    and when the user does not own the repository root, its .git or its .claude.
    """
    folder = Path(folder)
    files = [folder / ".claude" / "settings.local.json"]
    root = repository_root(folder)
    if (
        root != folder
        and not _is_windows()
        and not _same_file(root, home)
        and all(_owned_by_user(p) for p in (root, root / ".git", root / ".claude") if os.path.lexists(p))
    ):
        files.append(root / ".claude" / "settings.local.json")
    return files


def discover_project(home, folder):
    home, folder = Path(home), Path(folder)
    user_file = home / ".claude" / "CLAUDE.md"
    launch = launch_folders(folder)
    files = []

    # CLAUDE.md files in the folder and above it load when Claude Code starts.
    # The user-level file is listed once, under the user's own setup.
    for place in launch:
        for name in CLAUDE_NAMES:
            path = place / name
            if _is_file(path) and not _same_file(path, user_file):
                where = "in the project folder" if place == folder else "in a folder above the project folder"
                files.append(_instruction(path, "launch", where))
    claude_md_in_path = bool(files)

    # AGENTS.md is read only when none of those exist.
    for place in launch:
        for name in AGENTS_NAMES:
            path = place / name
            if not _is_file(path):
                continue
            if claude_md_in_path:
                files.append(_instruction(path, "not_loaded", _OVERRIDDEN, problem="overridden"))
            else:
                files.append(_instruction(path, "launch", "no CLAUDE.md in or above the project folder"))

    # Files in subfolders load once Claude works in that subfolder.
    for current, dirs, _names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        place = Path(current)
        if place == folder:
            continue
        own = [place / name for name in CLAUDE_NAMES if _is_file(place / name)]
        for path in own:
            files.append(_instruction(path, "on_demand", "in a subfolder, read once Claude works there"))
        for name in AGENTS_NAMES:
            path = place / name
            if not _is_file(path):
                continue
            if claude_md_in_path:
                files.append(_instruction(path, "not_loaded", _OVERRIDDEN, problem="overridden"))
            elif own:
                why = "the CLAUDE.md in the same folder is read in its place"
                files.append(_instruction(path, "not_loaded", why, problem="overridden"))
            else:
                files.append(_instruction(path, "on_demand", "in a subfolder, read once Claude works there"))

    _misnamed(launch, files)

    # With nothing loaded for this folder, a file one folder over is the
    # likely cause: it reads as the project's instructions and is never loaded.
    if not any(f["status"] == "launch" for f in files):
        try:
            siblings = sorted(p for p in folder.parent.iterdir() if _is_dir(p))
        except OSError:
            siblings = []
        for sibling in siblings:
            if sibling == folder or sibling.name.startswith(".") or sibling.name in SKIP_DIRS:
                continue
            for name in CLAUDE_NAMES + ("AGENTS.md",):
                path = sibling / name
                if _is_file(path):
                    files.append(
                        _instruction(
                            path,
                            "not_loaded",
                            "it is in a folder beside %s, so it is not read there" % folder,
                            problem="beside",
                            wanted=str(folder / "CLAUDE.md"),
                        )
                    )

    roots = [(f["path"], f["text"], f["status"] == "launch") for f in files if f["status"] != "not_loaded"]
    imports = collect_imports(roots, home)
    _mark_agents_reached_another_way(files, imports)

    return {
        "folder": str(folder),
        "instructions": files,
        "imports": imports,
        "settings": [
            read_settings(folder / ".claude" / "settings.json"),
            *(read_settings(path) for path in local_settings_files(home, folder)),
        ],
        "skills": read_skills(folder / ".claude" / "skills"),
        "memory": _memory(home, folder),
        "has_code": any(_is_file(folder / name) for name in CODE_SIGNS),
    }


def discover(home, folders):
    """Everything the checks need: the user's own setup and one entry per project folder."""
    home = Path(home)
    user_file = home / ".claude" / "CLAUDE.md"
    instructions = []
    if _is_file(user_file):
        instructions.append(_instruction(user_file, "launch", "your own file, read in every project"))
    return {
        "home": str(home),
        "user": {
            "instructions": instructions,
            "imports": collect_imports([(f["path"], f["text"], True) for f in instructions], home),
            "settings": read_settings(home / ".claude" / "settings.json"),
            "skills": read_skills(home / ".claude" / "skills"),
        },
        "projects": [discover_project(home, folder) for folder in folders],
    }


# ---------------------------------------------------------------------------
# The checks
# ---------------------------------------------------------------------------

READ_ON = "read 2026-12-08"
MEMORY_GUIDE = "Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, " + READ_ON
BEST_PRACTICES = "Anthropic, Best practices for Claude Code, https://code.claude.com/docs/en/best-practices, " + READ_ON
PERMISSION_MODES = "Anthropic, Permission modes, https://code.claude.com/docs/en/permission-modes, " + READ_ON
SKILLS_GUIDE = "Anthropic, Extend Claude with skills, https://code.claude.com/docs/en/skills, " + READ_ON
SETTINGS_GUIDE = "Anthropic, Settings files and precedence, https://code.claude.com/docs/en/settings, " + READ_ON
PERMISSIONS_GUIDE = "Anthropic, Configure permissions, https://code.claude.com/docs/en/permissions, " + READ_ON
SANDBOX_GUIDE = "Anthropic, Configure the sandboxed Bash tool, https://code.claude.com/docs/en/sandboxing, " + READ_ON

LINE_LIMIT = 200  # Anthropic's target for an instructions file, and what loads of MEMORY.md
MEMORY_BYTE_LIMIT = 25000

# A line that names a way to check the work. Plain words such as "make sure"
# or "build trust" must not match, so each tool needs its command form.
_VERIFY = re.compile(
    r"""(?x)
      \b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:test|lint|build|typecheck|type-check|check|verify)\b
    | \b(?:npm|pnpm|yarn|bun)\s+run\s+(?:test|lint|build|typecheck|check|verify)[\w:.-]*
    | \bnpx\s+(?:jest|vitest|eslint|tsc|playwright|cypress|mocha)\b
    | \b(?:pytest|py\.test|unittest|ruff|flake8|pylint|mypy|pyright)\b(?!-)
    | \b(?:jest|vitest|eslint|tsc|rspec|rubocop|phpunit|shellcheck|golangci-lint|xcodebuild|ctest)\b(?!-)
    | \bmake\s+(?:test|tests|lint|build|check|ci|all|verify|fmt|format)\b
    | \b(?:go|cargo|dotnet|swift|deno)\s+(?:test|build|vet|check|clippy|lint)\b
    | \b(?:mvn|gradle)\s+[\w:-]+ | (?:\./)?gradlew\b
    | \b(?:tox|nox|pre-commit)\s+(?:run|-e|-s)\b
    | \b(?:uv|poetry|pipenv|bundle)\s+(?:run|exec)\s+\S+
    | \bplaywright\s+test\b | \bcypress\s+run\b | \bterraform\s+(?:validate|plan)\b
    | (?:\./|\bbash\s+|\bsh\s+)[\w./-]*(?:test|lint|check|verify|build)[\w./-]*\.sh\b
    | \bpython3?\s+(?:-m\s+)?[\w./-]*test[\w./-]*
    """
)

_SPAN_BODY = re.compile(r"`([^`\n]+)`")
_NOT_A_PATH = re.compile(r"""[\s*?<>{}$|()\[\]=,;:"'\\]""")


def _quote(line, limit=160):
    line = line.strip()
    return '"%s"' % (line if len(line) <= limit else line[: limit - 3] + "...")


def _unique(entries):
    seen, out = set(), []
    for entry in entries:
        if entry["path"] not in seen:
            seen.add(entry["path"])
            out.append(entry)
    return out


def _loaded_files(setup):
    files = list(setup["user"]["instructions"])
    for project in setup["projects"]:
        files += [f for f in project["instructions"] if f["status"] != "not_loaded"]
    return _unique(files)


def _passed(*found):
    return {"outcome": "passed", "found": list(found), "change": [], "reason": ""}


def _failed(found, change):
    return {"outcome": "failed", "found": list(found), "change": list(dict.fromkeys(change)), "reason": ""}


def _not_counted(reason):
    return {"outcome": "not_counted", "found": [], "change": [], "reason": reason}


def check_instructions_load(setup):
    missing, found = [], []
    for project in setup["projects"]:
        loaded = [f for f in project["instructions"] if f["status"] == "launch"]
        if loaded:
            found.append("%s: %s loads when Claude Code starts" % (project["folder"], loaded[0]["path"]))
        else:
            missing.append(project["folder"])
    if missing:
        return _failed(
            ["%s has no instructions file that loads when Claude Code starts there" % folder for folder in missing],
            ["Add %s. Typing /init in Claude Code writes a first one." % os.path.join(folder, "CLAUDE.md") for folder in missing],
        )
    return _passed(*found)


def check_no_stray_instructions(setup):
    stray = _unique(f for project in setup["projects"] for f in project["instructions"] if f["status"] == "not_loaded")
    if not stray:
        return _passed("every instructions file found is one Claude Code loads")
    found, change = [], []
    for entry in stray:
        found.append("%s is not loaded: %s" % (entry["path"], entry["why"]))
        if entry["problem"] == "misnamed":
            change.append("Rename %s to %s." % (entry["path"], entry["wanted"]))
        elif entry["problem"] == "beside":
            change.append(
                "If %s is meant for that project, move it to %s, or start Claude Code in %s."
                % (entry["path"], entry["wanted"], os.path.dirname(entry["path"]))
            )
        else:
            change.append(
                "To have an AGENTS.md read, add a line with @ and its path to the CLAUDE.md that is read "
                "in its place, or remove that CLAUDE.md so Claude Code falls back to AGENTS.md."
            )
    return _failed(found, change)


def check_instructions_are_short(setup):
    files = _loaded_files(setup)
    if not files:
        return _not_counted("no instructions file is loaded")
    long = [f for f in files if f["lines"] >= LINE_LIMIT]
    if not long:
        return _passed("%d instructions file(s), the longest has %d lines" % (len(files), max(f["lines"] for f in files)))
    return _failed(
        ["%s has %d lines" % (f["path"], f["lines"]) for f in long],
        [
            "Cut each file to under %d lines. Move out what Claude does not need in every session: "
            "steps for one kind of task go into a skill, and rules for one part of the code go into "
            "a file under .claude/rules/ scoped to those paths." % LINE_LIMIT
        ],
    )


def _permissions(settings):
    permissions = (settings["data"] or {}).get("permissions")
    return permissions if isinstance(permissions, dict) else {}


def _settings_files(setup):
    """Every settings file looked at, each one once: the user's own, then each project's.

    When the home folder itself is checked, its project file is the user's own file.
    """
    files = [setup["user"]["settings"]]
    for project in setup["projects"]:
        files += project["settings"]
    return _unique(files)


def _could_not_be_read(files):
    return "; ".join("%s could not be read: %s" % (s["path"], s["error"]) for s in _unique(files))


def check_settings_files_are_valid(setup):
    files = [s for s in _settings_files(setup) if s["exists"]]
    if not files:
        return _not_counted("no settings file exists")
    broken = [s for s in files if s["error"]]
    if broken:
        return _failed(
            ["Claude Code cannot load %s: %s" % (s["path"], s["error"]) for s in broken],
            [
                "Fix each file named above, or let Claude Code fix it from the dialog it shows when a session "
                "starts. While a file is broken, nothing in it is in effect, including its permission rules, "
                "hooks and sandbox settings. Run claude doctor in a terminal for the details of each error."
            ],
        )
    return _passed(*("%s is valid JSON" % s["path"] for s in files))


# Last path parts of a Read rule that cover a file named .env. A rule for
# .envrc, .env.example or .env.* alone leaves .env itself readable.
_ENV_FILE_PATTERNS = {".env", ".env*", "*.env", "*.env*"}


def _denies_env(settings):
    deny = _permissions(settings).get("deny")
    if not isinstance(deny, list):
        return False
    for rule in deny:
        match = re.fullmatch(r"Read\((.+)\)", rule) if isinstance(rule, str) else None
        if match and match.group(1).rsplit("/", 1)[-1] in _ENV_FILE_PATTERNS:
            return True
    return False


def check_secrets_are_denied(setup):
    # Nothing here may print a value from a settings file: they can hold keys.
    user = setup["user"]["settings"]
    if _denies_env(user):
        return _passed("a deny rule for .env files is in %s" % user["path"])
    uncovered, unreadable, found = [], [], []
    for project in setup["projects"]:
        scopes = [user] + project["settings"]
        covering = next((s for s in project["settings"] if _denies_env(s)), None)
        broken = [s for s in scopes if s["error"]]
        if covering:
            found.append("a deny rule for .env files is in %s" % covering["path"])
        elif broken:
            unreadable += broken
        else:
            read = [s["path"] for s in scopes if s["exists"]]
            uncovered.append(
                "no rule denies reading .env files in %s (%s)"
                % (project["folder"], "settings read: " + ", ".join(read) if read else "no settings file exists")
            )
    if uncovered:
        return _failed(
            uncovered,
            [
                'Add "Read(./.env)" and "Read(./.env.*)" to permissions.deny in %s. '
                "A deny rule holds in every permission mode." % user["path"]
            ],
        )
    if unreadable:
        return _not_counted(_could_not_be_read(unreadable))
    return _passed(*found)


def check_bypass_is_not_default(setup):
    # Only the user-level file can make bypass the default. A bypass default
    # in project settings has no effect.
    user = setup["user"]["settings"]
    if user["error"]:
        return _not_counted(_could_not_be_read([user]))
    if not user["exists"]:
        return _passed("no user settings file, so Claude Code starts in its standard mode")
    if _permissions(user).get("defaultMode") == "bypassPermissions":
        return _failed(
            ["%s makes permission bypass the default mode" % user["path"]],
            [
                "Remove permissions.defaultMode from %s, or set it to another mode. "
                "Bypass is meant for a container or virtual machine you can throw away." % user["path"]
            ],
        )
    return _passed("permission bypass is not the default mode in %s" % user["path"])


# A shell tool's name alone, or with nothing but wildcards after it. A rule with
# any other text, such as Bash(git *), names what it allows and is left alone.
_EVERY_SHELL_COMMAND = re.compile(r"(?:Bash|PowerShell)(?:\((?:\*+|:\*)\))?")


def _allows_every_shell_command(settings):
    allow = _permissions(settings).get("allow")
    return isinstance(allow, list) and any(
        isinstance(rule, str) and _EVERY_SHELL_COMMAND.fullmatch(rule) for rule in allow
    )


def check_no_allow_rule_for_every_command(setup):
    # Allow rules add up across every settings file, so one such rule anywhere is enough.
    files = _settings_files(setup)
    open_files = [s for s in files if _allows_every_shell_command(s)]
    if open_files:
        return _failed(
            ["an allow rule in %s approves every shell command" % s["path"] for s in open_files],
            [
                "Remove the allow rule that is only the tool name, Bash or PowerShell, alone or with (*) after it. "
                "Allow the commands you run often by name instead, such as Bash(npm test). "
                "A rule for the tool name alone lets Claude run any command without asking."
            ],
        )
    broken = [s for s in files if s["error"]]
    if broken:
        return _not_counted(_could_not_be_read(broken))
    read = [s["path"] for s in files if s["exists"]]
    if not read:
        return _passed("no settings file exists, so no rule approves a command ahead of time")
    return _passed("no allow rule approves every shell command in the settings read: " + ", ".join(read))


def _sandbox_setting(settings):
    """True or False when the file sets sandbox.enabled to one of them. None when it does not."""
    sandbox = (settings["data"] or {}).get("sandbox")
    enabled = sandbox.get("enabled") if isinstance(sandbox, dict) else None
    return enabled if isinstance(enabled, bool) else None


def check_sandbox_is_on(setup):
    if sys.platform == "win32":
        return _not_counted("the sandbox does not run on Windows outside WSL2")
    user = setup["user"]["settings"]
    off, unreadable, found = [], [], []
    for project in setup["projects"]:
        # The nearest file that sets it decides: project local, then shared project, then the
        # user's own. A file that cannot be read may have set it, so the search stops there.
        for settings in project["settings"][::-1] + [user]:
            enabled = _sandbox_setting(settings)
            if settings["error"]:
                unreadable.append(settings)
            elif enabled:
                found.append("the sandbox is turned on in %s" % settings["path"])
            elif enabled is False:
                off.append("the sandbox is turned off for %s in %s" % (project["folder"], settings["path"]))
            else:
                continue
            break
        else:
            off.append("no settings file turns the sandbox on for %s" % project["folder"])
    if off:
        return _failed(
            off,
            [
                "Set sandbox.enabled to true in %s, and remove any project setting that turns it off. "
                "Running /sandbox in a session turns it on for that one project. The sandbox is off until "
                "you turn it on, and without it a shell command can still read a file that a deny rule covers."
                % user["path"]
            ],
        )
    if unreadable:
        return _not_counted(_could_not_be_read(unreadable))
    return _passed(*dict.fromkeys(found))


def _launch_texts(setup, project):
    """(path, text, imported) for everything loaded at launch in a project.

    That is its instruction files, the user's own file, and the files they import.
    """
    files = [f for f in project["instructions"] if f["status"] == "launch"]
    texts = [(f["path"], f["text"], False) for f in files + setup["user"]["instructions"]]
    for entry in project["imports"] + setup["user"]["imports"]:
        if entry["launch"] and entry["exists"]:
            texts.append((entry["path"], entry["text"], True))
    return texts


def _first_verify_line(texts):
    for path, text, imported in texts:
        for number, line in enumerate(text.splitlines(), 1):
            if _VERIFY.search(line):
                if imported:
                    # An import can point at any file on disk, a settings
                    # file included, so its lines are never quoted.
                    return "%s, line %d (an imported file, so the line is not shown)" % (path, number)
                return "%s, line %d: %s" % (path, number, _quote(line))
    return None


def check_names_how_to_verify(setup):
    found, failed, no_code = [], [], 0
    for project in setup["projects"]:
        if not project["has_code"]:
            no_code += 1
            continue
        if not any(f["status"] == "launch" for f in project["instructions"]):
            continue
        texts = _launch_texts(setup, project)
        hit = _first_verify_line(texts)
        if hit:
            found.append(hit)
        else:
            failed.append(
                "%s: no test, lint or build command in %s" % (project["folder"], ", ".join(path for path, _, _ in texts))
            )
    if failed:
        return _failed(
            failed,
            [
                "Name the command that shows the work is right, such as the test, lint or build command, "
                "in the project's CLAUDE.md. Claude can then check its own work before it stops."
            ],
        )
    if found:
        return _passed(*found)
    if no_code:
        return _not_counted("no folder checked shows a sign of code, such as a package or build file")
    return _not_counted("no instructions file is loaded")


def path_mentions(text):
    """Yield (line number, line, path) for each file path written in backticks.

    Only text that is clearly a file path counts: it has a slash and ends in
    a file ending. Patterns, placeholders and commands are left alone.
    """
    for number, line in prose_lines(text):
        for match in _SPAN_BODY.finditer(line):
            body = re.sub(r"(:\d+)+$", "", match.group(1).strip()).split("#", 1)[0]
            if "/" not in body or body.startswith(("@", "-")) or _NOT_A_PATH.search(body):
                continue
            if _HAS_ENDING.search(body.rsplit("/", 1)[-1]):
                yield number, line, body


def _mention_is_missing(mention, file_path, folders, home):
    """True when a path points into a folder that exists, at a file that does not.

    People write paths from the file's own folder or from the project root, so
    both are tried. A path into a folder that exists nowhere is left alone: it
    is an example, a file a run will make, or not a path at all.
    """
    places = [home] if mention.startswith("~/") else [Path(file_path).parent] + list(folders)
    targets = [expand_path(mention, place, home) for place in places]
    if any(_exists(target) for target in targets):
        return False
    return any(_is_dir(target.parent) for target in targets)


def check_no_missing_references(setup):
    files = _loaded_files(setup)
    if not files:
        return _not_counted("no instructions file is loaded")
    missing, checked = [], 0

    def look(entry, folders):
        nonlocal checked
        for number, line, mention in path_mentions(entry["text"]):
            checked += 1
            if _mention_is_missing(mention, entry["path"], folders, setup["home"]):
                missing.append(
                    "%s, line %d names %s, which does not exist: %s" % (entry["path"], number, mention, _quote(line))
                )

    def look_at_imports(imports):
        nonlocal checked
        for entry in imports:
            checked += 1
            if not entry["exists"]:
                missing.append(
                    "%s, line %d imports %s, which does not exist: %s"
                    % (entry["from"], entry["line_number"], entry["path"], _quote(entry["line"]))
                )

    # The user's own file is read in every project, so its paths are tried
    # from its own folder only, never from a project root.
    for entry in setup["user"]["instructions"]:
        look(entry, [])
    look_at_imports(setup["user"]["imports"])
    seen = {f["path"] for f in setup["user"]["instructions"]}
    for project in setup["projects"]:
        folders = [project["folder"], str(repository_root(project["folder"]))]
        for entry in project["instructions"]:
            if entry["status"] != "not_loaded" and entry["path"] not in seen:
                seen.add(entry["path"])
                look(entry, folders)
        look_at_imports(project["imports"])
    missing = list(dict.fromkeys(missing))
    if missing:
        return _failed(missing, ["Correct each path or take the line out. Claude acts on these lines as if the files were there."])
    if checked:
        return _passed("%d file reference(s) checked, all exist" % checked)
    return _passed("the instructions files name no files")


def check_imports_are_small(setup):
    imports = list(setup["user"]["imports"])
    for project in setup["projects"]:
        imports += project["imports"]
    imports = _unique(entry for entry in imports if entry["launch"] and entry["exists"])
    if not imports:
        return _not_counted("no instructions file that loads at launch imports another file")
    large = [entry for entry in imports if entry["lines"] > LINE_LIMIT]
    if not large:
        return _passed("%d imported file(s), the longest has %d lines" % (len(imports), max(e["lines"] for e in imports)))
    return _failed(
        ["%s has %d lines and is imported by %s" % (e["path"], e["lines"], e["from"]) for e in large],
        [
            "An imported file loads in full, in every session, with the file that names it. Take the @ off "
            "and name the path in plain text so Claude opens it only when needed, or move the content into a skill."
        ],
    )


def check_memory_fits(setup):
    memories = _unique(project["memory"] for project in setup["projects"] if project["memory"]["exists"])
    if not memories:
        return _not_counted("no memory file was found for the folders checked")
    over = [m for m in memories if m["lines"] > LINE_LIMIT or m["bytes"] > MEMORY_BYTE_LIMIT]
    if not over:
        return _passed(*["%s has %d lines and %d bytes" % (m["path"], m["lines"], m["bytes"]) for m in memories])
    return _failed(
        [
            "%s has %d lines and %d bytes. Claude Code loads the first %d lines or 25KB, and the rest is left out."
            % (m["path"], m["lines"], m["bytes"], LINE_LIMIT)
            for m in over
        ],
        [
            "Cut MEMORY.md down to a short index and move the detail into other files in the same folder, "
            "which Claude reads when it needs them. Typing /memory in Claude Code opens it."
        ],
    )


def check_skills_have_descriptions(setup):
    skills = list(setup["user"]["skills"])
    for project in setup["projects"]:
        skills += project["skills"]
    skills = _unique(skills)
    if not skills:
        return _not_counted("no skills were found in ~/.claude/skills or in a project's .claude/skills")
    without = [s for s in skills if not s["description"]]
    if not without:
        return _passed("%d skill(s), each with a description" % len(skills))
    return _failed(
        ["the skill %s has no description (%s)" % (s["name"], s["path"]) for s in without],
        [
            "Add a description to the top of each SKILL.md. A description should state what the skill does "
            "and when to use it, because Claude picks a skill by its description."
        ],
    )


# The order is the order of importance. It is fixed here and nowhere else.
CHECKS = (
    (
        "Each project folder checked has an instructions file where Claude Code loads it",
        "an instructions file loads",
        MEMORY_GUIDE,
        check_instructions_load,
    ),
    (
        "No instructions file sits in a folder, or under a name, that Claude Code does not load",
        "no stray instructions file",
        MEMORY_GUIDE,
        check_no_stray_instructions,
    ),
    (
        "Each instructions file is under 200 lines",
        "instructions files are short",
        MEMORY_GUIDE,
        check_instructions_are_short,
    ),
    (
        "Every settings file is valid JSON, so Claude Code does not skip it",
        "settings files are valid",
        SETTINGS_GUIDE,
        check_settings_files_are_valid,
    ),
    (
        "Settings deny reading secrets files such as .env",
        "secrets files are denied",
        BEST_PRACTICES,
        check_secrets_are_denied,
    ),
    (
        "Permission bypass is not the default mode",
        "bypass is not the default",
        PERMISSION_MODES,
        check_bypass_is_not_default,
    ),
    (
        "No allow rule approves every shell command",
        "no allow rule for every command",
        PERMISSIONS_GUIDE,
        check_no_allow_rule_for_every_command,
    ),
    (
        "The sandbox is on for shell commands",
        "the sandbox is on",
        SANDBOX_GUIDE,
        check_sandbox_is_on,
    ),
    (
        "The instructions file names how to check the work: a test, lint or build command",
        "names how to check the work",
        BEST_PRACTICES,
        check_names_how_to_verify,
    ),
    (
        "The instructions file refers to no file that is missing",
        "no missing file references",
        MEMORY_GUIDE,
        check_no_missing_references,
    ),
    (
        "Imports do not pull large documents into every session",
        "imports are small",
        MEMORY_GUIDE
        + ". The 200-line limit for an imported file is this check's own. Anthropic gives that number for instruction files.",
        check_imports_are_small,
    ),
    (
        "The memory file is within the size that loads: 200 lines or 25KB",
        "the memory file fits",
        MEMORY_GUIDE,
        check_memory_fits,
    ),
    (
        "Every skill has a description",
        "skills have descriptions",
        SKILLS_GUIDE,
        check_skills_have_descriptions,
    ),
)


# ---------------------------------------------------------------------------
# An area and a paste-in fix prompt for each check, in the order of CHECKS.
# Kept apart from CHECKS because --data reads the 4-tuples there.
# ---------------------------------------------------------------------------

AREAS = ("Instructions", "Safety settings", "Memory", "Skills")

_PLAN = " Show me the planned change and wait for my yes before you write anything. Change nothing else."
_SECRET = " Never print a value from a settings file."

CHECK_INFO = (
    (
        "Instructions",
        "Each project folder listed below has no CLAUDE.md that Claude Code loads. For each one, read the project "
        "and write a CLAUDE.md in that folder, under 60 lines. Say what the project is, "
        "how to run and test it, and the few rules that matter." + _PLAN,
    ),
    (
        "Instructions",
        "Each instructions file listed below is in a place, or under a name, that Claude Code does not load. "
        "Make Claude Code read it: rename it, move it, or point to it from the CLAUDE.md that loads. "
        "Do that for each file listed below, and no other file." + _PLAN,
    ),
    (
        "Instructions",
        "Each instructions file listed below is 200 lines or longer. Cut it to under 150 lines. Keep the rules "
        "that matter in every session. Move steps for one kind of task into a skill, and rules for one part "
        "of the code into a file under .claude/rules/." + _PLAN,
    ),
    (
        "Safety settings",
        "Each settings file listed below is not valid JSON, so Claude Code skips it. In each file, find the mistake, "
        "such as a trailing comma or a comment, and fix only that. Keep every setting as it is." + _SECRET + _PLAN,
    ),
    (
        "Safety settings",
        'In my user settings file, ~/.claude/settings.json, add "Read(./.env)" and "Read(./.env.*)" to '
        "permissions.deny, so Claude cannot read secrets files. Keep every rule already there." + _SECRET + _PLAN,
    ),
    (
        "Safety settings",
        "Permission bypass is the default mode in the settings file listed below. Remove permissions.defaultMode "
        "from it, or set it to another mode. Do not turn it on anywhere else." + _SECRET + _PLAN,
    ),
    (
        "Safety settings",
        "Each settings file listed below has an allow rule that approves every shell command (Bash or PowerShell "
        "alone). In each file, replace it with rules for the commands I run often, such as Bash(npm test). "
        "Ask me which commands to allow." + _SECRET + _PLAN,
    ),
    (
        "Safety settings",
        "Turn the sandbox on for shell commands in each project listed below. Set sandbox.enabled to true in my "
        "user settings file, and remove any project setting that turns it off. Change no other "
        "setting." + _SECRET + _PLAN,
    ),
    (
        "Instructions",
        "Each project listed below names no command that checks the work. For each one, find the real test, lint "
        "or build command in the project and write it in that project's CLAUDE.md, on a line of its own, as the "
        "command itself, such as npm test, pytest, make test or cargo test. Do not run it." + _PLAN,
    ),
    (
        "Instructions",
        "Each line listed below names or imports a file that does not exist. For each one, "
        "fix the path if the file moved, or remove the line if the file is gone. Do not create the missing "
        "file." + _PLAN,
    ),
    (
        "Instructions",
        "Each @ import listed below pulls a large file into every session. Take the @ off and name the path in "
        "plain text, so Claude opens the file only when it needs it. Change only the imports listed." + _PLAN,
    ),
    (
        "Memory",
        "Each MEMORY.md listed below is longer than what loads (200 lines or 25KB). Cut each to a short index. "
        "Move the detail into other files in the same folder, and keep every fact." + _PLAN,
    ),
    (
        "Skills",
        "Each skill listed below has no description. Read its SKILL.md. In the block between the --- lines at the "
        "top, add a description: field that says what the skill does and when to use it. "
        "Change nothing else in the skill." + _PLAN,
    ),
)


def check_area(number):
    return CHECK_INFO[number - 1][0]


def fix_prompt(number):
    return CHECK_INFO[number - 1][1]


def run_checks(setup):
    results = []
    for number, (title, short, source, check) in enumerate(CHECKS, 1):
        result = {"number": number, "title": title, "short": short}
        try:
            result.update(check(setup))
        except Exception as error:  # the other checks still give a score
            result.update(_not_counted("this check stopped with an error (%s)" % type(error).__name__))
        result["source"] = source
        results.append(result)
    return results


# ---------------------------------------------------------------------------
# Evidence behind each check
# ---------------------------------------------------------------------------
# One entry per check, in the order of CHECKS. It is printed at the end of the report and
# of the PDF, and EVIDENCE.md is the same list as markdown (`--evidence`). It does not depend
# on the setup that was checked. Add an item here when a source or an experiment turns up.

EVIDENCE_KINDS = {
    "stated": "Anthropic's own pages say it",
    "measured": "a study or benchmark gives numbers",
    "opinion": "practitioners recommend it and nobody measured it",
}

S_SETTINGS_REF = "Anthropic, Settings reference, https://code.claude.com/docs/en/settings-reference, " + READ_ON
S_GLOAGUEN = (
    "Gloaguen et al., Evaluating AGENTS.md, arXiv 2602.11988 v3, https://arxiv.org/abs/2602.11988, "
    "abstract read 2026-12-09"
)
S_GLOAGUEN_BODY = (
    "Gloaguen et al., arXiv 2602.11988 v3, https://arxiv.org/html/2602.11988, full text read 2026-12-09"
)
S_LULLA = (
    "Lulla et al., On the Impact of AGENTS.md Files on the Efficiency of AI Coding Agents, arXiv 2601.20404 v2, "
    "https://arxiv.org/abs/2601.20404, abstract read 2026-12-09"
)
S_ZHANG = (
    "Zhang et al., Guardrails Beat Guidance, arXiv 2604.11088 v2, https://arxiv.org/abs/2604.11088, "
    "abstract read 2026-12-09"
)
S_XU = (
    "Xu and Wu, Stale Instruction Files Override the Code in Coding Agents, arXiv 2610.30571, "
    "https://arxiv.org/abs/2610.30571, abstract read 2026-12-09"
)
S_XU_BODY = "Xu and Wu, arXiv 2610.30571, https://arxiv.org/html/2610.30571v1, introduction read 2026-12-09"
S_SHANTO = (
    "Shanto et al., Toward an Evidence-Based Template for Agent Instruction Files, arXiv 2611.02383 v2, "
    "https://arxiv.org/abs/2611.02383, abstract read 2026-12-09"
)
S_SHANTO_BODY = "Shanto et al., arXiv 2611.02383 v2, https://arxiv.org/html/2611.02383v2, full text read 2026-12-09"
S_HUMANLAYER = "HumanLayer, Writing a good CLAUDE.md, 2025-11-25, https://www.hlyr.dev/blog/writing-a-good-claude-md, read 2026-12-09"
S_TOB = "Trail of Bits, claude-code-config README, https://github.com/trailofbits/claude-code-config, read 2026-12-09"
S_EVERY = (
    "Every, Compound Engineering: The Definitive Guide, Kieran Klaassen, "
    "https://every.to/source-code/compound-engineering-the-definitive-guide, read 2026-12-08 through the brain library"
)

EVIDENCE = {
    1: {
        "standing": "Stated by Anthropic. No source measures how often a file fails to load.",
        "items": [
            (
                "stated",
                "Claude Code reads CLAUDE.md files in the folder you start in and in the folders above it, but it skips "
                "the filesystem root. Anthropic's example: put instructions in /app/CLAUDE.md, not /CLAUDE.md. It also "
                "finds files in folders below the one you start in.",
                MEMORY_GUIDE,
            ),
            (
                "measured",
                'Once a file loads, agents follow it: "instructions in the context files are well followed by coding '
                'agents" (tested on SWE-bench tasks and on repositories with developer-written files).',
                S_GLOAGUEN,
            ),
        ],
        "unknown": "How often a real setup has a file that does not load is not measured, and neither is what it costs. "
        "The check applies Anthropic's loading rules to the folder you gave it.",
    },
    2: {
        "standing": "Stated by Anthropic for which names load. Measured only for how common several formats are.",
        "items": [
            (
                "stated",
                "Claude Code loads CLAUDE.md, .claude/CLAUDE.md and CLAUDE.local.md. Anthropic's memory page also "
                "describes how it can read a repository's AGENTS.md in place of CLAUDE.md.",
                MEMORY_GUIDE,
            ),
            (
                "measured",
                "In 3,387 instruction files from 1,000 GitHub repositories, 42.2% of the repositories in the "
                "higher-popularity group keep more than one format (AGENTS.md, CLAUDE.md, Copilot instructions, Cursor rules).",
                S_SHANTO,
            ),
            (
                "measured",
                'Of 386 pairs of matching sections in different formats that the authors examined by hand, 16.1% '
                '"provide divergent guidance".',
                S_SHANTO_BODY,
            ),
        ],
        "unknown": "No study measures how often a file under a name, or in a folder, that Claude Code does not read "
        "leaves Claude without instructions its owner expects.",
    },
    3: {
        "standing": "The 200 is Anthropic's advice. No study tests 200 against any other length.",
        "items": [
            (
                "stated",
                'Anthropic: "target under 200 lines per CLAUDE.md file. Longer files consume more context and reduce '
                'adherence." Elsewhere on the page: "Files over 200 lines consume more context and may reduce '
                'adherence." Claude Code shows a warning at startup when a file is over the recommended length.',
                MEMORY_GUIDE,
            ),
            (
                "measured",
                'On SWE-bench tasks and on repositories with developer-written files, the authors write: "We observe no '
                'clear dependency between the success rate or the per-instance cost and the context file length".',
                S_GLOAGUEN_BODY,
            ),
            (
                "measured",
                "In over 5,000 Claude Code runs on SWE-bench Verified with Claude Opus 4.6, pass rates stayed stable as "
                "the number of rules in a file went from 0 to 50. It counts rules, not lines.",
                S_ZHANG,
            ),
            (
                "measured",
                "Whether a context file helps at all is disputed. This study found that context files did not generally "
                "improve task success and raised inference cost by over 20% on average.",
                S_GLOAGUEN,
            ),
            (
                "measured",
                "This study, on 10 repositories and 124 pull requests, found a median run time 28.64% lower and output "
                "tokens 16.58% lower with an AGENTS.md file, with comparable task completion. It is a 5-page workshop paper.",
                S_LULLA,
            ),
            (
                "opinion",
                'HumanLayer: "general consensus is that < 300 lines is best, and shorter is even better". Their own '
                'root file is "less than sixty lines". They add that the topic "hasn\'t been investigated in an '
                'incredibly rigorous manner".',
                S_HUMANLAYER,
            ),
        ],
        "unknown": "No study compares 200 lines with any other length, so it is not shown that 200 is better or "
        "worse than 100 or 300. The pages read give no test behind Anthropic's number. A file over 200 lines is a "
        "prompt to read it, not proof of harm.",
    },
    4: {
        "standing": "Stated by Anthropic. Not measured.",
        "items": [
            (
                "stated",
                'When Claude Code cannot load a settings file it says so: "These settings did not load, so nothing in '
                'them is in effect, including hooks, permission rules and sandbox settings".',
                SETTINGS_GUIDE,
            ),
        ],
        "unknown": "The page shows this message for a value of the wrong type. It does not show the message for a "
        "file with a syntax error, so the check assumes a file that is not valid JSON does not load either. How many "
        "real setups have a broken settings file is not measured.",
    },
    5: {
        "standing": "Stated by Anthropic for what deny rules do, and a security firm's own setup agrees. Nothing "
        "measures how many leaks a deny rule prevents.",
        "items": [
            (
                "stated",
                'Anthropic: "A Read deny rule also blocks the Edit and Write tools on the same path".',
                PERMISSIONS_GUIDE,
            ),
            (
                "stated",
                'Deny rules apply in every permission mode: "deny rules block in every mode, including bypassPermissions".',
                S_SETTINGS_REF,
            ),
            (
                "opinion",
                "Trail of Bits, whose configuration denies reading SSH keys, cloud credentials and similar files, "
                'writes: "Without /sandbox, deny rules only block Claude\'s built-in tools -- Bash commands bypass '
                'them." This comes from their use of Claude Code, not from a test.',
                S_TOB,
            ),
        ],
        "unknown": "No source measures how often Claude reads a secrets file when no rule forbids it, or how many "
        "leaks a rule prevents. The check looks only for a deny rule that covers the .env file itself. It does not "
        "look at other places where secrets are kept.",
    },
    6: {
        "standing": "Disputed. Anthropic limits bypass mode to isolated environments. Two practitioner sources run it "
        "daily. The check follows Anthropic.",
        "items": [
            (
                "stated",
                "Anthropic's table of permission modes lists bypassPermissions as for \"Isolated containers and VMs only\".",
                PERMISSION_MODES,
            ),
            (
                "opinion",
                'Trail of Bits: "This is the recommended way to run Claude Code for maximum throughput -- pair it with '
                'sandboxing", and "we run Claude Code in bypass-permissions mode".',
                S_TOB,
            ),
            (
                "opinion",
                'Kieran Klaassen of Every: "I always run with skip permissions", on his laptop, in a separate branch, '
                "with tests.",
                S_EVERY,
            ),
        ],
        "unknown": "No source measures how often bypass mode causes damage. All three agree that something else must "
        "limit it, such as a container or a sandbox. The check cannot see a shell alias or a command-line flag that "
        "turns bypass on, so it reads only the default mode in settings files.",
    },
    7: {
        "standing": "Stated by Anthropic for what the rule matches. Not measured.",
        "items": [
            (
                "stated",
                'Anthropic: "Bash(*) is equivalent to Bash and matches all Bash commands."',
                PERMISSIONS_GUIDE,
            ),
            (
                "stated",
                'Anthropic: "Bash permission patterns that try to constrain command arguments are fragile." Its '
                "example is a rule meant to allow curl only to GitHub, which variations of the command get around.",
                PERMISSIONS_GUIDE,
            ),
        ],
        "unknown": "No source measures harm done by such a rule. Anthropic's page says what the rule matches. It does "
        "not call the rule wrong. The advice to allow commands by name is this check's own, and it is the narrower choice.",
    },
    8: {
        "standing": "Stated by Anthropic, and a security firm agrees. No source gives a figure for what the sandbox prevents.",
        "items": [
            (
                "stated",
                'Anthropic: "The sandbox is off by default." Its table of defaults lists reads as "Most of the '
                'machine, including credential files such as ~/.ssh and ~/.aws/credentials".',
                SANDBOX_GUIDE,
            ),
            (
                "stated",
                'Anthropic: "With the filesystem layer off, sandboxed commands get unrestricted read and write access '
                'to the host filesystem."',
                SANDBOX_GUIDE,
            ),
            (
                "opinion",
                'Trail of Bits: with the sandbox on, deny rules "are enforced at the OS level (Seatbelt/bubblewrap), '
                'so Bash commands are also blocked. Use both."',
                S_TOB,
            ),
        ],
        "unknown": "Anthropic's engineering post on the sandbox was read in part, and the part read gave no figures. "
        "The check reads sandbox.enabled only. It cannot tell whether the sandbox can start, and it does not read the "
        "keys that let commands run outside it.",
    },
    9: {
        "standing": "Stated by Anthropic. No study measures it.",
        "items": [
            (
                "stated",
                'Anthropic: "If your repo already has one of these, the single most useful line in your CLAUDE.md is '
                'the command that runs it." Without a check to run, "looks done" is all Claude has to go on.',
                BEST_PRACTICES,
            ),
            (
                "opinion",
                'HumanLayer says the file should tell Claude how to work, including "How can Claude verify Claude\'s '
                'changes? How can it run tests, typechecks, and compilation steps?" It also warns against listing every '
                'command: "you will get sub-optimal results".',
                S_HUMANLAYER,
            ),
            (
                "measured",
                'A study of context files found that "repository overviews, although popular and recommended by model '
                'providers, are not helpful", while instructions in the files are well followed. Our reading: a test '
                "command is an instruction, not an overview.",
                S_GLOAGUEN,
            ),
        ],
        "unknown": "No study measures the effect of naming the check command. The check looks for the text of a test, "
        "lint or build command and cannot tell whether the command works.",
    },
    10: {
        "standing": "Measured, with limits: the studies are about stale instruction files, not about missing files.",
        "items": [
            (
                "measured",
                "40 Python projects built by the authors, each with an instruction file that disagreed with the code; "
                "320 runs of Claude Code and Codex CLI. 90.1% of choices followed the stale file. Claude Code pointed "
                "out the conflict in 79 of 80 runs and still followed the file.",
                S_XU,
            ),
            (
                "measured",
                "One added sentence giving the existing code precedence moved the share of choices that follow the "
                "code from 4.2% to 91.4%, and the test pass rate from 89.4% to 100%.",
                S_XU,
            ),
            (
                "measured",
                'The same paper cites a study in which a consistency checker "flagged references to code that no longer '
                'exists in the instruction files of 23.0% of the repositories". Second-hand: the cited study was not read.',
                S_XU_BODY,
            ),
        ],
        "unknown": "No study measures the effect of a reference to a missing file. A missing file is a sign that a "
        "file is stale, which is this check's reasoning. The studies tested conflicts with the code, in Python projects "
        "the authors built. The check also reads paths in backticks and cannot tell an example from a real reference.",
    },
    11: {
        "standing": "Stated by Anthropic for what imports do. The size limit is this check's own.",
        "items": [
            (
                "stated",
                'Anthropic: imports "help you organize a long file but don\'t reduce its context cost, because imported '
                'files load together with the CLAUDE.md that imports them".',
                MEMORY_GUIDE,
            ),
            (
                "opinion",
                'Trail of Bits says the same: "@path imports load at launch like the rest of CLAUDE.md, so they help '
                "organization but don't reduce context\". Path-scoped rules, they note, do.",
                S_TOB,
            ),
        ],
        "unknown": "Neither source gives a size above which an import does harm. The 200 lines used for one imported "
        "file is borrowed from the limit for instruction files. It is this check's choice, not a measured limit.",
    },
    12: {
        "standing": "Stated by Anthropic as a limit that is enforced, not as advice.",
        "items": [
            (
                "stated",
                'Anthropic: "the first 200 lines or 25KB of MEMORY.md, whichever comes first, load at session start." '
                "Claude Code also reminds Claude to shorten the file when it nears a limit.",
                MEMORY_GUIDE,
            ),
        ],
        "unknown": "Nothing is measured here, and nothing needs to be: the number is how much is read. By the page's "
        "wording, content past the limit is not read at the start of a session. The check does not look at how "
        "useful the memory file is.",
    },
    13: {
        "standing": "Stated by Anthropic as a recommendation, not a requirement. A skill without a description still loads.",
        "items": [
            (
                "stated",
                'Anthropic\'s field table marks description as "Recommended": "Claude uses this to decide when to apply '
                'the skill. If omitted, uses the first non-empty line of the markdown content." The text is "truncated '
                'at 1,536 characters" in the skill listing.',
                SKILLS_GUIDE,
            ),
        ],
        "unknown": "No source measures how often a skill with no description fails to trigger when it should. The "
        "docs give a fallback, the first line of the file, so this check holds skills to the recommendation and is "
        "stricter than the docs require.",
    },
}

EVIDENCE_INTRO = (
    "Each check says what backs it. stated: Anthropic's own pages say it. measured: a study or benchmark gives "
    "numbers. opinion: practitioners recommend it and nobody measured it.",
    "This part is the same on every run. It does not depend on your setup.",
)
EVIDENCE_LIST_URL = "https://github.com/dataweav/claude-hygiene/blob/main/EVIDENCE.md"
EVIDENCE_HOW_TO_ADD = (
    "To add to this list, edit EVIDENCE in hygiene_check.py, then run "
    "`python3 hygiene_check.py --evidence > EVIDENCE.md`. A test fails when the two differ."
)


def _evidence_rows():
    """The evidence as rows: (style, text) or ("item", kind, claim). Every output is built from these."""
    ours = any(entry.get("ours") for entry in EVIDENCE.values())
    rows: list = [("heading", "Evidence behind each check")]
    rows += [("intro", text) for text in EVIDENCE_INTRO]
    if ours:
        rows.append(("intro", "Our own experiments are listed under the checks they belong to."))
    else:
        rows.append(("intro", "Our own experiments: none yet."))
    rows.append(("intro", "The running list, with links, is at " + EVIDENCE_LIST_URL))
    for number, (title, _short, _source, _check) in enumerate(CHECKS, 1):
        entry = EVIDENCE[number]
        rows += [("check", "Check %d. %s" % (number, title)), ("why", entry["standing"])]
        for kind, claim, source in entry["items"]:
            rows += [("item", kind, claim), ("source", source)]
        rows.append(("unknown", entry["unknown"]))
        rows += [("ours", text) for text in entry.get("ours", [])]
    return rows


_EVIDENCE_LABELS = {"why": "Why it counts: ", "unknown": "Not shown: ", "ours": "Our experiment: "}


def _evidence_text_lines():
    lines = []
    for row in _evidence_rows():
        style = row[0]
        if style == "heading":
            lines += ["", row[1]]
        elif style == "intro":
            lines.append(row[1])
        elif style == "check":
            lines += ["", row[1]]
        elif style == "item":
            lines.append("  - [%s] %s" % (row[1], row[2]))
        elif style == "source":
            lines.append("      Source: %s" % row[1])
        else:
            lines.append("  %s%s" % (_EVIDENCE_LABELS[style], row[1]))
    return lines


def _evidence_pdf_blocks(bullet):
    blocks = []
    for row in _evidence_rows():
        style = row[0]
        if style == "heading":
            blocks.append(("heading", row[1], None))
        elif style == "intro":
            blocks.append(("line", row[1], None))
        elif style == "check":
            blocks.append(("check", row[1], None))
        elif style == "item":
            blocks.append(("item", "[%s] %s" % (row[1], row[2]), bullet))
        elif style == "source":
            blocks.append(("source", "Source: %s" % row[1], None))
        else:
            blocks.append(("line", _EVIDENCE_LABELS[style] + row[1], None))
    return blocks


def render_evidence_markdown():
    """The same evidence as the file EVIDENCE.md."""
    lines = []
    for row in _evidence_rows():
        style = row[0]
        if style == "heading":
            lines += ["# " + row[1], ""]
        elif style == "intro":
            lines += [row[1], ""]
        elif style == "check":
            lines += ["## " + row[1], ""]
        elif style == "why":
            lines += ["**Why it counts:** " + row[1], ""]
        elif style == "item":
            lines.append("- **%s.** %s" % (row[1], row[2]))
        elif style == "source":
            lines += ["  Source: %s" % row[1], ""]
        elif style == "unknown":
            lines += ["**Not shown:** " + row[1], ""]
        else:
            lines += ["**Our experiment:** " + row[1], ""]
        if style == "intro" and row[1].startswith("The running list"):
            lines += [EVIDENCE_HOW_TO_ADD, ""]
    return "\n".join(lines).rstrip("\n") + "\n"


# ---------------------------------------------------------------------------
# Score, report and command line
# ---------------------------------------------------------------------------


def score(results):
    """Checks passed, out of checks that were counted. A check not counted is in neither number."""
    passed = sum(1 for r in results if r["outcome"] == "passed")
    failed = sum(1 for r in results if r["outcome"] == "failed")
    return {"passed": passed, "counted": passed + failed}


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _visible(line):
    """Show control characters as text, so a quoted line cannot drive the terminal."""
    return _CONTROL.sub(lambda match: "\\x%02x" % ord(match.group(0)), line)


READ_ONLY_NOTE = "This check read setup files only. It changed no setup file and sent nothing."
NO_SCORE = "No score can be given: none of the checks had anything to look at."
NOTHING_TO_IMPROVE = "Nothing to improve: every check that was counted passed."
IMPROVE_HEADING = "What to improve, most important first"


def _score_line(results):
    total = score(results)
    if not total["counted"]:
        return NO_SCORE
    return "Score: %d of %d checks passed" % (total["passed"], total["counted"])


def _with_outcome(results, outcome):
    return [r for r in results if r["outcome"] == outcome]


AREA_HEADING = "Score by area"
START_HEADING = "Start here: one fix"
PASTE_LABEL = "Paste this into Claude Code to fix it:"
FOUND_LABEL = "The check found:"
RERUN_LINE = "Run the check again after a fix. It sees the change itself; there is nothing to tick off."
PROGRESS_HEADING = "Progress"
PROMPT_WIDTH = 84


def area_scores(results):
    """Passed and counted for each area, in the fixed order of AREAS."""
    rows = []
    for area in AREAS:
        mine = [r for r in results if check_area(r["number"]) == area]
        passed = sum(1 for r in mine if r["outcome"] == "passed")
        failed = sum(1 for r in mine if r["outcome"] == "failed")
        rows.append((area, passed, passed + failed))
    return rows


def _area_text(passed, counted):
    return "%d of %d" % (passed, counted) if counted else "not counted"


def _area_rows(results):
    return ["%s: %s" % (area, _area_text(passed, counted)) for area, passed, counted in area_scores(results)]


def _prompt_lines(prompt):
    return textwrap.wrap(prompt, PROMPT_WIDTH)


def _fix_rows(r):
    """The paste-in block of one failed check: the label, the prompt, then its own found lines, all one block."""
    return [PASTE_LABEL] + _prompt_lines(fix_prompt(r["number"])) + [FOUND_LABEL] + ["- " + item for item in r["found"]]


# ---------------------------------------------------------------------------
# The map by level and the next level. A count only: none of it is scored.
# ---------------------------------------------------------------------------

MAP_HEADING = "Your setup, by level"
MAP_NOTE = "A count, not a judgment: it says what is there, not whether it is good. It adds nothing to the score."
MAP_SCHEDULED = "4. Scheduled work: not read. This check cannot see it in your files."
MAP_NOT_READ = "Not read: skills and agents that come from plugins, MCP servers, slash commands."
MAP_NAME_LIMIT = 20

NEXT_HEADING = "Next level"
NEXT_NOTE = "This check builds none of this and reads no chat history. These are Anthropic's own tools."
NEXT_READ_ON = "read 2026-12-10"
NEXT_STEPS = (
    (
        "See what you repeat: /insights. It runs in your Claude session and uses your plan.",
        "Anthropic, Commands, https://code.claude.com/docs/en/commands, " + NEXT_READ_ON,
    ),
    (
        "Turn a repeated task into a skill: ask Claude to build one with you (skill-creator).",
        "Anthropic, skill-creator, https://github.com/anthropics/skills/tree/main/skills/skill-creator, " + NEXT_READ_ON,
    ),
    (
        "Give one role its own agent: ask Claude to write a subagent file.",
        "Anthropic, Create custom subagents, https://code.claude.com/docs/en/sub-agents, " + NEXT_READ_ON,
    ),
    (
        "Run it on a schedule: /schedule.",
        "Anthropic, Automate work with scheduled tasks, https://code.claude.com/docs/en/routines, " + NEXT_READ_ON,
    ),
    (
        "Share a setup with a team: turn it into a plugin.",
        "Anthropic, Create a Claude Code plugin, https://code.claude.com/docs/en/plugins/create, " + NEXT_READ_ON,
    ),
)


def structure_map(home, setup):
    """What the setup holds at each level, as counts and names. Settings give numbers only."""
    home = Path(home)
    instructions = [f for f in setup["user"]["instructions"] if f["status"] == "launch"]
    imports = list(setup["user"]["imports"])
    skills = list(setup["user"]["skills"])
    agents = read_agents(home / ".claude" / "agents")
    for project in setup["projects"]:
        instructions += [f for f in project["instructions"] if f["status"] == "launch"]
        imports += project["imports"]
        skills += project["skills"]
        agents += read_agents(Path(project["folder"]) / ".claude" / "agents")
    instructions += [entry for entry in imports if entry["exists"] and entry["launch"]]

    events, plugins, unread = set(), set(), 0
    for entry in _settings_files(setup):
        if entry["error"]:
            unread += 1
        elif entry["data"] is not None:
            events |= _hook_events(entry["data"])
            plugins |= _enabled_plugins(entry["data"])
    return {
        "instructions": len(_unique(instructions)),
        "skills": sorted({s["name"] for s in _unique(skills)}),
        "agents": sorted({a["name"] for a in _unique(agents)}),
        "hooks": len(events),
        "plugins": len(plugins),
        "settings_not_read": unread,
    }


def _name_list(names):
    if not names:
        return "0"
    shown = ", ".join(names[:MAP_NAME_LIMIT])
    if len(names) > MAP_NAME_LIMIT:
        shown += ", and %d more" % (len(names) - MAP_NAME_LIMIT)
    return "%d - %s" % (len(names), shown)


def _level_line(structure):
    if structure["agents"]:
        return "You are on level 3: agents."
    if structure["skills"]:
        return "You are on level 2: skills, and no agents yet."
    if structure["instructions"]:
        return "You are on level 1: instructions, and no skills or agents yet."
    return "You are not on a level yet: no instructions, skills or agents were found."


def level_number(structure):
    """0 when nothing was found, else 1 (instructions), 2 (skills) or 3 (agents)."""
    if structure["agents"]:
        return 3
    if structure["skills"]:
        return 2
    return 1 if structure["instructions"] else 0


LEARN_READ_ON = "read 2026-12-17"
LEARN_LABEL = "Learn (free, Anthropic Academy): "
# One item for each level, from the Academy pages. The rule is to show one and not more.
LEARN_ITEMS = {
    1: ("Claude Code 101", "https://academy.claude.com/courses/claude-code-101"),
    2: ("Introduction to agent skills", "https://academy.claude.com/courses/introduction-to-agent-skills"),
    3: ("Introduction to subagents", "https://academy.claude.com/courses/introduction-to-subagents"),
}


def _learn_line(structure):
    title, url = LEARN_ITEMS[max(1, level_number(structure))]
    return "%s%s, %s, %s" % (LEARN_LABEL, title, url, LEARN_READ_ON)


def _settings_line(structure):
    plugins = structure["plugins"]
    line = "Also: hooks are set for %d event(s). %s." % (
        structure["hooks"],
        "1 plugin is turned on" if plugins == 1 else "%d plugins are turned on" % plugins,
    )
    unread = structure["settings_not_read"]
    if unread:
        line += " Hooks and plugins in %d settings file(s) that could not be read: not read." % unread
    return line


def _map_rows(structure):
    """The two sections as (kind, text) rows, shared by the text report and the PDF."""
    rows = [
        ("heading", MAP_HEADING),
        ("note", MAP_NOTE),
        (
            "level",
            "1. Instructions (what Claude reads at the start of each session): %d file(s) load"
            % structure["instructions"],
        ),
        ("level", "2. Skills (saved how-tos that Claude loads when a task needs one): " + _name_list(structure["skills"])),
        ("level", "3. Agents (a helper with its own instructions and tools): " + _name_list(structure["agents"])),
        ("level", MAP_SCHEDULED),
        ("level", _settings_line(structure)),
        ("level", MAP_NOT_READ),
        ("note", _level_line(structure)),
        ("note", _learn_line(structure)),
        ("heading", NEXT_HEADING),
        ("note", NEXT_NOTE),
    ]
    for step, source in NEXT_STEPS:
        rows += [("step", step), ("source", "Source: " + source)]
    return rows


def _map_text_lines(structure):
    lines = []
    for kind, text in _map_rows(structure):
        if kind == "heading":
            lines += ["", text]
        elif kind == "note":
            lines.append(text)
        elif kind == "level":
            lines.append("  " + text)
        elif kind == "step":
            lines.append("  - " + text)
        else:
            lines.append("      " + text)
    return lines


def _map_pdf_blocks(structure, bullet):
    styles = {"heading": "heading", "note": "line", "level": "item", "step": "item", "source": "source"}
    return [(styles[kind], text, bullet if kind == "step" else None) for kind, text in _map_rows(structure)]


SHOWN_ABOVE = "The fix prompt and what was found are shown above."


def _plan_pdf_blocks(plan, bullet):
    blocks = [("heading", PLAN_HEADING, None)]
    if plan["closure"]:
        blocks.append(("label", "Last week's plan (%s)" % plan["last_date"], None))
        blocks += [("item", "%s: %s" % (word, _plan_title(i) or i), bullet) for i, word in plan["closure"]]
    if not plan["items"]:
        blocks.append(("line", "Nothing open this week, so there is no plan to follow.", None))
    for number, item in enumerate(plan["items"], 1):
        blocks.append(("check", "%d. %s" % (number, item["title"]), None))
        if item["source"]:
            blocks.append(("source", "Source: " + item["source"], None))
        blocks.append(("label", PASTE_LABEL, None))
        blocks += [("item", line, None) for line in _prompt_lines(item["prompt"])]
        blocks.append(("item", FOUND_LABEL, None))
        blocks += [("item", line, bullet) for line in item["found"]]
    blocks.append(("source", SNAPSHOT_HOLDS, None))
    return blocks


def _advisory_pdf_blocks(advisory, plan_ids, bullet):
    blocks = [("heading", ADVISORY_HEADING, None), ("source", ADVISORY_NOTE, None)]
    for item in advisory:
        blocks += [("check", item["title"], None), ("source", "Source: " + item["source"], None)]
        if item["id"] in plan_ids:
            blocks.append(("line", "Its fix prompt is in your plan above.", None))
            continue
        blocks.append(("label", PASTE_LABEL, None))
        blocks += [("item", line, None) for line in _prompt_lines(item["prompt"])]
        blocks.append(("item", FOUND_LABEL, None))
        blocks += [("item", line, bullet) for line in item["found"]]
    return blocks


def render_text(folders, results, structure=None, progress=None, advisory=None, plan=None):
    failed, skipped, passed = (_with_outcome(results, name) for name in ("failed", "not_counted", "passed"))
    total = score(results)

    lines = ["Claude Code setup check", ""]
    if len(folders) == 1:
        lines.append("Folder checked: %s" % folders[0])
    else:
        lines.append("Folders checked:")
        lines += ["  - %s" % folder for folder in folders]
    lines += [READ_ONLY_NOTE, ""]

    lines.append(_score_line(results))
    lines += ["", AREA_HEADING] + ["  " + row for row in _area_rows(results)]
    if progress:
        lines += ["", PROGRESS_HEADING] + ["  " + row for row in progress]

    advisory = advisory or []
    if plan is not None:
        lines += ["", PLAN_HEADING] + ["  " + row if row else row for row in plan_rows(plan["items"], plan["closure"], plan["last_date"])]
        shown = {item["id"] for item in plan["items"]}
    elif failed:
        shown = {"c%d" % failed[0]["number"]}
    else:
        shown = set()
    if failed:
        if plan is None:
            first = failed[0]
            lines += ["", START_HEADING, "%s (check %d)" % (first["title"], first["number"])]
            lines += ["  " + row if row else row for row in _fix_rows(first)]
        lines += ["", IMPROVE_HEADING]
        for r in failed:
            lines += ["", "Check %d. %s" % (r["number"], r["title"]), "  Change:"]
            lines += ["    - %s" % item for item in r["change"]]
            lines.append("  Source: %s" % r["source"])
            if "c%d" % r["number"] in shown:
                lines.append("  " + SHOWN_ABOVE)
            else:
                lines += ["  " + row if row else row for row in _fix_rows(r)]
        lines += ["", RERUN_LINE]
    elif total["counted"]:
        lines += ["", NOTHING_TO_IMPROVE]

    if skipped:
        lines += ["", "Not counted"]
        lines += ["  Check %d. %s: %s" % (r["number"], r["title"], r["reason"]) for r in skipped]
    if passed:
        lines += ["", "Passed: " + ", ".join("%d (%s)" % (r["number"], r["short"]) for r in passed)]
    if advisory:
        lines += ["", ADVISORY_HEADING, "  " + ADVISORY_NOTE]
        for item in advisory:
            lines.append("")
            lines += ["  " + row for row in _advisory_rows(item, item["id"] not in shown)]
    if structure is not None:
        lines += _map_text_lines(structure)
    lines += _evidence_text_lines()
    return "\n".join(_visible(line) for line in lines) + "\n"


def render_json(folders, results):
    return json.dumps({"folders": list(folders), "score": score(results), "checks": results}, indent=2) + "\n"


def render_data():
    """The fixed text of the 13 checks, one line each: number, title, short name, source, tab separated.

    The bash edition embeds this block, and a test fails when the two differ, so the wording lives here only.
    """
    rows = []
    for number, (title, short, source, _check) in enumerate(CHECKS, 1):
        rows.append("%d\t%s\t%s\t%s" % (number, title, short, source))
    return "\n".join(rows) + "\n"


# ---------------------------------------------------------------------------
# The PDF report
# ---------------------------------------------------------------------------
# Written by hand so the script needs nothing installed. Text only, on A4.

PAGE_WIDTH, PAGE_HEIGHT, PAGE_MARGIN = 595, 842, 56  # points
PAGE_BOTTOM = PAGE_MARGIN + 16  # room for the page number

# Widths of Helvetica's characters from space to tilde, in thousandths of the font size.
_HELVETICA = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556,
    278, 278, 584, 584, 584, 556, 1015,
    667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833,
    722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611,
    278, 278, 278, 469, 556, 333,
    556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833,
    556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500,
    334, 260, 334, 584,
)  # fmt: skip
_BOLD_IS_WIDER_BY = 1.14

BLACK, GREY, RED, GREEN = "0 g", "0.4 g", "0.72 0.11 0.11 rg", "0.1 0.45 0.2 rg"

# style: (bold, size, line height, indent, space above, colour)
_PDF_STYLES = {
    "title": (True, 20, 26, 0, 0, BLACK),
    "meta": (False, 9.5, 13, 0, 2, GREY),
    "score": (True, 16, 22, 0, 16, BLACK),
    "heading": (True, 12.5, 17, 0, 20, BLACK),
    "status": (False, 9.5, 13, 78, 4, BLACK),
    "check": (True, 10.5, 14.5, 0, 14, BLACK),
    "label": (True, 9.5, 13, 12, 6, BLACK),
    "item": (False, 9.5, 13, 24, 2, BLACK),
    "line": (False, 9.5, 13, 0, 4, BLACK),
    "source": (False, 8.5, 11.5, 12, 6, GREY),
}
_STATUS = {"passed": ("Passed", GREEN), "failed": ("To improve", RED), "not_counted": ("Not counted", GREY)}


def _text_width(text, size, bold):
    units = sum(_HELVETICA[ord(ch) - 32] if " " <= ch <= "~" else 600 for ch in text)
    return units * size / 1000 * (_BOLD_IS_WIDER_BY if bold else 1)


def _wrap(text, width, size, bold):
    """Break text into lines that fit. A path longer than a line is cut after a slash where it can be."""
    lines, current = [], ""
    for word in text.split(" "):
        candidate = current + " " + word if current else word
        if _text_width(candidate, size, bold) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        while _text_width(word, size, bold) > width:
            cut = len(word)
            while cut > 1 and _text_width(word[:cut], size, bold) > width:
                cut -= 1
            slash = word.rfind("/", cut // 2, cut)
            cut = slash + 1 if slash > 0 else cut
            lines.append(word[:cut])
            word = word[cut:]
        current = word
    lines.append(current)
    return lines


ADVICE_HEADING = "Claude's advice"
ADVICE_NOTE = "Written by Claude from your files and passed in with --advice. The score and the results are this script's, not Claude's."
ADVICE_MAX_BYTES = 20000


def _advice_pdf_blocks(advice):
    """Claude's advice as rows, labelled so it is never taken for the script's own text."""
    blocks = [("heading", ADVICE_HEADING, None), ("source", ADVICE_NOTE, None)]
    for paragraph in re.split(r"\n\s*\n", advice.strip()):
        text = " ".join(paragraph.split())
        if text:
            blocks.append(("line", text, None))
    return blocks


def _fix_pdf_blocks(r, bullet):
    blocks = [("label", PASTE_LABEL, None)]
    blocks += [("item", line, None) for line in _prompt_lines(fix_prompt(r["number"]))]
    blocks.append(("item", FOUND_LABEL, None))
    return blocks + [("item", item, bullet) for item in r["found"]]


def _pdf_blocks(folders, results, today, structure=None, advice=None, progress=None, advisory=None, plan=None):
    """The report as (style, text, mark) rows. A mark is drawn in the margin beside the first line."""
    failed, skipped = _with_outcome(results, "failed"), _with_outcome(results, "not_counted")
    bullet = ("\u2022", BLACK, False)

    blocks = [("title", "Claude Code setup check", None), ("meta", "Report date: %s" % today, None)]
    if len(folders) == 1:
        blocks.append(("meta", "Folder checked: %s" % folders[0], None))
    else:
        blocks.append(("meta", "Folders checked:", None))
        blocks += [("meta", "    %s" % folder, None) for folder in folders]
    blocks += [("meta", READ_ONLY_NOTE, None), ("score", _score_line(results), None)]
    blocks.append(("heading", AREA_HEADING, None))
    blocks += [("line", row, None) for row in _area_rows(results)]
    if progress:
        blocks.append(("heading", PROGRESS_HEADING, None))
        blocks += [("line", row, None) for row in progress]
    advisory = advisory or []
    if plan is not None:
        blocks += _plan_pdf_blocks(plan, bullet)
        shown = {item["id"] for item in plan["items"]}
    elif failed:
        shown = {"c%d" % failed[0]["number"]}
        blocks.append(("heading", START_HEADING, None))
        blocks.append(("check", "%s (check %d)" % (failed[0]["title"], failed[0]["number"]), None))
        blocks += _fix_pdf_blocks(failed[0], bullet)
    else:
        shown = set()
    blocks.append(("heading", "The checks", None))
    for r in results:
        word, colour = _STATUS[r["outcome"]]
        blocks.append(("status", "%d. %s" % (r["number"], r["title"]), (word, colour, True)))

    if failed:
        blocks.append(("heading", IMPROVE_HEADING, None))
        for r in failed:
            blocks.append(("check", "Check %d. %s" % (r["number"], r["title"]), None))
            blocks.append(("label", "Change", None))
            blocks += [("item", item, bullet) for item in r["change"]]
            blocks.append(("source", "Source: %s" % r["source"], None))
            if "c%d" % r["number"] in shown:
                blocks.append(("line", SHOWN_ABOVE, None))
            else:
                blocks += _fix_pdf_blocks(r, bullet)
        blocks.append(("line", RERUN_LINE, None))
    elif score(results)["counted"]:
        blocks.append(("line", NOTHING_TO_IMPROVE, None))

    if advice:
        blocks += _advice_pdf_blocks(advice)
    if advisory:
        blocks += _advisory_pdf_blocks(advisory, shown, bullet)
    if skipped:
        blocks.append(("heading", "Not counted", None))
        blocks += [("line", "Check %d. %s: %s" % (r["number"], r["title"], r["reason"]), None) for r in skipped]
    if structure is not None:
        blocks += _map_pdf_blocks(structure, bullet)
    return blocks + _evidence_pdf_blocks(bullet)


def _pdf_text(x, y, text, size, bold, colour):
    data = _visible(text).encode("cp1252", "replace")
    data = data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    start = "%s BT /F%d %s Tf %.2f %.2f Td (" % (colour, 2 if bold else 1, size, x, y)
    return start.encode("ascii") + data + b") Tj ET\n"


def _pdf_pages(blocks):
    """Lay the rows out top to bottom and return one content stream per page."""
    pages, top = [[]], PAGE_HEIGHT - PAGE_MARGIN
    y = top
    for style, text, mark in blocks:
        bold, size, height, indent, above, colour = _PDF_STYLES[style]
        lines = _wrap(text, PAGE_WIDTH - 2 * PAGE_MARGIN - indent, size, bold)
        if y < top:
            y -= above
        # A heading stays with at least the two lines that follow it.
        needed = height * (3 if style in ("heading", "check", "label") else 1)
        for index, line in enumerate(lines):
            if y - (needed if index == 0 else height) < PAGE_BOTTOM:
                pages.append([])
                y = top
            y -= height
            if index == 0 and mark:
                word, mark_colour, mark_bold = mark
                mark_x = PAGE_MARGIN if mark_bold else PAGE_MARGIN + indent - 10
                pages[-1].append(_pdf_text(mark_x, y, word, size, mark_bold, mark_colour))
            pages[-1].append(_pdf_text(PAGE_MARGIN + indent, y, line, size, bold, colour))
    for number, page in enumerate(pages, 1):
        label = "Page %d of %d" % (number, len(pages))
        right = PAGE_WIDTH - PAGE_MARGIN - _text_width(label, 8.5, False)
        page.append(_pdf_text(PAGE_MARGIN, PAGE_MARGIN - 8, "Claude Code setup check", 8.5, False, GREY))
        page.append(_pdf_text(right, PAGE_MARGIN - 8, label, 8.5, False, GREY))
    return [b"".join(page) for page in pages]


def render_pdf(folders, results, today, structure=None, advice=None, progress=None, advisory=None, plan=None):
    """The result as the bytes of a PDF file. The same input gives the same bytes."""
    streams = _pdf_pages(_pdf_blocks(folders, results, today, structure, advice, progress, advisory, plan))
    first_page = 5
    info = first_page + 2 * len(streams)
    kids = " ".join("%d 0 R" % (first_page + 2 * index) for index in range(len(streams)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        ("<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(streams))).encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]
    for index, stream in enumerate(streams):
        page = (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
            "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents %d 0 R >>"
            % (PAGE_WIDTH, PAGE_HEIGHT, first_page + 2 * index + 1)
        )
        objects.append(page.encode("ascii"))
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream")
    objects.append(b"<< /Title (Claude Code setup check) /Producer (hygiene_check.py) >>")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    index_at = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\n" % (len(objects) + 1, info)
    out += b"startxref\n%d\n%%%%EOF\n" % index_at
    return bytes(out)


# ---------------------------------------------------------------------------
# Also worth a look: advice from Anthropic's docs that a file read can check. Not scored.
# ---------------------------------------------------------------------------
# None of this enters the score, --json, --data or --evidence. These helpers only read.

ADVISORY_HEADING = "Also worth a look (not scored)"
ADVISORY_NOTE = "These come from Anthropic's docs. They add nothing to the score."
DOCS_LABEL = "from Anthropic's docs, not checked by us"
SKILL_LINE_LIMIT = 500
SKILL_TEXT_LIMIT = 1536
AGENT_NAME_LIMIT = 256
AGENT_FILE_LIMIT = 500
_SECRET_KEY = re.compile(r"token|key|secret|password|authorization", re.IGNORECASE)
_MCP_NOTE = " Never print the value."

_SKILL_DOC = "Anthropic, Extend Claude with skills, https://code.claude.com/docs/en/skills"
_AGENT_DOC = "Anthropic, Create custom subagents, https://code.claude.com/docs/en/sub-agents"
_MCP_DOC = "Anthropic, Connect Claude Code to tools via MCP, https://code.claude.com/docs/en/mcp"
_CONTEXT_POST = (
    "Anthropic, The new rules of context engineering for Claude 5 generation models, 2026-07-24, "
    "https://claude.dev/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models/"
)
_PROMPTING_DOC = (
    "Anthropic, Prompting best practices, "
    "https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices"
)
SHOUT_LIMIT = 5  # all-caps rule words in one file before it is listed

# (id, title, source, paste-in prompt), in the order they are shown.
ADVISORY_INFO = (
    (
        "a-skill-long",
        "A SKILL.md is over 500 lines",
        _SKILL_DOC,
        "Each skill listed below has a SKILL.md over 500 lines. For each one, move the detail into other files in "
        "the same skill folder and point to them from SKILL.md, so SKILL.md stays under 500 lines. Keep every "
        "fact." + _PLAN,
    ),
    (
        "a-skill-desc-long",
        "A skill description is too long",
        _SKILL_DOC,
        "Each skill listed below has a description and when_to_use that together are over 1,536 characters, and "
        "the rest is cut in the skill list. For each one, shorten them to under 1,536 characters in total, with "
        "what the skill does and when to use it first. Change nothing else in the skill." + _PLAN,
    ),
    (
        "a-agent-frontmatter",
        "A subagent file has a name or description problem",
        _AGENT_DOC,
        "Each subagent file listed below has a problem in its top block between the --- lines: a missing name or "
        "description, or a name that starts with a dash, has a colon or is over 256 characters. Fix only that. "
        "If you cannot tell what a name or description should be, ask me." + _PLAN,
    ),
    (
        "a-agent-dup-name",
        "Two subagent files share a name",
        _AGENT_DOC,
        "Each name listed below is used by more than one subagent file. Give each file its own name in the top "
        "block between the --- lines. Ask me which file keeps the name. Change nothing else." + _PLAN,
    ),
    (
        "a-mcp-invalid",
        "A .mcp.json file is not valid JSON",
        _MCP_DOC,
        "Each .mcp.json listed below is not valid JSON, so Claude Code cannot use it. In each file, find the "
        "mistake, such as a trailing comma or a comment, and fix only that." + _MCP_NOTE + _PLAN,
    ),
    (
        "a-mcp-literal-secret",
        "A .mcp.json file holds a secret as plain text",
        _MCP_DOC,
        "Each server and key listed below holds a plain value that looks like a secret. For each one, move the "
        "value into an environment variable and write ${VAR} in .mcp.json in its place. Tell me the variable "
        "names to set." + _MCP_NOTE + _PLAN,
    ),
    (
        "a-shouting",
        "Instructions use many all-caps rules (MUST, NEVER, CRITICAL)",
        _PROMPTING_DOC + "; " + _CONTEXT_POST,
        "Each file listed below uses many all-caps rule words such as MUST, NEVER or CRITICAL. Newer Claude "
        "models follow instructions closely, so shouted rules make Claude overdo them and clash with other "
        "guidance. In each file, rewrite those lines as plain instructions, and add the reason in a few words "
        "where it is missing. Keep every rule and what it means. Keep firm wording only for real limits, such "
        "as never touching production data." + _PLAN,
    ),
    (
        "a-overprompt",
        "Instructions push a tool or a re-check on every task",
        _PROMPTING_DOC + "; " + _CONTEXT_POST,
        "Each line listed below tells Claude to reach for a tool or to re-check its own work every time. For "
        "the newest models Anthropic says such lines cause overuse and extra cost, and that Claude Opus 5 already "
        "checks its own work well. For each line, delete it or narrow it to when it applies, such as \"Use the "
        "X tool when you need Y\". Keep any line that names this project's own test, lint or build command." + _PLAN,
    ),
)
ADVISORY_IDS = tuple(item[0] for item in ADVISORY_INFO)


def frontmatter_field(text, key):
    """One field from a frontmatter block, folded values joined. None when the block or the field is missing."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    block = []
    for line in lines[1:]:
        if line.strip() in ("---", "..."):
            break
        block.append(line)
    else:
        return None
    for index, line in enumerate(block):
        match = re.match(re.escape(key) + r"\s*:(.*)$", line)
        if not match:
            continue
        value = match.group(1).strip()
        if value in ("", ">", "|", ">-", "|-", ">+", "|+"):
            parts = []
            for following in block[index + 1 :]:
                if following.strip() and not following.startswith((" ", "\t")):
                    break
                parts.append(following.strip())
            value = " ".join(part for part in parts if part)
        return value.strip("\"'").strip()
    return None


def _agent_files(base):
    """Every .md file under an agents folder, recursively, sorted. Links are not followed."""
    found = []
    if not _is_dir(base):
        return found
    for current, dirs, names in os.walk(base):
        dirs.sort()
        for name in sorted(names):
            path = Path(current) / name
            if name.endswith(".md") and _is_file(path) and not os.path.islink(path):
                found.append(path)
        if len(found) >= AGENT_FILE_LIMIT:
            break
    return found[:AGENT_FILE_LIMIT]


def _skill_problems(setup):
    long_lines, long_text = [], []
    skills = list(setup["user"]["skills"])
    for project in setup["projects"]:
        skills += project["skills"]
    seen = set()
    for skill in skills:
        if skill["path"] in seen:
            continue
        seen.add(skill["path"])
        text = read_text(skill["path"])
        lines = count_lines(text)
        if lines > SKILL_LINE_LIMIT:
            long_lines.append("%s: %d lines (%s)" % (skill["name"], lines, skill["path"]))
        size = len(frontmatter_field(text, "description") or "") + len(frontmatter_field(text, "when_to_use") or "")
        if size > SKILL_TEXT_LIMIT:
            long_text.append("%s: %d characters (%s)" % (skill["name"], size, skill["path"]))
    return long_lines, long_text


def _agent_problems(setup):
    folders = [Path(setup["home"]) / ".claude" / "agents"]
    folders += [Path(project["folder"]) / ".claude" / "agents" for project in setup["projects"]]
    seen, names, problems = set(), {}, []
    for folder in folders:
        for path in _agent_files(folder):
            if str(path) in seen:
                continue
            seen.add(str(path))
            text = read_text(path)
            name = frontmatter_name(text)
            wrong = []
            if not name:
                wrong.append("no name")
            elif name.startswith("-"):
                wrong.append("the name starts with a dash")
            elif ":" in name:
                wrong.append("the name has a colon")
            elif len(name) > AGENT_NAME_LIMIT:
                wrong.append("the name is over %d characters" % AGENT_NAME_LIMIT)
            if not frontmatter_field(text, "description"):
                wrong.append("no description")
            if wrong:
                problems.append("%s: %s" % (path, ", ".join(wrong)))
            if name:
                names.setdefault(name, []).append(str(path))
    dups = ["%s: used in %s" % (name, ", ".join(paths)) for name, paths in sorted(names.items()) if len(paths) > 1]
    return problems, dups


_VAR_PART = re.compile(r"\$\{[^}]*\}")
_SCHEME_WORD = re.compile(r"^\s*(?:bearer|basic)\b", re.IGNORECASE)


def _mcp_value_is_literal(value):
    """True when something besides ${...} parts, whitespace and a leading Bearer or Basic is left."""
    rest = _VAR_PART.sub("", value)
    rest = _SCHEME_WORD.sub("", rest, count=1)
    return bool(rest.strip())


def _mcp_secret_keys(node, secret, name="", depth=0):
    """Key names under a secret-looking key that hold a literal value. Nested objects and lists are walked."""
    if depth > 20:
        return []
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            hit = secret or bool(_SECRET_KEY.search(str(key)))
            found += _mcp_secret_keys(value, hit, str(key), depth + 1)
    elif isinstance(node, list):
        for value in node:
            found += _mcp_secret_keys(value, secret, name, depth + 1)
    elif secret and _mcp_scalar_literal(node):
        found.append(name)
    return found


def _mcp_scalar_literal(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return isinstance(value, str) and bool(value) and _mcp_value_is_literal(value)


def _mcp_problems(setup):
    invalid, literal = [], []
    for project in setup["projects"]:
        path = Path(project["folder"]) / ".mcp.json"
        if not _is_file(path) or os.path.islink(path):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            invalid.append("%s is not valid JSON" % path)
            continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if not isinstance(data, dict):
            invalid.append("%s does not hold a JSON object" % path)
            continue
        if not isinstance(servers, dict):
            continue
        for server, config in sorted(servers.items()):
            if not isinstance(config, dict):
                continue
            for field in ("env", "headers"):
                values = config.get(field)
                if not isinstance(values, dict):
                    continue
                for key in sorted(set(_mcp_secret_keys(values, False))):
                    literal.append("server %s, %s key %s (%s)" % (server, field, key, path))
    return invalid, literal


_SHOUT = re.compile(r"(?<![A-Za-z])(?:MUST(?: NOT)?|NEVER|ALWAYS|CRITICAL|IMPORTANT|REQUIRED|DO NOT|DON'T)(?![A-Za-z])")
_OVERPROMPT = re.compile(
    r"\bif (?:you are |you're )?(?:ever )?in doubt,? (?:always )?(?:use|call|run)\b"
    r"|\bdefault to using\b"
    r"|\bdouble[- ]check (?:your|the|all) (?:own )?(?:work|answers?|outputs?|code|changes)\b"
    r"|\bre-?verify (?:your|the|everything)\b"
    r"|\buse (?:a|another) (?:sub-?agent|agent|reviewer) to (?:verify|double[- ]check|check) your\b",
    re.IGNORECASE,
)


def _prose_with_numbers(text):
    """(line number, line) for every line outside ``` and ~~~ fences."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        mark = line.lstrip()[:3]
        if mark in ("```", "~~~"):
            fence = None if fence == mark else (fence or mark)
            continue
        if fence is None:
            yield number, line


def _instruction_texts(setup):
    """(path, text) for each loaded instructions file and each SKILL.md, once each.

    Imported files are left out: an import can point at any file, so its lines are never quoted.
    """
    texts, seen = [], set()
    for entry in _loaded_files(setup):
        if entry["path"] not in seen:
            seen.add(entry["path"])
            texts.append((entry["path"], entry.get("text") or read_text(entry["path"])))
    skills = list(setup["user"]["skills"])
    for project in setup["projects"]:
        skills += project["skills"]
    for skill in skills:
        if skill["path"] not in seen:
            seen.add(skill["path"])
            texts.append((skill["path"], read_text(skill["path"])))
    return texts


def _prompting_problems(setup):
    shouting, overprompt = [], []
    for path, text in _instruction_texts(setup):
        words, lines = [], []
        for number, line in _prose_with_numbers(text):
            words += _SHOUT.findall(line)
            if _OVERPROMPT.search(line):
                lines.append("%s, line %d: %s" % (path, number, _quote(line)))
        if len(words) >= SHOUT_LIMIT:
            common = sorted(set(words), key=lambda word: (-words.count(word), word))[:3]
            shouting.append("%s: %d all-caps rule words, such as %s" % (path, len(words), ", ".join(common)))
        overprompt += lines
    return shouting, overprompt


def advisory_items(setup):
    """The advisory findings as dicts (id, title, found, prompt, source), in a fixed order. Only ids with a hit."""
    long_lines, long_text = _skill_problems(setup)
    frontmatter, dups = _agent_problems(setup)
    invalid, literal = _mcp_problems(setup)
    shouting, overprompt = _prompting_problems(setup)
    hits = {
        "a-skill-long": long_lines,
        "a-skill-desc-long": long_text,
        "a-agent-frontmatter": frontmatter,
        "a-agent-dup-name": dups,
        "a-mcp-invalid": invalid,
        "a-mcp-literal-secret": literal,
        "a-shouting": shouting,
        "a-overprompt": overprompt,
    }
    items = []
    hits.update(practice_hits(setup))
    for item_id, title, source, prompt in ADVISORY_INFO + PRACTICE_INFO:
        if hits[item_id]:
            items.append(
                {"id": item_id, "title": title, "found": hits[item_id], "prompt": prompt, "source": "%s (%s)" % (source, DOCS_LABEL)}
            )
    return items


# ---------------------------------------------------------------------------
# Also worth a look, from Anthropic's Dec 2026 post on Claude Code best practices. Not scored.
# ---------------------------------------------------------------------------
# Same rules as the items above: read only, never in the score, --json, --data or --evidence. Kept in their own
# table so the list above stays as it is. Our notes on the post: references/claude-dev-blog/.

_PRACTICES_POST = (
    "Anthropic (Lydia Hallie), Rethinking Claude Code best practices, 2026-12-16, "
    "https://claude.dev/blog/rethinking-claude-code-best-practices/"
)
_VERIFY_POST = (
    "Anthropic, How the Claude Code team thinks about verification, 2026-11-16, "
    "https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/"
)
CODEBASE_LINE_LIMIT = 3  # lines that describe folders in one file before it is listed
PROCEDURE_STEP_LIMIT = 5  # numbered steps in a row in an instructions file before they are listed
HOOK_SCRIPT_LIMIT = 200000  # bytes of a hook script that are read
STOP_EVENTS = ("Stop", "SubagentStop")

PRACTICE_INFO = (
    (
        "a-codebase-description",
        "Instructions describe the code, such as the folder layout",
        _PRACTICES_POST,
        "Each file listed below spends lines on describing the code, such as what each folder holds. Claude reads "
        "the code anyway, and such a description goes out of date. Remove those lines. Keep only what Claude "
        "cannot see in the code, such as the exact command that runs the tests or a trap that cost us time "
        "before." + _PLAN,
    ),
    (
        "a-think-hard",
        "Instructions ask Claude to think hard or be thorough",
        _PRACTICES_POST,
        "Each line listed below asks Claude to think hard, think step by step or be thorough. The effort level "
        "sets that now (/effort), so the line adds nothing. Delete each line, or keep only the part that says "
        "what matters for this project." + _PLAN,
    ),
    (
        "a-procedure-in-instructions",
        "An instructions file holds a step-by-step procedure",
        _PRACTICES_POST,
        "Each place listed below is a numbered procedure in an instructions file, which loads in every session. "
        "Claude can pick the steps when it knows the goal. For each one, either replace it with one line that "
        "says the goal, or, if it is a real procedure such as a release, move it into a skill in "
        ".claude/skills/<name>/SKILL.md with a description that says when to use it, and leave one line that "
        "points to the skill." + _PLAN,
    ),
    (
        "a-broad-allow",
        "An allow rule lets Claude run a command that is hard to undo",
        _PRACTICES_POST,
        "Each allow rule listed below matches more than it looks: Bash(git push *) also matches git push --force. "
        "Remove each rule you no longer need (/permissions shows them), or narrow it to the exact command. Let "
        "auto mode approve everyday commands instead, and add deny rules for what cannot be undone, such as "
        "Bash(git * --hard*), Bash(git clean *) and Bash(gh pr merge *)." + _SECRET + _PLAN,
    ),
    (
        "a-stop-hook-exit-one",
        "A Stop hook exits with 1, so a failed check does not send Claude back",
        _PRACTICES_POST,
        "Each Stop hook listed below can exit with code 1 but never with 2. Claude Code reads exit 1 as a broken "
        "hook, so Claude stops anyway. Only exit 2 sends Claude back to work, with what the hook wrote to stderr. "
        "In each hook, exit 0 when the checks pass, write the failure to stderr and exit 2 when they fail, and give "
        "up after a few tries so it cannot loop." + _SECRET + _PLAN,
    ),
    (
        "a-no-verify-skill",
        "No verify skill shows Claude how to run and check this project",
        _PRACTICES_POST + "; " + _VERIFY_POST,
        "The projects listed below have code but no skill named verify. Write .claude/skills/verify/SKILL.md that "
        "says how to check a change by really running this project from a fresh clone, without a screen: how to "
        "install, start it and load test data, then for each change try the changed part, try one thing that "
        "should fail, and show the output. Ask me for any command you cannot find in the repo. If a plugin "
        "already gives me such a skill, tell me and change nothing." + _PLAN,
    ),
    (
        "a-no-review-md",
        "No REVIEW.md tells a reviewer what matters in this repo",
        _PRACTICES_POST + "; " + _VERIFY_POST,
        "The projects listed below have code but no REVIEW.md. Claude's code review reads it from the default "
        "branch, so a pull request cannot change its own rules. Draft a short REVIEW.md at the repository root "
        "for me to edit: what counts as an important finding here, that every finding needs a file and a line as "
        "evidence, what to skip (such as lockfiles and generated code), and at most five small nits per review. "
        "Ask me what has gone wrong in past changes before you write it." + _PLAN,
    ),
)
PRACTICE_IDS = tuple(item[0] for item in PRACTICE_INFO)

_TREE = re.compile(r"[├└]──|^\s*│")
_FOLDER_LINE = re.compile(
    r"""(?x)
      ^\s*(?:[-*+]\s+|\|\s*)?`?\.?/?[\w.@-]+(?:/[\w.@-]+)*/`?\s*(?:[-:|]|\u2013|\u2014)\s+\S
    | ^\s*(?:[-*+]\s+)?`?[\w./@-]+`?\s+(?:directory|folder)\s*(?:[-:]|\u2013|\u2014)\s+\S
    | \b(?:the\s+)?`?[\w./@-]+`?\s+(?:directory|folder)\s+(?:contains|holds|has|is\s+where|stores)\b
    """
)
_LAYOUT_HEADING = re.compile(
    r"^\s*#{1,6}\s*(?:project\s+|repo(?:sitory)?\s+|code(?:base)?\s+|folder\s+|directory\s+|file\s+)?"
    r"(?:structure|layout|map|tree)\s*$",
    re.IGNORECASE,
)
_THINK_HARD = re.compile(
    r"\b(?:think\s+(?:really\s+|very\s+)?(?:hard|harder|deeply|carefully)|ultrathink|megathink"
    r"|think\s+step[- ]by[- ]step|be\s+(?:very\s+|extra\s+)?thorough)\b",
    re.IGNORECASE,
)
_NUMBERED_STEP = re.compile(r"^\s{0,3}\d{1,2}[.)]\s+\S")
# Commands that act outside the machine or cannot be undone. A rule whose fixed start is any of these, or a
# shorter start that covers one (Bash(git *) covers git push), is listed.
RISKY_COMMANDS = (
    "git push", "git reset", "git clean", "git checkout --", "git restore", "git stash drop", "git branch -D",
    "gh pr merge", "gh api", "gh repo delete", "gh release", "rm", "sudo", "curl", "wget", "ssh", "scp",
    "rsync", "npm publish", "pnpm publish", "yarn publish", "twine upload", "cargo publish", "docker push",
    "kubectl", "terraform", "aws", "gcloud", "psql", "mysql", "dropdb",
)
_SHELL_RULE = re.compile(r"^Bash\((.*)\)$", re.DOTALL)
_EXIT_ONE = re.compile(r"(?:\bexit|\bsys\.exit|process\.exit)\s*\(?\s*1\b")
_EXIT_TWO = re.compile(r"(?:\bexit|\bsys\.exit|process\.exit)\s*\(?\s*2\b")
_SCRIPT_WORD = re.compile(r"""["']?([^\s"';|&]+\.(?:sh|bash|py|js|mjs|ts|rb))["']?""")


def _instruction_files(setup):
    """(path, text) for each loaded instructions file, once each. Imports and skills are left out."""
    return [(entry["path"], entry.get("text") or read_text(entry["path"])) for entry in _loaded_files(setup)]


def _with_fences(text):
    """(line number, line, inside a fence) for every line."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        mark = line.lstrip()[:3]
        if mark in ("```", "~~~"):
            fence = None if fence == mark else (fence or mark)
            yield number, line, True
            continue
        yield number, line, fence is not None


def _codebase_problems(setup):
    found = []
    for path, text in _instruction_files(setup):
        hits, heading = [], None
        for number, line, fenced in _with_fences(text):
            if _TREE.search(line):
                hits.append((number, line))
            elif not fenced and _LAYOUT_HEADING.match(line):
                heading = heading or (number, line)
            elif not fenced and _FOLDER_LINE.search(line):
                hits.append((number, line))
        if len(hits) >= CODEBASE_LINE_LIMIT or (heading and hits):
            first = heading or hits[0]
            found.append(
                "%s: %d lines describe folders, from line %d: %s" % (path, len(hits), first[0], _quote(first[1], 80))
            )
    return found


def _think_hard_lines(setup):
    texts = _instruction_files(setup)
    seen = {path for path, _ in texts}
    skills = list(setup["user"]["skills"])
    for project in setup["projects"]:
        skills += project["skills"]
    for skill in skills:
        if skill["path"] not in seen:
            seen.add(skill["path"])
            texts.append((skill["path"], read_text(skill["path"])))
    found = []
    for path, text in texts:
        for number, line, fenced in _with_fences(text):
            if not fenced and _THINK_HARD.search(line):
                found.append("%s, line %d: %s" % (path, number, _quote(line)))
    return found


def _procedure_runs(setup):
    found = []
    for path, text in _instruction_files(setup):
        heading, run, run_heading = None, [], None

        def close():
            if len(run) >= PROCEDURE_STEP_LIMIT:
                under = " under %s" % _quote(run_heading, 60) if run_heading else ""
                found.append("%s, lines %d to %d: %d numbered steps%s" % (path, run[0], run[-1], len(run), under))

        for number, line, fenced in _with_fences(text):
            if fenced:
                continue
            if line.lstrip().startswith("#"):
                close()
                run, heading = [], line.strip()
            elif _NUMBERED_STEP.match(line):
                if not run:
                    run_heading = heading
                run.append(number)
            elif line.strip() and not line.startswith((" ", "\t")) and not line.lstrip().startswith(("-", "*", "+")):
                close()
                run = []
        close()
    return found


def _risky_covered(rule):
    """The risky commands an allow rule covers, or [] when it covers none. Rules with no * are exact."""
    match = _SHELL_RULE.match(rule.strip())
    if not match:
        return []
    pattern = match.group(1).replace(":*", " *")
    if "*" not in pattern:
        return []
    head = " ".join(pattern.split("*", 1)[0].split())
    if not head:
        return []  # the tool alone, or (*): check 6 of the scored checks covers it
    covered = []
    for command in RISKY_COMMANDS:
        if command == head or command.startswith(head + " ") or head.startswith(command + " "):
            covered.append(command)
        elif command.startswith(head) and " " not in head and len(head) >= 2 and pattern.split("*", 1)[0] == head:
            covered.append(command)  # Bash(gi*) or Bash(git*): the start runs straight into the *
    return covered


def _broad_allow_rules(setup):
    found = []
    for settings in _settings_files(setup):
        allow = _permissions(settings).get("allow") if settings.get("data") else None
        if not isinstance(allow, list):
            continue
        for rule in allow:
            if not isinstance(rule, str):
                continue
            covered = _risky_covered(rule)
            if covered:
                more = " and %d more" % (len(covered) - 3) if len(covered) > 3 else ""
                found.append(
                    "%s in %s also allows %s%s" % (_quote(rule, 80), settings["path"], ", ".join(covered[:3]), more)
                )
    return found


def _hook_commands(settings, events):
    """(event, command text) for each command hook under the given events."""
    hooks = (settings.get("data") or {}).get("hooks")
    out = []
    if not isinstance(hooks, dict):
        return out
    for event in events:
        for entry in hooks.get(event) or []:
            inner = entry.get("hooks") if isinstance(entry, dict) else None
            for hook in inner if isinstance(inner, list) else []:
                if not isinstance(hook, dict) or hook.get("type", "command") != "command":
                    continue
                parts = [hook.get("command")]
                args = hook.get("args")
                if isinstance(args, list):
                    parts += args
                text = " ".join(part for part in parts if isinstance(part, str))
                if text:
                    out.append((event, text))
    return out


def _hook_script_paths(text, folder, home):
    """Script files a hook command names, with ${CLAUDE_PROJECT_DIR} and ~ filled in. Only files that exist."""
    paths = []
    for word in _SCRIPT_WORD.findall(text):
        word = word.replace("${CLAUDE_PROJECT_DIR}", str(folder)).replace("$CLAUDE_PROJECT_DIR", str(folder))
        if word.startswith("~/"):
            word = str(home) + word[1:]
        if "$" in word:
            continue
        path = Path(word) if os.path.isabs(word) else Path(folder) / word
        if _is_file(path):
            paths.append(path)
    return paths


def _stop_hook_problems(setup):
    home = Path(setup["home"])
    places = [(setup["user"]["settings"], home)]
    for project in setup["projects"]:
        places += [(settings, Path(project["folder"])) for settings in project["settings"]]
    found, seen = [], set()
    for settings, folder in places:
        if not settings.get("data"):
            continue
        for event, command in _hook_commands(settings, STOP_EVENTS):
            key = (settings["path"], command)
            if key in seen:
                continue
            seen.add(key)
            body, where = command, "its command"
            for path in _hook_script_paths(command, folder, home):
                try:
                    with open(path, "r", encoding="utf-8", errors="replace") as handle:
                        body += "\n" + handle.read(HOOK_SCRIPT_LIMIT)
                    where = str(path)
                except OSError:
                    continue
            if _EXIT_ONE.search(body) and not _EXIT_TWO.search(body):
                found.append("a %s hook in %s: %s exits 1 and never 2" % (event, settings["path"], where))
    return found


def _has_verify_skill(setup, project):
    return any("verify" in skill["name"].lower() for skill in setup["user"]["skills"] + project["skills"])


def _has_review_md(project):
    folder = Path(project["folder"])
    places = {folder, repository_root(folder)}
    return any(_is_file(place / sub / "REVIEW.md") for place in places for sub in ("", ".claude", ".github"))


def practice_hits(setup):
    """{id: found lines} for every item in PRACTICE_INFO."""
    code = [project for project in setup["projects"] if project["has_code"]]
    return {
        "a-codebase-description": _codebase_problems(setup),
        "a-think-hard": _think_hard_lines(setup),
        "a-procedure-in-instructions": _procedure_runs(setup),
        "a-broad-allow": _broad_allow_rules(setup),
        "a-stop-hook-exit-one": _stop_hook_problems(setup),
        "a-no-verify-skill": [
            "%s: no skill with verify in its name in %s or the user's skills"
            % (p["folder"], Path(p["folder"]) / ".claude" / "skills")
            for p in code
            if not _has_verify_skill(setup, p)
        ],
        "a-no-review-md": [
            "%s: no REVIEW.md in the folder or at the repository root" % p["folder"] for p in code if not _has_review_md(p)
        ],
    }


def _advisory_title(item_id):
    for known, title, _source, _prompt in ADVISORY_INFO + PRACTICE_INFO:
        if known == item_id:
            return title
    return None


def _advisory_rows(item, show_prompt=True):
    rows = [item["title"], "Source: " + item["source"]]
    if not show_prompt:
        return rows + ["Its fix prompt is in your plan above."]
    return rows + _paste_rows(item["prompt"], item["found"])


def _paste_rows(prompt, found):
    return [PASTE_LABEL] + _prompt_lines(prompt) + [FOUND_LABEL] + ["- " + line for line in found]


# ---------------------------------------------------------------------------
# Your plan this week: at most three gaps, one next step each
# ---------------------------------------------------------------------------

PLAN_HEADING = "Your plan this week"
PLAN_SIZE = 3
_PLAN_ID = re.compile(r"^(c\d{1,2}|a-[a-z-]{1,30})$")
SNAPSHOT_HOLDS = (
    "This week's snapshot holds your scores, the check names and the ids of this plan. It holds no file text and no "
    "folder paths. It leaves this machine only if you save it to a shared folder."
)


def build_plan(results, advisory):
    """At most three items: scored failures first, in report order, then advisory ones."""
    items = []
    for r in _with_outcome(results, "failed"):
        items.append(
            {
                "id": "c%d" % r["number"],
                "title": "%s (check %d)" % (r["title"], r["number"]),
                "prompt": fix_prompt(r["number"]),
                "found": r["found"],
                "source": None,
            }
        )
    for item in advisory:
        items.append(dict(item, title="%s (not scored)" % item["title"]))
    return items[:PLAN_SIZE]


def plan_of(snapshot):
    """The plan ids a snapshot holds. An empty list when there are none or the key is malformed."""
    try:
        plan = snapshot.get("plan")
    except AttributeError:
        return []
    if not isinstance(plan, list) or len(plan) > PLAN_SIZE:
        return []
    if not all(isinstance(item, str) and _PLAN_ID.match(item) for item in plan):
        return []
    return list(plan)


def _plan_title(plan_id):
    if plan_id.startswith("c"):
        number = int(plan_id[1:])
        return "%s (check %d)" % (CHECKS[number - 1][0], number) if 1 <= number <= len(CHECKS) else None
    title = _advisory_title(plan_id)
    return "%s (not scored)" % title if title else None


def plan_closure(last_plan, results, advisory):
    """(id, word) for each id of last week's plan. Closed, Still open, or Can't tell."""
    outcomes = {"c%d" % r["number"]: r["outcome"] for r in results}
    open_now = {item["id"] for item in advisory}
    rows = []
    for plan_id in last_plan:
        if plan_id in outcomes:
            word = {"passed": "Closed", "failed": "Still open"}.get(outcomes[plan_id], "Can't tell")
        elif plan_id in ADVISORY_IDS + PRACTICE_IDS:
            word = "Still open" if plan_id in open_now else "Closed"
        else:
            word = "Can't tell"
        rows.append((plan_id, word))
    return rows


def plan_rows(plan, closure, last_date):
    """The plan section as lines (without the heading)."""
    rows = []
    if closure:
        rows.append("Last week's plan (%s):" % last_date)
        for plan_id, word in closure:
            rows.append("  %s: %s" % (word, _plan_title(plan_id) or plan_id))
        rows.append("")
    if not plan:
        rows.append("Nothing open this week, so there is no plan to follow.")
    for number, item in enumerate(plan, 1):
        rows.append("%d. %s" % (number, item["title"]))
        if item["source"]:
            rows.append("  Source: " + item["source"])
        rows += ["  " + row for row in _paste_rows(item["prompt"], item["found"])]
    rows += ["", SNAPSHOT_HOLDS]
    return rows


# ---------------------------------------------------------------------------
# Weekly snapshots, progress, the nudge and the team view
# ---------------------------------------------------------------------------
# A snapshot holds numbers and fixed words only. It holds no "found" text, because that can quote file
# lines, and snapshots get shared.

SNAPSHOT_SCHEMA = 1
WEEKS_DIR = Path(".claude-hygiene") / "weeks"  # under home, and not under ~/.claude
NAME_OK = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SNAPSHOT_MAX_BYTES = 100000
HISTORY_WEEKS = 4
OUTCOMES = ("passed", "failed", "not_counted")
NUDGE_TOP = 3
CLOSING_LINE = "To get the paste-in prompt for a fix, run the check in your project folder."


_SETUP_ID = re.compile(r"^[0-9a-f]{8}$")
TEAM_DAYS = 14


def setup_id(folders):
    """Eight hex characters that tell one set of folders from another, without keeping a path."""
    joined = "\n".join(sorted(str(folder) for folder in folders))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:8]


def _plural(count, one, many):
    return "%d %s" % (count, one if count == 1 else many)


def _checks_passed(passed, counted):
    return "%d of %d %s passed" % (passed, counted, "check" if counted == 1 else "checks")


def make_snapshot(folders, results, structure, today, name, plan=None):
    areas = {area: {"passed": passed, "counted": counted} for area, passed, counted in area_scores(results)}
    snapshot = {
        "schema": SNAPSHOT_SCHEMA,
        "date": today,
        "name": name or "",
        "setup_id": setup_id(folders),
        "score": score(results),
        "areas": areas,
        "level": level_number(structure) if structure else 0,
        "checks": [
            {"number": r["number"], "short": r["short"], "area": check_area(r["number"]), "outcome": r["outcome"]}
            for r in results
        ],
    }
    if plan is not None:
        snapshot["plan"] = list(plan)
    return snapshot


def snapshot_path(directory, setup, today, name):
    return Path(directory) / ("%s-%s-%s.json" % (name, setup, today) if name else "%s-%s.json" % (setup, today))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def valid_snapshot(data):
    """True for a schema 1 snapshot of the shape make_snapshot writes."""
    try:
        if not isinstance(data, dict) or data.get("schema") != SNAPSHOT_SCHEMA:
            return False
        if not (isinstance(data["date"], str) and _DATE.match(data["date"]) and isinstance(data["name"], str)):
            return False
        if not (isinstance(data["setup_id"], str) and _SETUP_ID.match(data["setup_id"])):
            return False
        total = data["score"]
        if not (_is_int(total["passed"]) and _is_int(total["counted"])):
            return False
        for area in AREAS:
            if not (_is_int(data["areas"][area]["passed"]) and _is_int(data["areas"][area]["counted"])):
                return False
        if not _is_int(data["level"]) or not isinstance(data["checks"], list):
            return False
        for entry in data["checks"]:
            if not (_is_int(entry["number"]) and 1 <= entry["number"] <= len(CHECKS) and entry["outcome"] in OUTCOMES):
                return False
    except (KeyError, TypeError):
        return False
    return True


def read_snapshot(path):
    """The snapshot in a file, or None when it is not a valid one. A link is never followed."""
    try:
        if os.path.islink(path) or os.stat(path).st_size > SNAPSHOT_MAX_BYTES:
            return None
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return data if valid_snapshot(data) else None


def _outcomes(snapshot):
    return {entry["number"]: entry["outcome"] for entry in snapshot["checks"]}


def _short(number):
    return CHECKS[number - 1][1]


def compare_snapshots(previous, current):
    """Check numbers fixed, still failing and newly failing between two snapshots."""
    before, now = _outcomes(previous), _outcomes(current)
    fixed = [n for n in sorted(now) if before.get(n) == "failed" and now[n] == "passed"]
    still = [n for n in sorted(now) if before.get(n) == "failed" and now[n] == "failed"]
    new = [n for n in sorted(now) if now[n] == "failed" and before.get(n) != "failed"]
    return fixed, still, new


def _names(numbers):
    return ", ".join("%d (%s)" % (n, _short(n)) for n in numbers)


def earlier_snapshots(directory, snapshot):
    """Valid snapshots in the folder for the same setup and name, dated before this one, oldest first."""
    found = []
    try:
        paths = sorted(Path(directory).glob("*.json"))
    except OSError:
        return []
    for path in paths:
        other = read_snapshot(path)
        if other and other["name"] == snapshot["name"] and other["setup_id"] == snapshot["setup_id"]:
            if other["date"] < snapshot["date"]:
                found.append(other)
    return sorted(found, key=lambda s: s["date"])


def _week_score(snapshot):
    total = snapshot["score"]
    return "%d of %d" % (total["passed"], total["counted"]) if total["counted"] else "not counted"


def progress_rows(earlier, snapshot):
    """The Progress section as lines. earlier: snapshots dated before this one, oldest first."""
    if not earlier:
        return ["This is your first snapshot (%s). The next weekly run will show what changed." % snapshot["date"]]
    last = earlier[-1]
    fixed, still, new = compare_snapshots(last, snapshot)
    rows = ["Fixed since %s: %s" % (last["date"], _names(fixed) if fixed else "nothing yet")]
    if still:
        rows.append("Still to improve: " + _names(still))
    if new:
        rows.append("New since %s: %s" % (last["date"], _names(new)))
    # One snapshot for each ISO week, the latest in that week, so daily runs are not weeks.
    by_week = {}
    for entry in earlier + [snapshot]:
        year, week, _day = datetime.date.fromisoformat(entry["date"]).isocalendar()
        if (year, week) not in by_week or by_week[(year, week)]["date"] <= entry["date"]:
            by_week[(year, week)] = entry
    history = [by_week[key] for key in sorted(by_week)][-HISTORY_WEEKS:]
    for number, entry in enumerate(history, 1):
        rows.append("Week %d (%s): %s" % (number, entry["date"], _week_score(entry)))
    return rows


def nudge_lines(results, fixed_since=None):
    """A short message to paste into team chat: the score and at most three fixes."""
    failed = _with_outcome(results, "failed")
    total = score(results)
    if total["counted"]:
        lines = ["Claude Code setup check: %s." % _checks_passed(total["passed"], total["counted"])]
    else:
        lines = ["Claude Code setup check: " + NO_SCORE]
    if failed:
        lines.append("Top fixes:")
        lines += ["- %s (%s)" % (r["title"], check_area(r["number"])) for r in failed[:NUDGE_TOP]]
    elif total["counted"]:
        lines.append(NOTHING_TO_IMPROVE)
    if fixed_since is not None:
        date, numbers = fixed_since
        shown = ", ".join(_short(n) for n in numbers[:NUDGE_TOP])
        if len(numbers) > NUDGE_TOP:
            shown += ", and %d more" % (len(numbers) - NUDGE_TOP)
        lines.append("Fixed since %s: %s" % (date, shown if numbers else "nothing yet"))
    lines.append(CLOSING_LINE)
    return lines


def collect_team(directory):
    """(valid snapshots with their paths, count of .json files skipped) under a folder, recursively."""
    snapshots, skipped = [], 0
    for current, dirs, names in os.walk(directory):
        dirs.sort()
        for file_name in sorted(names):
            if not file_name.endswith(".json"):
                continue
            path = Path(current) / file_name
            data = read_snapshot(path)
            if data is None:
                skipped += 1
            else:
                snapshots.append((path, data))
    return snapshots, skipped


def team_people(snapshots):
    """Rows of the team view: (person, label, snapshots oldest first), one for each person and setup.

    A person with more than one setup gets name, name (2), and so on, in the order of the setup ids.
    """
    groups = {}
    for path, data in snapshots:
        person = data["name"] or path.parent.name or "unknown"
        groups.setdefault((person, data["setup_id"]), []).append(data)
    rows, seen = [], {}
    for (person, _setup), items in sorted(groups.items()):
        seen[person] = seen.get(person, 0) + 1
        label = person if seen[person] == 1 else "%s (%d)" % (person, seen[person])
        rows.append((person, label, sorted(items, key=lambda s: s["date"])))
    return rows


TEAM_MIN = 3
WHO_SEES_WHAT = (
    "Who sees what: the owner sees team totals and open gaps. File text, folder paths and settings values "
    "never leave a person's machine."
)
PERSONAL_COMMAND = "python3 hygiene_check.py --weekly --name YOUR_NAME YOUR_PROJECT_FOLDER"


def _person_id(row):
    """One person for counting. A named person is their name. Each unnamed setup is its own person."""
    _person, _label, items = row
    last = items[-1]
    return last["name"] if last["name"] else "\0unnamed:%s" % last["setup_id"]


def _gap_rows(number, rows_in, failing, closed, named_passing):
    """One gap of the owner view: how many people have it, how many closed it, who can help, the nudge."""
    people = {_person_id(row) for row in rows_in}
    title, area = CHECKS[number - 1][0], check_area(number)
    candidates = named_passing - failing
    helper = None
    if len(failing) >= 2 and candidates:
        helper = min(candidates, key=lambda name: hashlib.sha256(("%d:%s" % (number, name)).encode("utf-8")).hexdigest())
    rows = [
        "%s (%s)" % (title, area),
        "  %d of %s have this open. %s closed it since their previous snapshot."
        % (len(failing), _plural(len(people), "person", "people"), _plural(len(closed), "person", "people")),
    ]
    if len(failing) >= 2:
        rows.append("  Can help: %s" % (helper or "nobody named yet"))
    rows.append("  Nudge for everyone (paste into team chat):")
    nudge = (
        "Team setup check, one fix: %s. Each person gets the ready fix prompt by running "
        "python3 hygiene_check.py --weekly in their own project folder." % title
    )
    if helper:
        nudge += " %s can help if you get stuck." % helper
    rows += ["    " + line for line in textwrap.wrap(nudge, PROMPT_WIDTH)]
    return rows


def render_team(directory, snapshots, skipped, today=None, team_min=TEAM_MIN):
    """The owner view. It shows team totals and open gaps, never one person's score and never a person for a weakness."""
    today = today or datetime.date.today().isoformat()
    lines = ["Team view: %s" % directory, WHO_SEES_WHAT, ""]
    skipped_line = "%d .json file(s) were not snapshots and were skipped." % skipped
    if not snapshots:
        lines.append("No snapshots here yet.")
        lines.append("Each person runs the check with --weekly. Then put their snapshot files in this folder.")
        if skipped:
            lines.append(skipped_line)
        return lines
    cutoff = (datetime.date.fromisoformat(today) - datetime.timedelta(days=TEAM_DAYS)).isoformat()
    everyone = team_people(snapshots)
    rows_in = [row for row in everyone if row[2][-1]["date"] >= cutoff]
    old = [row for row in everyone if row[2][-1]["date"] < cutoff]
    people = sorted({_person_id(row) for row in rows_in})
    if not rows_in:
        lines.append("No snapshot is from the last %d days." % TEAM_DAYS)
    if old:
        lines.append("%s older than %d days and not counted." % (_plural(len(old), "snapshot series is", "snapshot series are"), TEAM_DAYS))
    unnamed = sum(1 for _p, _l, items in rows_in if not items[-1]["name"])

    if rows_in and len(people) < team_min:
        lines += [
            "The team view starts at %d people. This folder has %s from the last %d days, so there is no team table."
            % (team_min, _plural(len(people), "person", "people"), TEAM_DAYS),
            "Until then, each person's weekly run is their own plan.",
            "To see your own plan, run: " + PERSONAL_COMMAND,
        ]
    elif rows_in:
        lines += ["Team totals, from each person's latest snapshot (%s):" % _plural(len(people), "person", "people")]
        for area in AREAS:
            passed = counted = 0
            for _person, _label, items in rows_in:
                info = items[-1]["areas"][area]
                passed, counted = passed + info["passed"], counted + info["counted"]
            lines.append("  %s: %s" % (area, "%d of %d checks passed" % (passed, counted) if counted else "not counted"))

        failing, closed, passing = {}, {}, {}
        for row in rows_in:
            person, items = _person_id(row), row[2]
            for number, outcome in _outcomes(items[-1]).items():
                if outcome == "failed":
                    failing.setdefault(number, set()).add(person)
                elif outcome == "passed" and items[-1]["name"]:
                    passing.setdefault(number, set()).add(person)
            if len(items) > 1:
                for number in compare_snapshots(items[-2], items[-1])[0]:
                    closed.setdefault(number, set()).add(person)
        top = sorted(failing.items(), key=lambda pair: (-len(pair[1]), pair[0]))[:NUDGE_TOP]
        lines += ["", "Top gaps, one next step each"]
        if top:
            for position, (number, who) in enumerate(top, 1):
                rows = _gap_rows(number, rows_in, who, closed.get(number, set()), passing.get(number, set()))
                lines += ["%d. %s" % (position, rows[0])] + rows[1:]
        else:
            lines.append("No check is failing for anyone.")
    if rows_in and unnamed:
        lines += [
            "",
            "%s no name, so nobody is named as a helper for them. Ask each person to add --name when they run --weekly."
            % _plural(unnamed, "snapshot series has", "snapshot series have"),
        ]
    if skipped:
        lines += ["", skipped_line]
    return lines


REPORT_NAME = "claude-setup-report.pdf"


def main(argv=None, home=None, out=None, err=None, today=None):
    out = out or sys.stdout
    err = err or sys.stderr
    home = Path(home) if home else Path.home()
    parser = argparse.ArgumentParser(
        prog="hygiene_check.py",
        description="Check a Claude Code setup and print a score with what to improve. "
        "It reads setup files only, changes none of them and sends nothing. "
        "It saves the same result as a PDF report, and that is the only file it writes. "
        "The one exception is --weekly, which also saves one small snapshot file outside your Claude setup.",
    )
    parser.add_argument("folders", nargs="*", help="project folders to check (default: the current folder)")
    parser.add_argument("--pdf", metavar="FILE", help="where to save the PDF report (default: %s in your home folder)" % REPORT_NAME)
    parser.add_argument(
        "--advice", metavar="FILE", help="a text file of advice written by Claude; it is added to the PDF under its own heading"
    )
    parser.add_argument(
        "--data",
        action="store_true",
        help="print the fixed text of the 13 checks (title, short name, source), tab separated, and stop; the bash edition embeds it",
    )
    parser.add_argument("--json", action="store_true", help="print the result as JSON (for tests; the shape may change)")
    parser.add_argument(
        "--evidence", action="store_true", help="print the evidence behind each check as markdown (the file EVIDENCE.md) and stop"
    )
    parser.add_argument(
        "--weekly",
        action="store_true",
        help="also save a small snapshot (no file text) and show your progress since the last one; "
        "the folder is ~/.claude-hygiene/weeks/ unless you set --weekly-dir",
    )
    parser.add_argument("--weekly-dir", metavar="DIR", help="where --weekly saves the snapshot")
    parser.add_argument(
        "--name", metavar="NAME", help="your name on the snapshot; letters, digits, dash, underscore and dot only"
    )
    parser.add_argument(
        "--nudge", action="store_true", help="print a short message for team chat (score and top 3 fixes) and stop; saves no PDF"
    )
    parser.add_argument(
        "--team", metavar="DIR", help="read the snapshots under DIR and print a team view; reads only and needs no project folder"
    )
    parser.add_argument(
        "--team-min",
        metavar="N",
        type=int,
        default=TEAM_MIN,
        help="with --team: the number of people from which the team view is shown (default %d)" % TEAM_MIN,
    )
    args = parser.parse_args(argv)

    if args.evidence:
        out.write(render_evidence_markdown())
        return 0
    if args.data:
        out.write(render_data())
        return 0

    if args.name is not None and not NAME_OK.match(args.name):
        print("The name may use letters, digits, dash, underscore and dot only (up to 64): %s" % _visible(args.name), file=err)
        return 2

    if args.team_min < 1:
        print("--team-min must be 1 or more.", file=err)
        return 2

    if args.team:
        team = Path(args.team).expanduser()
        if not _is_dir(team):
            print("Not a folder: %s" % team, file=err)
            return 2
        snapshots, skipped = collect_team(team)
        shown = render_team(team, snapshots, skipped, today or datetime.date.today().isoformat(), args.team_min)
        out.write("\n".join(_visible(line) for line in shown) + "\n")
        return 0

    folders = []
    for name in args.folders or [os.getcwd()]:
        folder = Path(name).expanduser().resolve()
        if not _is_dir(folder):
            print("Not a folder: %s" % folder, file=err)
            return 2
        if folder not in folders:
            folders.append(folder)
    report = Path(args.pdf).expanduser() if args.pdf else home / REPORT_NAME
    # The report must never land on top of a setup file.
    if report.suffix.lower() != ".pdf":
        print("The report name must end in .pdf: %s" % report, file=err)
        return 2
    if os.path.islink(report):
        print("The report cannot be saved through a link: %s" % report, file=err)
        return 2

    names = [str(folder) for folder in folders]
    weeks = None
    if args.weekly:
        weeks = Path(args.weekly_dir).expanduser() if args.weekly_dir else home / WEEKS_DIR
        # resolve() follows every link in the path, so a linked parent shows where the folder really is.
        claude_home = (home / ".claude").resolve()
        real = weeks.resolve()
        if real == claude_home or claude_home in real.parents:
            print("The snapshot folder must be outside your Claude setup folder (%s): %s" % (claude_home, weeks), file=err)
            return 2
        target = snapshot_path(weeks, setup_id(names), today or datetime.date.today().isoformat(), args.name)
        if os.path.islink(weeks) or os.path.islink(target):
            print("The snapshot cannot be saved through a link: %s" % weeks, file=err)
            return 2

    advice = None
    if args.advice:
        advice_file = Path(args.advice).expanduser()
        try:
            if os.path.islink(advice_file) or advice_file.stat().st_size > ADVICE_MAX_BYTES:
                raise ValueError
            advice = advice_file.read_text(encoding="utf-8")
        except (OSError, ValueError):
            print("The advice file must be a plain text file under %d bytes: %s" % (ADVICE_MAX_BYTES, advice_file), file=err)
            return 2

    setup = discover(home, folders)
    results = run_checks(setup)
    if args.json:
        out.write(render_json(names, results))
        return 0
    structure = structure_map(home, setup)
    today = today or datetime.date.today().isoformat()

    advisory = advisory_items(setup)
    progress, saved_snapshot, last, plan = None, None, None, None
    if weeks is not None:
        items = build_plan(results, advisory)
        snapshot = make_snapshot(names, results, structure, today, args.name, [item["id"] for item in items])
        earlier = earlier_snapshots(weeks, snapshot)
        progress = progress_rows(earlier, snapshot)
        closure, last_date = [], None
        if earlier:
            last_date = earlier[-1]["date"]
            closure = plan_closure(plan_of(earlier[-1]), results, advisory)
        plan = {"items": items, "closure": closure, "last_date": last_date}
        if earlier:
            last = (earlier[-1]["date"], compare_snapshots(earlier[-1], snapshot)[0])
        target = snapshot_path(weeks, snapshot["setup_id"], today, args.name)
        try:
            weeks.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
            saved_snapshot = "Snapshot saved: %s" % target
        except OSError as error:
            saved_snapshot = "The snapshot could not be saved to %s (%s)" % (target, type(error).__name__)

    if args.nudge:
        out.write("\n".join(_visible(line) for line in nudge_lines(results, last)) + "\n")
        if saved_snapshot:
            print(_visible(saved_snapshot), file=err)
        return 0

    try:
        report.write_bytes(render_pdf(names, results, today, structure, advice, progress, advisory, plan))
        saved = "PDF report saved: %s" % report
    except OSError as error:
        saved = "The PDF report could not be saved to %s (%s)" % (report, type(error).__name__)
    if saved_snapshot:
        saved += "\n" + saved_snapshot
    out.write(render_text(names, results, structure, progress, advisory, plan) + "\n" + _visible(saved) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
