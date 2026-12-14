# Role pack prompts (internal test)

This folder is an internal test. It is not part of the check.

The promises of the check are unchanged. `hygiene_check.py` still only reads, changes none of your files, prints no settings value, sends nothing, and uses no AI. Nothing in this folder is run by the check, and the check does not read this folder.

Both prompts are judged by an AI. When you paste one into Claude, Claude does the work, and its answer can differ from run to run.

## What is here

| File | What it is |
|---|---|
| `SWEEP.md` | A prompt that looks for tasks you repeat and names the lightest thing that would help with each one. It prints a table in the chat. It writes no file. |
| `INTERVIEW.md` | A prompt that asks you at most 6 questions about one role and drafts a `role-pack.json`. Before the pack, it can write a flow page, `role-flow.html`, that shows the plan as a picture. It writes each file only after you say yes. |
| `SCHEMA.md` | The rules of `role-pack.json`, version 1. |
| `examples/sample.role-pack.json` | A made-up pack that follows those rules. |
| `examples/sample.role-flow.html` | The flow page of that made-up pack. Open it in a browser. |

## How to use it

1. Optional: paste the block from `SWEEP.md` into Claude Code, in the project folder you work in. Say yes or no to each source it asks about.
2. In the same chat, paste the block from `INTERVIEW.md`. Answer its questions.
3. Say yes to the flow page, open `role-flow.html` in a browser, and read the plan as a picture. To change a step, tell Claude the step number and what to change.
4. Read the pack it shows you. Only if you say yes does it write `role-pack.json` in the current folder.

## For people who work on this repo

The repo holds a Claude Code skill, `.claude/skills/flow-page/`. It loads when you open Claude Code in this repo. It holds the layout and reading rules of the flow page, and it draws a flow page from a pack that exists already. The interview prompt does not need the skill: the prompt carries its own short copy of the layout.

## Before you start

- Claude reads only what you allow, and only on your machine. But what Claude reads is sent to the model provider as part of the chat, and it counts against your plan.
- Your history files are plain text and can hold secrets. The sweep prompt tells Claude not to quote anything that looks like a key, and not to open settings files or `.env` files.
- The `role-pack.json` and the `role-flow.html` you get are yours to keep or delete. Do not commit them to a shared repo: they describe how you work.
- The pack is version 0: a first draft to improve, not a proven process. The prompt that drafts the next version from your notes is not built yet. See the end of `INTERVIEW.md`. Nothing here installs a skill or an agent, and nothing here turns on scheduled work.
