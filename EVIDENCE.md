# Evidence behind each check

Each check says what backs it. stated: Anthropic's own pages say it. measured: a study or benchmark gives numbers. opinion: practitioners recommend it and nobody measured it.

This part is the same on every run. It does not depend on your setup.

Our own experiments: none yet.

The running list, with links, is at https://github.com/dataweav/claude-hygiene/blob/main/EVIDENCE.md

To add to this list, edit EVIDENCE in hygiene_check.py, then run `python3 hygiene_check.py --evidence > EVIDENCE.md`. A test fails when the two differ.

## Check 1. Each project folder checked has an instructions file where Claude Code loads it

**Why it counts:** Stated by Anthropic. No source measures how often a file fails to load.

- **stated.** Claude Code reads CLAUDE.md files in the folder you start in and in the folders above it, but it skips the filesystem root. Anthropic's example: put instructions in /app/CLAUDE.md, not /CLAUDE.md. It also finds files in folders below the one you start in.
  Source: Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08

- **measured.** Once a file loads, agents follow it: "instructions in the context files are well followed by coding agents" (tested on SWE-bench tasks and on repositories with developer-written files).
  Source: Gloaguen et al., Evaluating AGENTS.md, arXiv 2602.11988 v3, https://arxiv.org/abs/2602.11988, abstract read 2026-12-09

**Not shown:** How often a real setup has a file that does not load is not measured, and neither is what it costs. The check applies Anthropic's loading rules to the folder you gave it.

## Check 2. No instructions file sits in a folder, or under a name, that Claude Code does not load

**Why it counts:** Stated by Anthropic for which names load. Measured only for how common several formats are.

- **stated.** Claude Code loads CLAUDE.md, .claude/CLAUDE.md and CLAUDE.local.md. Anthropic's memory page also describes how it can read a repository's AGENTS.md in place of CLAUDE.md.
  Source: Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08

- **measured.** In 3,387 instruction files from 1,000 GitHub repositories, 42.2% of the repositories in the higher-popularity group keep more than one format (AGENTS.md, CLAUDE.md, Copilot instructions, Cursor rules).
  Source: Shanto et al., Toward an Evidence-Based Template for Agent Instruction Files, arXiv 2611.02383 v2, https://arxiv.org/abs/2611.02383, abstract read 2026-12-09

- **measured.** Of 386 pairs of matching sections in different formats that the authors examined by hand, 16.1% "provide divergent guidance".
  Source: Shanto et al., arXiv 2611.02383 v2, https://arxiv.org/html/2611.02383v2, full text read 2026-12-09

**Not shown:** No study measures how often a file under a name, or in a folder, that Claude Code does not read leaves Claude without instructions its owner expects.

## Check 3. Each instructions file is under 200 lines

**Why it counts:** The 200 is Anthropic's advice. No study tests 200 against any other length.

- **stated.** Anthropic: "target under 200 lines per CLAUDE.md file. Longer files consume more context and reduce adherence." Elsewhere on the page: "Files over 200 lines consume more context and may reduce adherence." Claude Code shows a warning at startup when a file is over the recommended length.
  Source: Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08

- **measured.** On SWE-bench tasks and on repositories with developer-written files, the authors write: "We observe no clear dependency between the success rate or the per-instance cost and the context file length".
  Source: Gloaguen et al., arXiv 2602.11988 v3, https://arxiv.org/html/2602.11988, full text read 2026-12-09

- **measured.** In over 5,000 Claude Code runs on SWE-bench Verified with Claude Opus 4.6, pass rates stayed stable as the number of rules in a file went from 0 to 50. It counts rules, not lines.
  Source: Zhang et al., Guardrails Beat Guidance, arXiv 2604.11088 v2, https://arxiv.org/abs/2604.11088, abstract read 2026-12-09

- **measured.** Whether a context file helps at all is disputed. This study found that context files did not generally improve task success and raised inference cost by over 20% on average.
  Source: Gloaguen et al., Evaluating AGENTS.md, arXiv 2602.11988 v3, https://arxiv.org/abs/2602.11988, abstract read 2026-12-09

- **measured.** This study, on 10 repositories and 124 pull requests, found a median run time 28.64% lower and output tokens 16.58% lower with an AGENTS.md file, with comparable task completion. It is a 5-page workshop paper.
  Source: Lulla et al., On the Impact of AGENTS.md Files on the Efficiency of AI Coding Agents, arXiv 2601.20404 v2, https://arxiv.org/abs/2601.20404, abstract read 2026-12-09

- **opinion.** HumanLayer: "general consensus is that < 300 lines is best, and shorter is even better". Their own root file is "less than sixty lines". They add that the topic "hasn't been investigated in an incredibly rigorous manner".
  Source: HumanLayer, Writing a good CLAUDE.md, 2025-11-25, https://www.hlyr.dev/blog/writing-a-good-claude-md, read 2026-12-09

**Not shown:** No study compares 200 lines with any other length, so it is not shown that 200 is better or worse than 100 or 300. The pages read give no test behind Anthropic's number. A file over 200 lines is a prompt to read it, not proof of harm.

## Check 4. Every settings file is valid JSON, so Claude Code does not skip it

**Why it counts:** Stated by Anthropic. Not measured.

- **stated.** When Claude Code cannot load a settings file it says so: "These settings did not load, so nothing in them is in effect, including hooks, permission rules and sandbox settings".
  Source: Anthropic, Settings files and precedence, https://code.claude.com/docs/en/settings, read 2026-12-08

**Not shown:** The page shows this message for a value of the wrong type. It does not show the message for a file with a syntax error, so the check assumes a file that is not valid JSON does not load either. How many real setups have a broken settings file is not measured.

## Check 5. Settings deny reading secrets files such as .env

**Why it counts:** Stated by Anthropic for what deny rules do, and a security firm's own setup agrees. Nothing measures how many leaks a deny rule prevents.

- **stated.** Anthropic: "A Read deny rule also blocks the Edit and Write tools on the same path".
  Source: Anthropic, Configure permissions, https://code.claude.com/docs/en/permissions, read 2026-12-08

- **stated.** Deny rules apply in every permission mode: "deny rules block in every mode, including bypassPermissions".
  Source: Anthropic, Settings reference, https://code.claude.com/docs/en/settings-reference, read 2026-12-08

- **opinion.** Trail of Bits, whose configuration denies reading SSH keys, cloud credentials and similar files, writes: "Without /sandbox, deny rules only block Claude's built-in tools -- Bash commands bypass them." This comes from their use of Claude Code, not from a test.
  Source: Trail of Bits, claude-code-config README, https://github.com/trailofbits/claude-code-config, read 2026-12-09

**Not shown:** No source measures how often Claude reads a secrets file when no rule forbids it, or how many leaks a rule prevents. The check looks only for a deny rule that covers the .env file itself. It does not look at other places where secrets are kept.

## Check 6. Permission bypass is not the default mode

**Why it counts:** Disputed. Anthropic limits bypass mode to isolated environments. Two practitioner sources run it daily. The check follows Anthropic.

- **stated.** Anthropic's table of permission modes lists bypassPermissions as for "Isolated containers and VMs only".
  Source: Anthropic, Permission modes, https://code.claude.com/docs/en/permission-modes, read 2026-12-08

- **opinion.** Trail of Bits: "This is the recommended way to run Claude Code for maximum throughput -- pair it with sandboxing", and "we run Claude Code in bypass-permissions mode".
  Source: Trail of Bits, claude-code-config README, https://github.com/trailofbits/claude-code-config, read 2026-12-09

- **opinion.** Kieran Klaassen of Every: "I always run with skip permissions", on his laptop, in a separate branch, with tests.
  Source: Every, Compound Engineering: The Definitive Guide, Kieran Klaassen, https://every.to/source-code/compound-engineering-the-definitive-guide, read 2026-12-08 through the brain library

**Not shown:** No source measures how often bypass mode causes damage. All three agree that something else must limit it, such as a container or a sandbox. The check cannot see a shell alias or a command-line flag that turns bypass on, so it reads only the default mode in settings files.

## Check 7. No allow rule approves every shell command

**Why it counts:** Stated by Anthropic for what the rule matches. Not measured.

- **stated.** Anthropic: "Bash(*) is equivalent to Bash and matches all Bash commands."
  Source: Anthropic, Configure permissions, https://code.claude.com/docs/en/permissions, read 2026-12-08

- **stated.** Anthropic: "Bash permission patterns that try to constrain command arguments are fragile." Its example is a rule meant to allow curl only to GitHub, which variations of the command get around.
  Source: Anthropic, Configure permissions, https://code.claude.com/docs/en/permissions, read 2026-12-08

**Not shown:** No source measures harm done by such a rule. Anthropic's page says what the rule matches. It does not call the rule wrong. The advice to allow commands by name is this check's own, and it is the narrower choice.

## Check 8. The sandbox is on for shell commands

**Why it counts:** Stated by Anthropic, and a security firm agrees. No source gives a figure for what the sandbox prevents.

- **stated.** Anthropic: "The sandbox is off by default." Its table of defaults lists reads as "Most of the machine, including credential files such as ~/.ssh and ~/.aws/credentials".
  Source: Anthropic, Configure the sandboxed Bash tool, https://code.claude.com/docs/en/sandboxing, read 2026-12-08

- **stated.** Anthropic: "With the filesystem layer off, sandboxed commands get unrestricted read and write access to the host filesystem."
  Source: Anthropic, Configure the sandboxed Bash tool, https://code.claude.com/docs/en/sandboxing, read 2026-12-08

- **opinion.** Trail of Bits: with the sandbox on, deny rules "are enforced at the OS level (Seatbelt/bubblewrap), so Bash commands are also blocked. Use both."
  Source: Trail of Bits, claude-code-config README, https://github.com/trailofbits/claude-code-config, read 2026-12-09

**Not shown:** Anthropic's engineering post on the sandbox was read in part, and the part read gave no figures. The check reads sandbox.enabled only. It cannot tell whether the sandbox can start, and it does not read the keys that let commands run outside it.

## Check 9. The instructions file names how to check the work: a test, lint or build command

**Why it counts:** Stated by Anthropic. No study measures it.

- **stated.** Anthropic: "If your repo already has one of these, the single most useful line in your CLAUDE.md is the command that runs it." Without a check to run, "looks done" is all Claude has to go on.
  Source: Anthropic, Best practices for Claude Code, https://code.claude.com/docs/en/best-practices, read 2026-12-08

- **opinion.** HumanLayer says the file should tell Claude how to work, including "How can Claude verify Claude's changes? How can it run tests, typechecks, and compilation steps?" It also warns against listing every command: "you will get sub-optimal results".
  Source: HumanLayer, Writing a good CLAUDE.md, 2025-11-25, https://www.hlyr.dev/blog/writing-a-good-claude-md, read 2026-12-09

- **measured.** A study of context files found that "repository overviews, although popular and recommended by model providers, are not helpful", while instructions in the files are well followed. Our reading: a test command is an instruction, not an overview.
  Source: Gloaguen et al., Evaluating AGENTS.md, arXiv 2602.11988 v3, https://arxiv.org/abs/2602.11988, abstract read 2026-12-09

**Not shown:** No study measures the effect of naming the check command. The check looks for the text of a test, lint or build command and cannot tell whether the command works.

## Check 10. The instructions file refers to no file that is missing

**Why it counts:** Measured, with limits: the studies are about stale instruction files, not about missing files.

- **measured.** 40 Python projects built by the authors, each with an instruction file that disagreed with the code; 320 runs of Claude Code and Codex CLI. 90.1% of choices followed the stale file. Claude Code pointed out the conflict in 79 of 80 runs and still followed the file.
  Source: Xu and Wu, Stale Instruction Files Override the Code in Coding Agents, arXiv 2610.30571, https://arxiv.org/abs/2610.30571, abstract read 2026-12-09

- **measured.** One added sentence giving the existing code precedence moved the share of choices that follow the code from 4.2% to 91.4%, and the test pass rate from 89.4% to 100%.
  Source: Xu and Wu, Stale Instruction Files Override the Code in Coding Agents, arXiv 2610.30571, https://arxiv.org/abs/2610.30571, abstract read 2026-12-09

- **measured.** The same paper cites a study in which a consistency checker "flagged references to code that no longer exists in the instruction files of 23.0% of the repositories". Second-hand: the cited study was not read.
  Source: Xu and Wu, arXiv 2610.30571, https://arxiv.org/html/2610.30571v1, introduction read 2026-12-09

**Not shown:** No study measures the effect of a reference to a missing file. A missing file is a sign that a file is stale, which is this check's reasoning. The studies tested conflicts with the code, in Python projects the authors built. The check also reads paths in backticks and cannot tell an example from a real reference.

## Check 11. Imports do not pull large documents into every session

**Why it counts:** Stated by Anthropic for what imports do. The size limit is this check's own.

- **stated.** Anthropic: imports "help you organize a long file but don't reduce its context cost, because imported files load together with the CLAUDE.md that imports them".
  Source: Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08

- **opinion.** Trail of Bits says the same: "@path imports load at launch like the rest of CLAUDE.md, so they help organization but don't reduce context". Path-scoped rules, they note, do.
  Source: Trail of Bits, claude-code-config README, https://github.com/trailofbits/claude-code-config, read 2026-12-09

**Not shown:** Neither source gives a size above which an import does harm. The 200 lines used for one imported file is borrowed from the limit for instruction files. It is this check's choice, not a measured limit.

## Check 12. The memory file is within the size that loads: 200 lines or 25KB

**Why it counts:** Stated by Anthropic as a limit that is enforced, not as advice.

- **stated.** Anthropic: "the first 200 lines or 25KB of MEMORY.md, whichever comes first, load at session start." Claude Code also reminds Claude to shorten the file when it nears a limit.
  Source: Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08

**Not shown:** Nothing is measured here, and nothing needs to be: the number is how much is read. By the page's wording, content past the limit is not read at the start of a session. The check does not look at how useful the memory file is.

## Check 13. Every skill has a description

**Why it counts:** Stated by Anthropic as a recommendation, not a requirement. A skill without a description still loads.

- **stated.** Anthropic's field table marks description as "Recommended": "Claude uses this to decide when to apply the skill. If omitted, uses the first non-empty line of the markdown content." The text is "truncated at 1,536 characters" in the skill listing.
  Source: Anthropic, Extend Claude with skills, https://code.claude.com/docs/en/skills, read 2026-12-08

**Not shown:** No source measures how often a skill with no description fails to trigger when it should. The docs give a fallback, the first line of the file, so this check holds skills to the recommendation and is stricter than the docs require.
