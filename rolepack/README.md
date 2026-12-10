# Role pack prompts (internal test)

This folder is an internal test. It is not part of the check.

The promises of the check are unchanged. `hygiene_check.py` still only reads, changes none of your files, prints no settings value, sends nothing, and uses no AI. Nothing in this folder is run by the check, and the check does not read this folder.

Both prompts are judged by an AI. When you paste one into Claude, Claude does the work, and its answer can differ from run to run.

## What is here

| File | What it is |
|---|---|
| `SWEEP.md` | A prompt that looks for tasks you repeat and names the lightest thing that would help with each one. It prints a table in the chat. It writes no file. |
| `INTERVIEW.md` | A prompt that asks you at most 6 questions about one role and drafts a `role-pack.json`. It writes that one file only after you say yes. |
| `SCHEMA.md` | The rules of `role-pack.json`, version 1. |
| `examples/sample.role-pack.json` | A made-up pack that follows those rules. |

## How to use it

1. Optional: paste the block from `SWEEP.md` into Claude Code, in the project folder you work in. Say yes or no to each source it asks about.
2. In the same chat, paste the block from `INTERVIEW.md`. Answer its questions.
3. Read the pack it shows you. Only if you say yes does it write `role-pack.json` in the current folder.

## Before you start

- Claude reads only what you allow, and only on your machine. But what Claude reads is sent to the model provider as part of the chat, and it counts against your plan.
- Your history files are plain text and can hold secrets. The sweep prompt tells Claude not to quote anything that looks like a key, and not to open settings files or `.env` files.
- The `role-pack.json` you get is yours to keep or delete. Do not commit it to a shared repo: it describes how you work.
- The pack is a first draft to improve, not a proven process. Nothing here installs a skill or an agent, and nothing here turns on scheduled work.
