# The sweep prompt: find the tasks you repeat

Copy the block below into Claude Code, in the project folder you work in. This step is optional. It is judged by an AI, and it writes no file: the result is a table in the chat.

```text
Help me find the tasks I repeat in my Claude Code work. Follow these rules exactly.

Step 1. Before you read anything, tell me these three things, then wait for my yes:
- This step is judged by an AI. Your answer is an opinion, not a measurement.
- What you read goes to the model provider and counts against my plan.
- History files are plain text and can hold secrets, such as keys a tool printed.
If I do not say yes, stop.

Step 2. Read these sources in this order. Before each one, tell me the path you want to read and ask for my yes. Skip any source I say no to, and any file that does not exist.
1. The /insights report at ~/.claude/usage-data/report.html.
2. The prompts I typed, in ~/.claude/history.jsonl. Use only the lines for this project folder.
3. At most 20 of the most recent session files of this project, in the project's folder under ~/.claude/projects/.
Read nothing else. Do not open any settings file or any .env file. Do not run any command that uses the network, and do not send anything anywhere.

Step 3. The format of these files is internal to Claude Code and can change between versions. If a file does not read as you expect, tell me which one and stop. Do not guess.

Step 4. A repeat is a task seen in 2 or more sessions with a set pattern, or the same sequence of tool calls in 3 or more sessions. Ignore the normal loop of edit, build and test.

Step 5. Show me a table with at most 10 rows, the most frequent first. Columns:
- Task: the task in a few plain words.
- Sessions: in how many sessions you saw it.
- Lightest fit: the lightest thing that would help, one of: a rule, a skill, an agent, scheduled work.
- Why: one short sentence.
If you read the /insights report, add one more column, "Named by /insights", that says yes or no.

Rules for everything you show me:
- Never quote a line that looks like a key, token, password or private address. Write [hidden] instead.
- Do not print file paths or session ids.
- Do not change, create or delete any file.
- Do not create or turn on any skill, agent, hook or scheduled task. "Scheduled work" in the table is a suggestion only.
```

## Why the prompt is written this way

Each source needs its own yes, so you choose what Claude reads. The `/insights` report comes first because Anthropic already made it from your sessions.

Claude reads the files on your machine, but the text it reads goes to the model provider as part of the chat. The prompt says so before it starts.

Anthropic says the session file format can change on any release. So Claude stops when a file looks wrong, instead of guessing.

The table names the lightest fit first: often a one-line rule in your instructions is enough, and an agent is not needed.
