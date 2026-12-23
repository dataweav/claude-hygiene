# Claude hygiene

Check your Claude Code setup in one command. You get a score and a short list of what to improve, on screen and as a PDF.

For a team, the [web app](webapp/README.md) does the same checks from one prompt, repeats them each day, and shows usage for each person.

## Run it

Two commands, one after the other. Copy each box on its own.

### Mac or Linux

**1. Go to the folder where you start Claude Code.** The check looks at that folder, so this step matters. Change the path to yours.

```bash
cd ~/path/to/your-project
```

**2. Run the check.**

```bash
curl -fsSL https://raw.githubusercontent.com/dataweav/claude-hygiene/main/hygiene_check.py | python3 -
```

### Windows (PowerShell)

The Windows commands have not been tried. If `python` is not found, use `py` in its place.

**1. Go to the folder where you start Claude Code.**

```powershell
cd C:\path\to\your-project
```

**2. Run the check.**

```powershell
curl.exe -fsSL https://raw.githubusercontent.com/dataweav/claude-hygiene/main/hygiene_check.py | python -
```

That is all. Nothing is installed and no file is kept except the report.

### Rather read it first?

Download the script, open it, then run it. Copy each box on its own.

```bash
curl -fsSLO https://raw.githubusercontent.com/dataweav/claude-hygiene/main/hygiene_check.py
```

```bash
python3 hygiene_check.py
```

### No Python: bash preview (Mac or Linux)

The bash edition gives the same 13 outcomes and score on bash 3.2 or later. It does not produce a PDF, Claude advice, the "found" and "change" wording, the level map or the evidence section. Check one folder at a time.

```bash
curl -fsSLO https://raw.githubusercontent.com/dataweav/claude-hygiene/main/hygiene.sh
```

```bash
chmod +x hygiene.sh
```

```bash
./hygiene.sh
```

For the same result as JSON:

```bash
./hygiene.sh --json
```

Use the Python edition when you need the full report or PDF.

## Weekly plan, one fix at a time

Each failed check comes with a short prompt. Paste it into Claude Code in the checked folder. Claude shows the planned change and waits for your yes. The report also gives a score by area (Instructions, Safety settings, Memory, Skills) and "Start here: one fix".

```bash
python3 hygiene_check.py --weekly
```

- `--weekly` opens the report with "Your plan this week": up to 3 fixes, each with its paste-in prompt. Next week's run says "Closed", "Still open" or "Can't tell" for each. Nobody ticks anything off.
- It also saves a small snapshot to `~/.claude-hygiene/weeks/`: scores, check names and plan ids, no file text and no folder paths. It leaves your machine only if you save it to a shared folder with `--weekly-dir DIR`. `--name NAME` puts your name on it. It refuses a folder inside `~/.claude`.
- "Also worth a look (not scored)" lists advice from Anthropic's docs, not checked by us: a SKILL.md over 500 lines, a skill description too long for the skill list, subagent files with a missing or broken name, a `.mcp.json` that is not valid or holds a secret as plain text, instructions or skills that shout rules in capitals (MUST, NEVER, CRITICAL: five or more in one file), and lines that push a tool or a re-check on every task ("If in doubt, use...", "double-check your work"). The last two follow Anthropic's July 2026 guidance for Claude 5 generation models, which cut over 80% of Claude Code's own system prompt; see `references/NOTES.md`. It never changes the score, and a secret value is never printed.
- `--nudge` prints a short message with the score and the top 3 fixes, to paste into team chat. No PDF.
- `--team DIR` is the optional owner view. It starts at 3 people (`--team-min N`). It shows team totals per area, the top 3 gaps with how many people have each and how many closed it, a ready nudge, and who can help. It never shows one person's score. It writes nothing.
- "Also worth a look" also lists, from Anthropic's Dec 2026 post [Rethinking Claude Code best practices](https://claude.dev/blog/rethinking-claude-code-best-practices/): instructions that describe the code or folder layout, "think hard" or "be thorough" lines, a numbered procedure of 5 or more steps in an instructions file (it belongs in a skill), allow rules with a wildcard on commands that are hard to undo (such as `Bash(git push *)`, which also matches `git push --force`), Stop hooks that exit 1 but never 2 (only 2 sends Claude back), and a code project with no `verify` skill or no `REVIEW.md`. Not scored either. Our notes on all 24 claude.dev articles are in `references/claude-dev-blog/`.

By default the PDF is the only file written. `--weekly` writes one snapshot outside your Claude setup. Nothing is sent, and nothing sends nudges by itself: a person pastes them. The bash preview has none of this.

New to Claude, working alone or looking after a team? Start with [`ONBOARDING.md`](ONBOARDING.md): find your level, take one step, and see who sees what.

## Usage tracking

A separate Claude Code plugin sends the names of the skills, subagents and MCP tools you use, and the work email you give at install (not your Claude account email, which may be shared), to PostHog. It is optional and the check does not use it. Install it with one command from this repository's top folder:

```bash
sh usage-tracking/install.sh
```

It asks for your team name and your work email once (to change the email later, run it again with `--email <addr>`). Or paste [usage-tracking/INSTALL_PROMPT.md](usage-tracking/INSTALL_PROMPT.md) into Claude Code and let Claude do it. Each skill is tagged personal, company or third-party. `usage-tracking/report.py` turns the events into a weekly report. `--me <email>` is the personal view. The default owner view starts at 3 people and shows personal skills only as a count. It can read a saved file of Claude's own Claude Code numbers (`--claude-analytics FILE`). Each signal prints what happened and one next step, top 3 a week, and last week's 3 as closed or still open: see [usage-tracking/REPORT.md](usage-tracking/REPORT.md). Notice, opt-out, uninstall and what is sent: [usage-tracking/plugins/usage-tracking/README.md](usage-tracking/plugins/usage-tracking/README.md).

### Your own numbers, and the team's

From version 0.3.0 the plugin also sends one summary when a session ends. It reads that session's transcript on your machine and counts tool calls, lines changed, commits, PRs and tokens per model. It sends the counts and keeps a copy for you in `~/.claude/usage-tracking/my-usage.jsonl`. It never sends or stores the text, commands or paths. The notice is shown again before any of this is sent. Turn off only this part with `USAGE_SUMMARY=0`.

```bash
python3 usage-tracking/report.py --local
```

That shows your own week in numbers from your own machine, each with last week beside it. The owner view (from 3 people) shows team totals, never a per-person table. `--prices FILE` adds an estimated cost: the API list-price equivalent, not your bill. [usage-tracking/METRICS.md](usage-tracking/METRICS.md) lists each number Claude's own analytics shows, whether we collect it ourselves, and how exact ours is. Claude.ai chat use and the accept rate for edits cannot be seen by a hook.

These numbers come from Claude Code's session files, a format Anthropic calls internal. They are approximate and have not been checked on a real machine yet: run once with `USAGE_DRY_RUN=1` and compare the tokens with `/cost`.

## What you need

- **Python 3.9 or later.** Check with `python3 --version`. Nothing else to install.
- **curl.** It comes with macOS, Linux and Windows 10 or later.
- **A network connection for the download only.** The check itself sends nothing anywhere.
- **To be in the right folder.** Claude Code loads its instruction file from the folder you start it in, so run the check from there. To check several folders, name them: `python3 hygiene_check.py ~/work/a ~/work/b`. With the one-line form, put the folders after the dash: `... | python3 - ~/work/a ~/work/b`.
- **Claude Code does not need to be running.** The check reads files only.

## More commands

Check several folders in one run:

```bash
python3 hygiene_check.py ~/work/a ~/work/b
```

Choose the PDF path, or add Claude's advice from a plain text file under 20,000 bytes:

```bash
python3 hygiene_check.py --pdf ~/Desktop/setup.pdf
```

```bash
python3 hygiene_check.py --advice claude-hygiene-advice.txt
```

Print the result as JSON, with no PDF:

```bash
python3 hygiene_check.py --json
```

Print the evidence as markdown and stop:

```bash
python3 hygiene_check.py --evidence
```

## What you get

- **On screen:** `Score: 6 of 8 checks passed`, then what to improve, most important first. Each item says what was found, what to change and the Anthropic page behind it.
- **A PDF of the same result:** `claude-setup-report.pdf` in your home folder. A new run replaces it. Save it elsewhere with `--pdf ~/Desktop/setup.pdf`. The name must end in `.pdf`. To add advice written by Claude, pass a text file with `--advice advice.txt`: it appears under its own heading, "Claude's advice", after the results (the file must be plain text under 20,000 bytes).
- **The same score every time** for the same setup. Code computes it. Nothing is judged by an AI.
- **At the end, the evidence behind each check:** what Anthropic's pages say, benchmark numbers from studies where there are any, what practitioners recommend, and what is not shown. Every item is labelled `stated`, `measured` or `opinion`, with its source and the date it was read. For the 200-line limit, for example, it says that no study tests 200 against any other length. This part is the same on every run and is also in the PDF.
- **Our own experiments: none yet.** The checks follow other people's evidence. The running list is [`EVIDENCE.md`](EVIDENCE.md). Later it will be tied to your own results.
- **Checks with nothing to look at are not counted**, for example the skills check when you have no skills. The output says which and why.
- **Your setup, by level, and the next level:** after the checks, a count of what you have at each level (instructions, skills, agents) and which level you are on, then five of Anthropic's own tools for the next step, each with its page. It is a count, not a judgment, and it adds nothing to the score.

## What it does not do

- It changes none of your files. The PDF is the only file it writes.
- It never prints a value from a settings file, because those files can hold keys.
- It does not fix anything. You make the changes, then run it again.

## Prompts

### Run the check and add Claude's advice

Copy the block from [`PROMPT.md`](PROMPT.md) into Claude Code, in the project folder you want checked. Claude runs the check, shows its output unchanged and adds advice. It cannot change the score. It then asks whether you want a PDF or a Markdown report; it writes only after you choose.

### Find repeated work and draft a role pack (internal test)

These prompts are separate from the check and are judged by an AI:

0. The simple way: copy the block from [`rolepack/START.md`](rolepack/START.md) and add one sentence about the job. Claude first says whether you need an agent at all, then drafts the whole plan, marks its guesses and asks at most 3 questions. The steps below are the careful way. Two more prompts help after that: [`rolepack/CHECK.md`](rolepack/CHECK.md) reviews a pack against Anthropic's guidance and changes nothing, and [`rolepack/EVALS.md`](rolepack/EVALS.md) turns your notes from real use into test cases.
1. Optional: copy the block from [`rolepack/SWEEP.md`](rolepack/SWEEP.md) into Claude Code. It looks for tasks you repeat and prints a table. Allow or refuse each source it asks to read.
2. In the same chat, copy the block from [`rolepack/INTERVIEW.md`](rolepack/INTERVIEW.md). Answer its questions and review the draft. It can first write a flow page, `role-flow.html`, that shows the plan as a picture. It writes that page and `role-pack.json` each only after you say yes.
3. Check the result against [`rolepack/SCHEMA.md`](rolepack/SCHEMA.md). The pack is a first draft, not a proven process; nothing is installed or scheduled.

Claude reads these files on your machine, but their contents go to the model provider as part of the chat. Do not commit the resulting pack to a shared repository. See [`rolepack/README.md`](rolepack/README.md) for the privacy and safety limits.

## Limits

- **Tested on macOS only.** The Windows commands above are untried.
- **Checks 9 and 10 read free text and can be wrong.** Each finding quotes the line it judged.
- **Check 10** judges a path written in backticks only when the path points into a folder that exists. Other paths are usually examples or files that a run creates.
- **Not read:** rules files under `.claude/rules/`, skills that come from plugins, and settings that an organization manages.
- **The level map** reads agent files in `.claude/agents/` for their names only, and hooks and plugins in settings for a count only, never a name or a value. It does not read scheduled work, agents or skills that come from plugins, MCP servers or slash commands.
- **`AGENTS.md`:** if Claude Code is set to load it alongside `CLAUDE.md`, check 2 wrongly reports it as not loaded.
- **Windows memory file:** the memory file is found by the folder name Claude Code uses on macOS. On Windows check 12 may report that no memory file was found.
- **Check 4** finds a settings file that is not valid JSON. It cannot see a file that Claude Code rejects for another reason, such as a value of the wrong type. Checks 5 to 8 read such a file as if it were in effect.
- **Check 7** looks for an allow rule that is only the tool name, `Bash` or `PowerShell`, alone or followed by `(*)`, `(**)` or `(:*)`. The last two forms are read from Anthropic's wildcard rules and were not tried in Claude Code. A wide rule in another form, such as one that allows every command starting with `sudo`, is not reported. It reads the settings of the folders it is given, so a rule in another project's settings is not seen.
- **Check 8** reads `sandbox.enabled` in the settings files. It cannot see a sandbox that an organization's settings or a command-line option turns on, and it cannot tell whether the sandbox is able to start. On Linux the sandbox needs two packages installed. On Windows outside WSL2 the sandbox does not run, so the check is not counted there.
- **Local settings file, bash preview only:** inside a git repository Claude Code may keep `.claude/settings.local.json` at the repository root. `hygiene_check.py` reads it there as well as in the folder you give. `hygiene.sh` reads it only from the folder you give, so run the bash preview from the repository root.

## Files

| File | What it is |
|---|---|
| `hygiene_check.py` | The check: one script, no dependencies |
| `hygiene.sh` | Preview bash edition for machines with no Python: the same 13 outcomes and score, no PDF and no "found"/"change" wording yet. Its check text is embedded from `python3 hygiene_check.py --data`; a test fails if they differ |
| `tests/golden/` | 20 fixture setups and the recorded JSON of `hygiene_check.py` for each; both editions are held to it |
| `PROMPT.md` | The block to paste into Claude Code to run the check |
| `rolepack/` | Internal-test sweep and interview prompts, the role-pack schema and an example; not read or run by the check |
| `ONBOARDING.md` | One page: the four levels of Claude use with one next step and one or two Anthropic Academy lessons each, the weekly plan for one person, the optional owner view from 3 people, and who sees what |
| `EVIDENCE.md` | The running list of evidence behind each check: sources, benchmark numbers, what is not shown. Made by `python3 hygiene_check.py --evidence > EVIDENCE.md` from the script; a test fails if the two differ |
| `usage-tracking/` | Standalone Claude Code plugin that sends skill, subagent and MCP tool names and the email you give at install to PostHog. Install with `sh usage-tracking/install.sh` or the prompt in `usage-tracking/INSTALL_PROMPT.md`; details in `usage-tracking/plugins/usage-tracking/README.md`. Not read or run by the check; its own tests run with `cd usage-tracking && python3 -m unittest discover -s tests` |
| `tests/` | Tests for finding the setup files, the thirteen checks and the printed result. Run with `python3 -m unittest discover -s tests` |
