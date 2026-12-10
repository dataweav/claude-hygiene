# hygiene_check.py: the exact behaviour a port must reproduce

The source is `claude-hygiene/hygiene_check.py` at `5be4feb` (2078 lines). Line numbers refer to that
file. "Port hazard" marks a place where the result depends on a Python-specific behaviour that bash
or PowerShell does differently by default. Each hazard names the fixture that pins it, where there is one.

## 0. Entry point and inputs (main, 2008-2074)

- HOME is `Path.home()` (2011), which reads `$HOME` on POSIX. On Windows it is `%USERPROFILE%`.
- Folders: the CLI arguments, or the current folder. Each goes through `Path(name).expanduser().resolve()`
  (2035), so it is absolute with symlinks resolved. **Port hazard:** `/tmp` becomes `/private/tmp` on
  macOS. bash needs `cd "$d" && pwd -P`. PowerShell `Resolve-Path` does **not** resolve symlinks, so it
  needs `(Get-Item).ResolvedTarget` (7.x) or a manual loop. A folder that is not a directory prints
  `Not a folder: <path>` to stderr and exits 2. Duplicates are dropped and order is kept (2039).
- `--json` prints `render_json` and stops, with no PDF (2064-2066). Otherwise it prints the text report,
  writes the PDF, then prints `"\n" + "PDF report saved: <path>\n"` (2068-2073). The PDF name must end in
  `.pdf` and must not be a symlink, or it exits 2 (2043-2048).
- HOME itself is never resolved. Paths built from it keep the form `$HOME` has.

## 1. Discovery (discover / discover_project, 435-542)

Helpers that count as "not there" when unreachable: `os.path.isfile/isdir/exists` (89-91). All of them
follow symlinks.

**Reading files.** `read_text` (94-98) uses `Path.read_text(encoding="utf-8", errors="replace")`. Port
hazards:
- **universal newlines**: `\r\n` and a lone `\r` become `\n` before any other step;
- invalid UTF-8 becomes U+FFFD rather than an error;
- a UTF-8 **BOM is kept** as U+FEFF at the start of the text. It is not whitespace for `str.strip()` or
  `\s`, so `\ufeff---` is not frontmatter and `\ufeff@x.md` is not an import. Fixtures: crlf-bom
  (`sub/CLAUDE.md`), skills-descriptions (`bom`);
- an unreadable file reads as `""` (0 lines).

**Counting lines.** `count_lines = len(text.splitlines())` (101-102). **Port hazard (fixture
splitlines-oddities):** `str.splitlines()` also breaks on `\x0b \x0c \x1c \x1d \x1e \x85 U+2028 U+2029`
(and `\r`, already gone). A final line with no newline counts, and there is no empty line after the
last `\n`. So `"a\nb"` is 2 lines, `"a\n"` is 1, `""` is 0. `wc -l` counts `\n` bytes, which gives 1
fewer when there is no final newline and misses the other breaks. A faithful bash count is
`awk 'END{print NR}'` (it counts the unterminated last line), with the extra separators turned into
`\n` first. Every other `splitlines()` user follows the same rule: `prose_lines` 108,
`frontmatter_description` 279, `frontmatter_name` 330, `_first_verify_line` 870. Line numbers in
messages are splitlines numbers too.

**User level (526-542).** `~/.claude/CLAUDE.md` if it is a file (status launch). Imports from it
(launch). `~/.claude/settings.json`. Skills in `~/.claude/skills`.

**Per project (435-523)**, with `folder` = the resolved project path:
1. `launch_folders` (167-170): the folder and every parent, **leaving out the root** (`Path(f.anchor)`).
   Nearest first.
2. Launch instruction files (443-449): for each launch folder, nearest first, and each name in
   `CLAUDE.md, .claude/CLAUDE.md, CLAUDE.local.md` in that order. If it is a file and not the same file
   as `~/.claude/CLAUDE.md` (`os.path.samefile`), it is status `launch`. `claude_md_in_path` = at least
   one such file.
3. AGENTS (452-460): for each launch folder, `AGENTS.md`, `.claude/AGENTS.md`. With `claude_md_in_path`
   it is `not_loaded`, problem `overridden`. Otherwise it is `launch`.
4. Subfolders (463-481): `os.walk` top-down. At each level the dirs are filtered to drop names starting
   with `.` and the SKIP_DIRS (`node_modules vendor dist build target venv __pycache__ site-packages`,
   29-38), then **sorted by code point**, and the walk recurses in that order. The top folder itself is
   skipped. In each subfolder, its own CLAUDE names give `on_demand`. Its AGENTS names give:
   `not_loaded` if `claude_md_in_path`; else `not_loaded` if this subfolder has its own CLAUDE file; else
   `on_demand`. **Port hazard:** sort with `LC_ALL=C` in bash. PowerShell `Sort-Object` is culture-aware
   and case-insensitive by default, so it needs an ordinal sort. Symlinked dirs are not followed
   (`os.walk` default `followlinks=False`).
5. Misnamed (`_misnamed` 197-210, `_name_claude_code_reads` 180-194): in every launch folder and its
   `.claude/`, list the names (`sorted(os.listdir)`). In `.claude/`, any name whose lowercase contains
   `local` is ignored. The lowercase name is looked up in WRONG_ENDINGS (`claude.md.txt`, `claude.txt`
   -> CLAUDE.md; `claude.local.md.txt` -> CLAUDE.local.md; `agents.md.txt`, `agents.txt` -> AGENTS.md).
   Otherwise it is looked up in EXACT_NAMES (`claude.md`, `claude.local.md`, `agents.md`) when the
   spelling differs, **unless** the right name is not in the listing but `isfile(sub/right)` is true (a
   case-insensitive disk). That gives `not_loaded`, problem `misnamed`, with `wanted` = the right path.
   **Port hazard:** on macOS (case-insensitive APFS), `claude.md` is found as `CLAUDE.md` in step 2 and
   is **not** misnamed. On Linux it is misnamed. The fixtures avoid lower-case exact names for this
   reason.
6. Beside (485-506): only if **no** file has status `launch` (on_demand alone does not count). For
   each sibling directory of `folder` (sorted, not dot-named, not SKIP_DIRS, not the folder itself),
   for names `CLAUDE.md, .claude/CLAUDE.md, CLAUDE.local.md, AGENTS.md`: `not_loaded`, problem
   `beside`, `wanted` = `<folder>/CLAUDE.md`.
7. Imports (508-509, `collect_imports` 213-257): the roots are every file that is not not_loaded.
   Launch roots go first (a stable sort on `not launch`). See section 2.
8. `_mark_agents_reached_another_way` (418-432): a not_loaded file named exactly `AGENTS.md` becomes
   loaded when an existing import points at its path (status launch/on_demand from the import's
   `launch`), or when it is `samefile` with a loaded file (a symlink twin). Its `why` is rewritten.
9. Settings: `<folder>/.claude/settings.json` then `settings.local.json` (`read_settings` 260-274).
   Skills: `<folder>/.claude/skills`. Memory: `_memory` (406-415). `has_code`: any CODE_SIGNS file
   (41-63) directly in the folder.

Each instruction entry holds `path, name, status, why, problem, wanted, lines, text`.

## 2. Imports (import_tokens 116-126, expand_path 129-136, looks_like_a_file 139-147, collect_imports 213-257)

- `prose_lines` (105-113): it skips lines inside fences. A fence line matches `^\s{0,3}(```|~~~)`, and
  any fence toggles (a ``` fence can be closed by ~~~). Fence lines themselves are skipped.
- Each code span `` `[^`\n]*` `` is blanked to spaces of the same length (122).
- `_IMPORT = (?:^|(?<=\s))@((?:\\ |[^\s\\])+)` (77). The `@` must be at the line start or after
  whitespace. **Port hazard: lookbehind.** POSIX ERE has none, so test the previous character. `\s` is
  Unicode in Python (it includes NBSP, U+2003 and others). The token runs to the next unescaped
  whitespace. `\ ` is an escaped space. A backslash followed by anything else ends the token. Then
  `\ ` becomes a space, and everything from the first `#` is cut. The token must then start with
  `[A-Za-z0-9._~/-]`.
- Resolution: `~` or `~/x` maps to HOME. An absolute path stays as it is. Anything else is relative to
  the **importing file's folder**. Then `os.path.normpath` (lexical: it collapses `..` and `.` and does
  not touch symlinks). **Port hazard:** do not use `realpath`/`pwd -P` here.
- If the target does not exist, retry with the token stripped of trailing `.,;:!?)'"`.
- Skip if the target is a directory or already **seen** (one global set per collect_imports call).
  Roots are **not** in seen, so a cycle back to the root lists the root as an import (fixture
  imports-chain).
- A target that does not exist is kept only if `looks_like_a_file(token)`: it starts with
  `./ ../ ~/ /`. With no `/`, the lowercase name must end in
  `.md .mdx .markdown .txt .rst .json .yaml .yml .toml`. Otherwise its last segment must match
  `\.[A-Za-z0-9]{1,8}$`.
- Hops: a root's imports are hop 1, and an import's own imports are followed while hop <= 4
  (MAX_IMPORT_HOPS, 26). An entry is `{path, from, line_number, line (stripped), hop, exists, lines,
  text, launch}`. The order is depth-first, in file order.

## 3. Settings (read_settings 260-274)

`json.loads(Path.read_text(encoding="utf-8-sig"))`. The outcomes are: no file (`exists` false; a
directory named settings.json counts as no file); `"it cannot be opened"` (OSError);
`"it is not valid JSON"` (ValueError, which includes UnicodeDecodeError, or RecursionError); or
`"it does not hold a settings object"` (valid JSON that is not an object). **Port hazards (fixtures
settings-lenient, settings-broken-kinds):**
- a leading BOM is stripped (`utf-8-sig`). Line endings do not matter to JSON;
- `NaN`, `Infinity` and `-Infinity` are accepted;
- duplicate keys are accepted, and **the last one wins**;
- a lone surrogate such as `"\ud800"` is accepted;
- comments, trailing commas, single quotes and raw control characters inside strings are rejected
  (`strict=True`);
- an empty file is rejected, and so is invalid UTF-8;
- nesting deep enough to hit the recursion limit is rejected (100000 levels in the fixture). The
  depth that hits it depends on the Python version and stack.

A no-jq bash port cannot parse JSON in general. It must either embed a small validator or decide
which of these it reproduces. Value tests use Python types: `isinstance(x, dict)`, `isinstance(x,
bool)` (so `1` and `"true"` are not booleans), `rule is a str`, and `on is True`.

## 4. The checks (618-1041) and the order (CHECKS 1045-1125)

The result of a check is `_passed(found...)`, `_failed(found, change)` with `change` de-duplicated in
order (`dict.fromkeys`), or `_not_counted(reason)` (606-615). `run_checks` (1128-1138) turns any
exception into not_counted with `"this check stopped with an error (<ExceptionName>)"`.
`_unique` (590-596) keeps the first entry per `path`.

**1. A file loads** (618-631). Fails for each project with no status-`launch` file. Found: `"<folder>:
<first launch path> loads when Claude Code starts"`. It is never not counted.

**2. No stray file** (634-653). It takes every project's `not_loaded` entries, made unique by path.
None passes. Otherwise each is listed, and the change depends on the problem (misnamed: rename;
beside: move or start there; overridden: an `@`-import or remove the CLAUDE.md). It is never not counted.

**3. Files are short** (656-670). The files are `_loaded_files` (599-603): the user's instructions plus
every project instruction that is not not_loaded (**launch and on_demand**), unique. Imports are not
included. None: not counted. **Fails when lines >= 200** (660). The title says "under 200".

**4. Settings valid** (693-707). The files are `_settings_files` (678-686): user, then each project's
shared and local, unique. Only existing ones count. None: not counted. Any with an error fails.

**5. .env denied** (715-756). `_denies_env`: `permissions.deny` is a list, and some string rule
**fullmatches** `Read\((.+)\)` (greedy) with the part after the last `/` in
`{.env, .env*, *.env, *.env*}`. If the user's file covers it: pass. Otherwise, per project: covered if
its shared or local file covers it. Else unreadable if any of [user, shared, local] has an error. Else
uncovered. Any uncovered: fail. Else any unreadable: not counted. Else pass. **Port hazard:** this is
an exact match on the string, so `"Read(./.env) "` (trailing space) does not count.

**6. Bypass not default** (759-775). User file only. Error: not counted. No file: pass.
`permissions.defaultMode == "bypassPermissions"`: fail. Otherwise pass. Project files never matter.

**7. No allow-all** (783-809). Any settings file (in `_settings_files` order) whose
`permissions.allow` is a list holding a string that **fullmatches**
`(?:Bash|PowerShell)(?:\((?:\*+|:\*)\))?`: fail. The rule is case-sensitive: `Bash`, `PowerShell`,
`Bash(*)`, `Bash(**)` and `Bash(:*)` match. `bash`, `Bash()`, `" Bash"` and `Bash(git *)` do not.
Otherwise, if any file has an error: not counted. Otherwise pass, with two wordings: no file exists,
or the list of files read.

**8. Sandbox on** (812-852). Not counted on `sys.platform == "win32"` (820). **Port hazard:** the
PowerShell edition on Windows always gives not counted here. For each project, look through local,
shared, then user, in that order. A file with an error is recorded as unreadable and **stops the
search**. `sandbox.enabled is True` gives on. `is False` gives off. Anything else (missing, `"true"`,
`1`, `sandbox` not an object) means continue to the next file. If no file decides: off ("no settings
file turns the sandbox on"). Any off: fail. Else any unreadable: not counted. Else pass, with the
found lines de-duplicated.

**9. Names a verify command** (855-908). Projects without a code sign are skipped and counted. A
project with no launch file is skipped. The texts are `_launch_texts`: the project's launch files,
then the user's instructions, then the imports with launch and exists (the project's, then the
user's). The first line in **any** of them (all `splitlines` lines, **including fenced code**, raw
text without code spans removed) where `_VERIFY` (563-579) **searches** a match passes. An imported
file's line is not quoted. A non-imported line is quoted with `_quote` (585-587: strip, and if over
160 **code points**, cut to 157 + `...`, wrapped in `"`). Otherwise fail. With no failures and no
hits: not counted, with reason "no folder checked shows a sign of code..." if any project lacked code,
else "no instructions file is loaded". **Port hazards:** `_VERIFY` is a verbose `(?x)` regex. It uses
`\b` (Unicode word boundaries) and the **negative lookahead** `(?!-)` after the tool names on lines
568-569, so `eslint-plugin` does not count. ERE has no lookahead: emulate it with `([^-]|$)` after
the word. `[\w./-]` and `\S` are Unicode classes.

**10. No missing refs** (911-983). No loaded file: not counted. Paths in backticks are found by
`path_mentions` (911-923). It uses prose lines only and each `` `([^`\n]+)` `` body. The body is
stripped, trailing `(:\d+)+` is removed, and everything from the first `#` is cut. It is skipped if it
has no `/`, starts with `@` or `-`, or contains any of `` \s * ? < > { } $ | ( ) [ ] = , ; : " ' \ ``.
It must end in `\.[A-Za-z0-9]{1,8}` in its last segment. `_mention_is_missing` (926-937): the places
are HOME if the body starts with `~/`. Otherwise they are the file's folder, then (projects only) the
project folder and `repository_root(folder)`. The body is expanded against each (`normpath`). If any
target exists: fine. Missing only if **some target's parent directory exists**. The user's file is
checked once, from its own folder only. Each project file that is not not_loaded and not seen yet is
checked. Every import entry adds 1 to the count. A missing import (exists false) is reported as
`"<from>, line N imports <path>..."`. Messages are de-duplicated in order. Pass wording: `"N file
reference(s) checked, all exist"` or `"the instructions files name no files"`.

**11. Imports small** (986-1002). User imports plus project imports, with launch and exists, unique by
path. None: not counted. **Fails when lines > 200** (993), which is not `>=` as in check 3.

**12. Memory fits** (1005-1022). `_memory`: `HOME/.claude/projects/<memory_folder_name(repository_root
(folder))>/memory/MEMORY.md`. `repository_root` (382-398): walk up from the folder (root included) to
the first `.git`. If `.git` is a directory, that folder is the root. If `.git` is a file whose
stripped text, with `\` turned into `/`, starts with `gitdir:` and contains `/.git/worktrees/`, the
root is the part before `/.git/worktrees/`, used as written and not resolved. Any other `.git` file
also makes that folder the root. With no `.git`, the root is the folder itself.
`memory_folder_name` (401-403): `re.sub(r"[^A-Za-z0-9]", "-", str(path))`. **Port hazard:** this works
per code point. In bash under `LC_ALL=C`, `é` becomes `--`, but Python gives `-` (fixture
unicode-café). `lines` = splitlines count. `bytes` = `os.path.getsize` (raw bytes, CRLF included).
Fails if lines > 200 or bytes > 25000.

**13. Skills have descriptions** (277-324, 1025-1041). For `~/.claude/skills/*/SKILL.md` and
`<proj>/.claude/skills/*/SKILL.md` (sorted, the folder must be a directory, SKILL.md must be a file),
`frontmatter_description`. The first line stripped must be `---`. The block runs up to a line that
strips to `---` or `...`. With no closing line, there is no description. In the block, the first
line that **`re.match`es** `description\s*:(.*)$` (at the line start, so indented keys do not count)
gives the value. If the value is empty or one of `> | >- |- >+ |+`, the following lines are joined,
stopping at the first line that is non-blank and does not start with a space or tab. Blank lines do
not stop it. The stripped parts are joined with single spaces and blanks dropped. The result has its
surrounding `"` and `'` stripped, then whitespace. An empty description fails. Unique by path. None:
not counted.

## 5. Score and output

- `score` (1597-1601): `passed` = number passed, `counted` = passed + failed.
- Text score line (1618-1622): `"Score: P of C checks passed"`, or `NO_SCORE` when C = 0.
- `render_text` (1773-1806): a header, then the score, then `IMPROVE_HEADING` with each failed check
  (Found/Change/Source) or `NOTHING_TO_IMPROVE` when some were counted, then "Not counted", then
  "Passed: N (short), ...". Then the map (1666-1765, which needs `read_agents` 341-355 and the hook
  and plugin counts 358-379) and the fixed evidence text (1505-1544). Every line goes through
  `_visible` (1604-1609).
- `_visible`: each **code point** in `\x00-\x08 \x0b-\x1f \x7f-\x9f` becomes `\xNN`. Tab and `\n`
  stay. **Port hazard:** U+009B is the two bytes `C2 9B` in UTF-8. Python prints `\x9b`. A byte-wise
  filter (`sed`/`tr` under `LC_ALL=C`) sees `C2` and `9B` as separate bytes and gets it wrong either
  way: it leaves them raw, or it prints `\xc2\x9b` (fixture unicode-café).
- JSON (1809-1810): `json.dumps(indent=2)`. **Port hazard:** `ensure_ascii` escapes every non-ASCII
  code point as `\uXXXX` (lowercase hex, with surrogate pairs above U+FFFF), and control characters as
  `\u00XX`, except `\b \f \n \r \t`, which use short escapes. `"` and `\` are escaped, and `/` is not.
  A bash port has to emit these escapes by hand, per code point.

## 6. Python-specific behaviour, in one list

| # | behaviour | lines | fixture |
|---|---|---|---|
| 1 | `str.splitlines()` line breaks, and how the final line counts | 102, 108, 279, 330, 870 | splitlines-oddities, long-files |
| 2 | `read_text` universal newlines (CRLF/CR become `\n`) | 96 | crlf-bom |
| 3 | `errors="replace"` on invalid UTF-8 in instruction files | 96 | (not pinned) |
| 4 | BOM kept in instruction files, stripped in settings (`utf-8-sig`) | 96, 264 | crlf-bom, skills-descriptions |
| 5 | lenient `json.loads`: NaN/Infinity, duplicate keys last-wins, lone surrogates; RecursionError caught | 264-268 | settings-lenient, settings-broken-kinds |
| 6 | regex lookbehind `(?<=\s)` | 77 | refs-missing (`foo@bar.md`, `(@x)`) |
| 7 | regex negative lookahead `(?!-)`, `\b`, verbose mode | 563-579 | (not pinned for `-`) |
| 8 | Unicode `\s`, `\w`, `\b`, `str.strip()`, `.lower()` | 77, 290, 563-582 | unicode-café |
| 9 | `re.fullmatch` versus `re.match` versus `search` | 720, 786, 290, 871 | deny-near-misses |
| 10 | `Path.resolve()` on the folders (symlinks, `/tmp` to `/private/tmp`) | 2035 | every fixture (stage path) |
| 11 | `os.path.normpath` (lexical) for imports and mentions | 136 | refs-missing (`../proj/...`) |
| 12 | `sorted()` by code point, `os.walk` order, `followlinks=False` | 202, 311, 347, 464, 489 | agents-beside-claude |
| 13 | `os.path.samefile`; case-insensitive disk logic | 173-177, 192, 426, 446 | (not pinned: platform-dependent) |
| 14 | `len()` and slicing by code point in `_quote` | 585-587 | (not pinned: no line over 160) |
| 15 | `re.sub` per code point for the memory folder name | 403 | unicode-café |
| 16 | `_visible` on code points (C1 range) | 1604-1609 | unicode-café |
| 17 | `json.dumps` `ensure_ascii` escapes and indent layout | 1810 | unicode-café, every .json |
| 18 | `dict.fromkeys` keeps order when de-duplicating | 611, 852, 978 | refs-missing |
| 19 | `isinstance(x, bool)` / `is True` type tests on JSON values | 375, 816 | deny-near-misses |
| 20 | `sys.platform == "win32"` makes check 8 not counted | 820 | (cannot be produced here) |
| 21 | an exception in a check becomes not counted | 1132-1135 | (not pinned) |
