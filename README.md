# Claude hygiene

A check for a Claude Code setup. One script reads your setup files and prints a score and what to improve.

## The check

`hygiene_check.py` reads a Claude Code setup against thirteen checks. It prints a score, which is the number of checks passed out of the number counted, and then lists what to improve, most important first. It reads instruction files, skills, settings and the memory file. It changes no setup file and sends nothing. A check with nothing to look at, such as the skills check when there are no skills, is left out of the score, and the output says why.

**What it needs.** Python 3.9 or later. It uses the standard library only, so there is nothing to install. It has been run on macOS only.

**Where to put it.** Save `hygiene_check.py` in your home folder. It installs nothing into the Claude setup it measures.

**How to run it.** Paste the block from `PROMPT.md` into Claude Code, in the project folder you want checked. Claude runs the script, shows its output unchanged and adds advice under each failed check.

**The PDF report.** Every run also saves the same result as a PDF, `claude-setup-report.pdf` in your home folder, and the last line of the output says where. A new run replaces the last report. `--pdf` saves it somewhere else, and the name must end in `.pdf`, so the report can never land on top of a setup file.

It also runs from a terminal:

```bash
python3 ~/hygiene_check.py                    # checks the current folder
python3 ~/hygiene_check.py ~/work/a ~/work/b  # checks the folders named
python3 ~/hygiene_check.py --pdf ~/Desktop/setup.pdf   # saves the PDF report there
```

On Windows the command may be `python` or `py` in place of `python3`.

**Tests.** `python3 -m unittest discover -s tests`. Every test builds a made-up home and project in a temporary folder, so none reads the real `~/.claude`.

### Limits

- Checks 9 and 10 read free text and can be wrong. Each finding quotes the line it judged.
- Check 10 judges a path written in backticks only when the path points into a folder that exists. A path into a folder that does not exist is left alone, because it is usually an example or a file that a run creates.
- Rules files under `.claude/rules/`, skills that come from plugins, and settings an organization manages are not read.
- If Claude Code is set to load `AGENTS.md` alongside `CLAUDE.md`, check 2 wrongly reports the `AGENTS.md` as not loaded.
- The memory file is found by the folder name Claude Code uses on macOS. How it is named on Windows is not known, so on Windows check 12 may report that no memory file was found.
- Check 4 finds a settings file that is not valid JSON. It cannot see a file that Claude Code rejects for another reason, such as a value of the wrong type. Checks 5 to 8 read such a file as if it were in effect.
- Check 7 looks for an allow rule that is only the tool name, `Bash` or `PowerShell`, alone or followed by `(*)`, `(**)` or `(:*)`. Anthropic's permissions guide names the first two forms. The other two are read from its wildcard rules and were not tried in Claude Code. A wide rule in another form, such as one that allows every command starting with `sudo`, is not reported. The check reads the settings of the folders it is given, so a rule in another project's settings is not seen.
- Check 8 reads `sandbox.enabled` in the settings files. It cannot see a sandbox that an organization's settings or a command-line option turns on, and it cannot tell whether the sandbox is able to start. On Linux the sandbox needs two packages installed. On Windows outside WSL2 the sandbox does not run, so the check is not counted there.

## Files

| File | What it is |
|---|---|
| `hygiene_check.py` | The check: one script, no dependencies |
| `PROMPT.md` | The block to paste into Claude Code to run the check |
| `tests/` | Tests for finding the setup files, the thirteen checks and the printed result |
