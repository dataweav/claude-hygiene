# Golden set for ports of hygiene_check.py

Expected outputs of `hygiene_check.py` (repo `claude-hygiene`, main at `5be4feb`, file sha1
`d47ef54eddeef3c02d4e9420b22c2c4082e37608`), recorded with Python 3.10.0 on macOS. Any port, such as a
bash or PowerShell edition, can be diffed against them with `compare.sh`.

```
golden/
  fixtures/<name>/home/          fake HOME for the run
  fixtures/<name>/work/proj/     the project folder that is checked
  fixtures/<name>/work/...       siblings / git root, where a fixture needs them
  fixtures/<name>/memory-dir     only when a MEMORY.md exists (see "Memory folder name")
  expected/<name>.json           stdout of  hygiene_check.py --json <proj>     (normalised)
  fixtures/<name>/mkdirs         empty folders to create when staging (git does not keep empty folders)
  expected/<name>.outcomes       "N outcome" per check, then "score P C"  (derived from the .json)
  compare.sh                     runner: stage the fixtures, run a candidate, diff
  behaviour.md                   the exact rule of each check, with line refs and Python-specific behaviour
```

## Running a candidate

```bash
# full byte-for-byte comparison, JSON and text
/bin/bash golden/compare.sh -- /abs/path/hygiene_check.sh

# a port that claims only some checks: compare their outcomes, ignore wording and score
/bin/bash golden/compare.sh --checks "1 2 3 4 7" -- /abs/path/hygiene_check.sh

# one form, some fixtures
/bin/bash golden/compare.sh --json-only --fixtures "empty healthy" -- /abs/path/hygiene_check.sh
```

The candidate is invoked as `CMD [ARGS...] --json <proj>` and `CMD [ARGS...] <proj>`, with the working
directory set to `<proj>` and `HOME` set to the staged fixture home. Give absolute paths. Exit status: 0
when all compared outputs match, 1 on any difference (a non-zero exit from the candidate also counts),
2 on bad usage. `compare.sh` uses only bash 3.2 built-ins plus `cp mv rm mkdir sed awk diff`. Tested with
`/bin/bash` 3.2.57 on macOS.

### Staging, and why fixtures are not run in place

The check walks up from the project folder to the filesystem root, looking for `CLAUDE.md`, `AGENTS.md`,
`.claude/` and `.git`, and lists those folders. Run in place under `~/.hermes/...`, it would look at
`/Users/dikson/CLAUDE.md` and list `/Users/dikson/.claude`, which is the real user setup. So `compare.sh`
copies each fixture to `$GOLDEN_STAGE/<name>` (default: `<real /tmp>/claude-hygiene-golden`, which is
`/private/tmp/claude-hygiene-golden` on macOS), runs it there, and deletes the copy afterwards (`--keep`
leaves it). Nothing above `/private/tmp` holds a `CLAUDE.md`, `AGENTS.md`, `.claude` or `.git`. Checked
2026-12-10 with `ls -a /private /private/tmp`. If another process drops such a file in `/tmp`, outputs
change. Set `GOLDEN_STAGE` to an ASCII absolute path to move the stage.

### Normalisation

Before diffing, both sides get:
- the stage path (for example `/private/tmp/claude-hygiene-golden`) replaced by `@STAGE@`
- its dash form (`-private-tmp-claude-hygiene-golden`, see below) replaced by `@STAGEDASH@`
- text only: a final `PDF report saved: ...` or `The PDF report could not be saved ...` line removed,
  with the blank line before it. The shell edition drops the PDF, so the `.txt` files end where
  `render_text` ends (the last evidence line plus `\n`).

### Memory folder name

Claude Code keeps MEMORY.md under `~/.claude/projects/<name>/memory/`, where `<name>` is the repository
root path with every character outside `[A-Za-z0-9]` replaced by `-` (Python, per code point). The name
depends on the stage path, so a fixture stores the folder as `home/.claude/projects/__MEMORY__/` plus a
`memory-dir` file holding the dash form of the part below the stage (for example
`-unicode-caf--work-proj`: `é` is one code point, so one dash). Staging renames `__MEMORY__` to
`<dash(stage)><memory-dir>`.

## The JSON shape (`--json`, `render_json`, hygiene_check.py:1809-1810)

`json.dumps(..., indent=2)` plus `"\n"`. Two-space indents, `", "`/`": "` separators, with items one per
line. An empty list prints as `[]`. Non-ASCII is escaped as `\uXXXX` (`ensure_ascii` default). `/` is not
escaped. Key order is fixed:

```
{
  "folders": ["<abs project path>", ...],
  "score": {"passed": <int>, "counted": <int>},
  "checks": [                                   # always 13, in the order of CHECKS (lines 1045-1125)
    {
      "number": 1..13,
      "title": "<fixed title>",
      "short": "<fixed short name>",
      "outcome": "passed" | "failed" | "not_counted",
      "found": ["..."],      # passed/failed: what was seen; not_counted: []
      "change": ["..."],     # failed only, de-duplicated in order; otherwise []
      "reason": "...",       # not_counted only; otherwise ""
      "source": "<fixed citation string>"
    }, ...
  ]
}
```

`score.counted` = passed + failed. A not-counted check is in neither number. JSON mode writes no PDF.
The `.outcomes` files are the same outcomes in a form `awk` can read: `3 failed` ... `score 5 9`.

The text form (`render_text`, lines 1773-1806) adds things that are not in the JSON. There is a "Your
setup, by level" map (instruction, skill and agent counts, hook and plugin counts, from `structure_map`,
lines 1666-1694). There is the fixed "Next level" list, and the fixed evidence section (about 120 lines).
Every text line goes through `_visible` (control characters become `\xNN`).

## Fixtures (20)

P passed, F failed, n not counted. The checks are: 1 a file loads, 2 no stray file, 3 files are short,
4 settings valid, 5 .env denied, 6 bypass not default, 7 no allow-all, 8 sandbox on, 9 names a verify
command, 10 no missing refs, 11 imports small, 12 memory fits, 13 skills have descriptions.

| fixture | 1 2 3 4 5 6 7 8 9 10 11 12 13 | score | what it sets up |
|---|---|---|---|
| empty | F P n n F P P F n n n n n | 3/6 | empty home, empty project |
| healthy | P P P P P P P P P P P P P | 13/13 | everything right: user deny + sandbox, `npm test`, a small import, a skill, an agent, a 3-line memory |
| agents-beside-claude | P F P n F P P F F P n n n | 5/9 | CLAUDE.md overrides `AGENTS.md`, `.claude/AGENTS.md`, `sub/AGENTS.md`. `node_modules/`, `.hidden/`, `build/` are skipped. Code sign present, and "make sure"/"build trust" are not verify commands |
| agents-only-misnamed | P F P n F P P F P P n n n | 6/9 | only `AGENTS.md` loads (`cargo test`); `CLAUDE.md.txt`, `claude.txt` misnamed; `.claude/claude.local.md.txt` ignored; `sub/AGENTS.md` on demand |
| beside | F F n n F P P F n n n n n | 2/6 | nothing in proj; `work/other/CLAUDE.md`, `work/zeta/AGENTS.md` are "beside"; `.hidden`, `node_modules` siblings skipped; check 9 not counted with "no instructions file is loaded" |
| long-files | P P F n F P P F n P F n n | 5/9 | user CLAUDE.md 199 lines (passes); project CLAUDE.md exactly 200 (fails: `>=`); import of 200 lines passes, 201 fails (`>`) |
| splitlines-oddities | P P F n F P P F n P F n n | 5/9 | 199 `\n` + a form feed = 200 lines; import with U+2028 and U+0085 = 202; sub file of 200 lines with no final newline |
| crlf-bom | P P P P P P P P P P P n P | 12/12 | CRLF instructions, CRLF import line, CRLF+BOM user settings, CRLF skill frontmatter, `make test` quoted without `\r`; `sub/CLAUDE.md` starts with a BOM before `@...`, so it is not an import |
| settings-user-invalid | P P P F n n n n n P n n n | 4/5 | user settings with trailing commas: 5-8 not counted |
| settings-project-invalid | P P P F n P F n n P n n n | 5/7 | project settings with `//` comment; local settings a JSON array; user `Bash(*)` |
| settings-lenient | P P P P P P P P n P n n n | 9/9 | what Python accepts: BOM, `NaN`, `Infinity`, `-Infinity`, lone `\ud800`, duplicate keys (last wins, 3 times); `Bash()`, `" Bash"`, `bash`, `"Bash(*) "` are not allow-all |
| settings-broken-kinds | P P P F n n n n n P n n n | 4/5 | user file nested 100000 deep (RecursionError), empty project file, invalid UTF-8 local file |
| bypass-allow-sandbox-off | P P P P P F F F n P n n n | 6/9 | user `defaultMode: bypassPermissions`, `PowerShell` allow; project `Bash(:*)`, deny `Read(**/.env*)`; local `sandbox.enabled: false` beats user `true` |
| deny-near-misses | P P P P F P F F n P n n n | 6/9 | deny `Read(.envrc)`, `Read(./.env.example)`, `Read(.env.*)`, `Bash(cat .env)`, `5`, `"Read(./.env) "`; allow `Bash(**)`; `sandbox.enabled: "true"` (string); project `permissions` is a string, `sandbox` is `true` |
| refs-missing | P P P n F P P F n F P n n | 6/9 | backtick paths (missing, in a missing folder, `:12` suffix, `#L3`, a glob, `~/`); imports (missing, `@someone`, `foo@bar.md`, `(@x)`, trailing `.`, fenced, in a code span, `@~/`); user file ref tried from its own folder only |
| imports-chain | P P P n F P P F n P P n n | 7/9 | chain h1-h4 followed, the missing h5 at hop 5 is not; cycle back to CLAUDE.md; `@docs/` folder; `@company.ai`, `@README` handles; `@my\ notes.md`; `@~/shared.md` |
| memory-lines-over | P P P n F P P F n P n F n | 6/9 | MEMORY.md of 201 lines |
| memory-bytes-gitroot | P P P n F P P F n P n F n | 6/9 | `work/.git/` makes `work` the repository root; MEMORY.md of 10 lines and 25001 bytes |
| skills-descriptions | P P P n F P P F n P n n F | 6/9 | no frontmatter, `description: ""`, frontmatter never closed, BOM before `---`, `description: |` followed by a blank line then a key: all fail; `>` folded and `'Use it.'` pass; a folder without SKILL.md and a loose `.md` are ignored |
| unicode-café | P P P P P P P P P F P P n | 11/12 | non-ASCII fixture path (`\u00e9` in JSON, `-caf-` in the memory name), `übersicht.md` exists, `fehlt-ä.md` missing; ESC in a verify line (JSON `\u001b`); BEL and U+009B in a quoted failing line (text `\x07`, `\x9b`) |

Coverage: every check fails in at least one fixture. Not counted happens for checks 3-13. Checks 1 and 2
have no not-counted path in the code. Check 8's Windows not-counted path (`sys.platform == "win32"`)
cannot be produced on this machine. For check 4, every fixture without a settings file is not counted.

## Recording again

The fixtures are plain files. To record the expected JSON again after a deliberate change to `hygiene_check.py`, run `/bin/bash tests/golden/compare.sh --record --json-only -- python3 hygiene_check.py` and review the diff. The text outputs (`.txt`) of the first recording are not kept in the repo; `tests/test_report.py` covers the text. `--no-wording` compares an edition that does not write `found`, `change` and `reason` yet (the bash edition) on everything else.
