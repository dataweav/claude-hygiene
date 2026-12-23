# Role pack prompts (internal test)

This folder is an internal test. It is not part of the check.

The promises of the check are unchanged. `hygiene_check.py` still only reads, changes none of your files, prints no settings value, sends nothing, and uses no AI. Nothing in this folder is run by the check, and the check does not read this folder.

The prompts here are judged by an AI. When you paste one into Claude, Claude does the work, and its answer can differ from run to run.

## What is here

| File | What it is |
|---|---|
| `SWEEP.md` | A prompt that looks for tasks you repeat and names the lightest thing that would help with each one. It prints a table in the chat. It writes no file. |
| `START.md` | A prompt for the simple path. You paste it and add one sentence about the job you want an agent for. It first says whether you need an agent at all, or something smaller. If you do, it drafts the whole plan from your sentence, marks every guess with the word "Guess", and asks at most 3 questions about the guesses that matter most. It writes the same two files as the interview, `role-flow.html` and `role-pack.json`, each only after you say yes. The result is a quick first draft, version 0. |
| `INTERVIEW.md` | A prompt that asks you at most 7 questions about one job, starting from the last real time you did it, and drafts a `role-pack.json`. Before the pack, it writes a flow page, `role-flow.html`, that shows the plan as a picture, lists what each step reads, and does a dry run of the draft against your real output. It writes each file only after you say yes, and can keep your real case as `role-baseline.md` for the real test after the build. |
| `CHECK.md` | A prompt that reviews your `role-pack.json` against Anthropic's guidance. It reads that one file after you say yes and prints a table of at most 8 rules, each "Pass" or "Improve", with one next step per "Improve", then the one change to make first. It changes nothing and writes no file. |
| `EVALS.md` | A prompt that turns your notes from real use (`role-notes.md`), your baseline and your pack into outcome test cases in `role-evals.md`. Each case has a name, an input, what a good result looks like, and the note it came from. It starts small and aims for 20 to 50 cases over time, from real failures. It reads and writes each file only after you say yes, and it does not run the cases. |
| `NEXT.md` | A prompt that takes your pack, its flow page and your notes from real use, and drafts the next version as new files, `role-pack.vN.json` and `role-flow.vN.html`. Every change must come from a note. It reads and writes each file only after you say yes, and it never changes the files you have. |
| `ADD.md` | A prompt that adds one new sub-agent to a setup you already have. It reads the names and descriptions of your agents and skills after you say yes, checks whether the job belongs in one of them, drafts one file, checks that it does not overlap, writes it after you say yes, connects it, and tests it with you. It also says how to add a job to a Hermes bot. |
| `SCHEMA.md` | The rules of `role-pack.json`, schema version 2. Version 2 adds routines: work the agent may run on its own on a schedule, which a tool that builds the agent creates switched off. |
| `examples/sample.role-pack.json` | A made-up pack that follows those rules. |
| `examples/sample.role-flow.html` | The flow page of that made-up pack. Open it in a browser. |

## How to use it

The simple path:

1. Paste the block from `START.md` into Claude Code, in the project folder you work in, and add one sentence, such as "I want an agent that prepares my Monday status report from last week's tickets".
2. Read the size check. If Claude says something smaller than an agent is enough, you may stop there.
3. Read the plan table. Every part marked "Guess" is a guess. Answer the (at most 3) questions.
4. Say yes to the flow page and the pack. You get `role-flow.html` and `role-pack.json`, a quick first draft, version 0.
5. Build the agent as in step 6 of the careful path below.

The careful path, for a job you do often and want to get right:

1. Optional: paste the block from `SWEEP.md` into Claude Code, in the project folder you work in. Say yes or no to each source it asks about.
2. In the same chat, paste the block from `INTERVIEW.md`. Have one real example of the job at hand, and what you produced that time. Answer its questions.
3. Say yes to the flow page, open `role-flow.html` in a browser, and read the plan as a picture. To change a step, tell Claude the step number and what to change.
4. Say which sources the agent should read itself later and which you will paste in, and let it try the plan on your real example. Read the pack it shows you. Only if you say yes does it write `role-pack.json` in the current folder.
5. Optional: paste the block from `CHECK.md` to review the pack. It prints a table and one change to make first, and changes nothing.
6. Build the agent: if your team builds agents with Hermes, open its `hermes-bots` repo, paste the prompt in `role-packs/BUILD.md` into Claude Code, and give it your pack. One command makes the agent folder; the prompt walks you through install, logins and the real test on your example (keep it as `role-baseline.md` when the interview offers).
7. Use the agent on real work and write down what was wrong in `role-notes.md`.
8. Paste the block from `EVALS.md` to turn those notes into test cases in `role-evals.md`. Start small, and add a case for each real failure.
9. Later: paste the block from `NEXT.md` to draft the next version, and build it again with `--update`.

To add a sub-agent to Claude Code itself, next to the agents and skills you have, paste the block from `ADD.md`. It takes one sentence or a finished `role-pack.json`.

## For people who work on this repo

The repo holds a Claude Code skill, `.claude/skills/flow-page/`. It loads when you open Claude Code in this repo. It holds the layout and reading rules of the flow page, and it draws a flow page from a pack that exists already. The interview prompt does not need the skill: the prompt carries its own short copy of the layout.

## Before you start

- Claude reads only what you allow, and only on your machine. But what Claude reads is sent to the model provider as part of the chat, and it counts against your plan.
- Your history files are plain text and can hold secrets. The sweep prompt tells Claude not to quote anything that looks like a key, and not to open settings files or `.env` files.
- The `role-pack.json` and the `role-flow.html` you get are yours to keep or delete. Do not commit them to a shared repo: they describe how you work.
- The pack is version 0: a first draft to improve, not a proven process. `NEXT.md` drafts the next version from your notes. Only `ADD.md` adds an agent, as one file, after you say yes. Nothing here turns on scheduled work.
