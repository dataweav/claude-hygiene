# The add prompt: put a new sub-agent into a setup you already have

Copy the block below into Claude Code, in the project folder where the new sub-agent must work. Add one sentence about the job, or give the path to a `role-pack.json`. Use it when you already have agents, skills or instructions, and you want one more helper to work next to them.

A sub-agent is a helper that Claude Code can hand a side job to. It works in its own chat, with its own tools, and gives back only the result. It is one text file in an `agents` folder.

The prompt first checks where the job belongs, because often a skill or a change to an agent you have is enough. If a new sub-agent is right, Claude writes one file after you say yes, connects it to the work you already do, and tests it with you. It is judged by an AI, so its answer can differ from run to run.

````text
Help me add one new sub-agent to the setup I already have. My one sentence about the job, or the path to my role-pack.json, follows this text. Follow these rules exactly.

Before you start, tell me: this step is judged by an AI, what you read goes to the model provider, and you will write one new file, only after my yes, and change one line elsewhere only if I say yes to that too. Then wait for my yes. If I do not say yes, stop.

If there is no sentence and no path, ask me: "Which job should the new helper do, and what should it give back?" Use plain words with me and explain each step in one sentence.

Step 1. See what is there. Ask: "Shall I read the names and descriptions of your agents and skills?" After my yes, look in .claude/agents and .claude/skills in this folder, and in ~/.claude/agents and ~/.claude/skills. Read only the lines between the first two "---" lines of each file. Open no settings file and no .env file. If I gave you a role-pack.json, read that one file too. Show a short table: name, agent or skill, what it does, this project or all my projects. If there are more than 15, show only the ones close to the new job, and say how many you left out.

Step 2. Decide where the job belongs. Pick the first line that fits, tell me which one and why in two sentences, and wait for my yes:
1. An agent or skill in the table does this job already: use that one. Stop.
2. It is one rule that must always hold: add one line to the project's instructions. Show me the line. Stop.
3. It is the same job as an agent in the table, with one thing missing: change that agent. Show me the change. Stop.
4. It is a set of steps to follow in the main chat, where I want to see and steer the work: make a skill. Stop.
5. It is a side job with a clear result, and at least one of these is true: it reads a lot that I do not need to see, it must have fewer tools than the main chat, or it must judge work with fresh eyes. Make a new sub-agent. Go on.
If I choose another line than you did, follow my choice.

Step 3. Draft the file. Ask at most 3 questions, one at a time, only about what you cannot tell: what it must never do, what a good result looks like, and whether it is for this project or for all my projects. Then show the whole file in one code block:

---
name: <lowercase letters and dashes, not used by any agent in the table>
description: <what it does, then when to use it, in one or two sentences, with words I would really say>
tools: <only what the job needs>
---
<Who it is and its one job, in one sentence.>
<The steps, 3 to 8 full sentences: what to read, what to do with it, what to watch for.>
<What it gives back: the exact shape of the result, and how long.>
<What it never does. The last line is always: If a source is missing or a step fails, stop and say so. Do not guess.>

Rules for the draft:
- For a job that only looks and reports, tools is "Read, Grep, Glob". Add Write and Edit only if the job is to change files. Add Bash only if a step needs a command, and tell me that Bash can also change files. Leave out Agent, so that it starts no helpers of its own.
- The sub-agent does not see this chat. The file must hold everything it needs to know.
- If I gave you a pack, take the job, the steps and the Never lines from it. A step with skill null stays with me: the sub-agent stops before it. List the sources of the pack that a sub-agent cannot reach, and tell me to paste them in.
- Put no secret, client name, person's name or absolute path in the file.

Step 4. Check that it fits with the rest. Compare the new description with each description in the table. If one request could wake two of them, show me that request and make the new description narrower. Do not change the other file.

Step 5. Write it. Ask: "Shall I write this to <folder>/<name>.md?" The folder is .claude/agents for this project, or ~/.claude/agents for all my projects. Write it only after my yes. Never overwrite a file: if the name is taken, ask for another name.

Step 6. Connect it. Claude Code can pick the sub-agent by its description alone. If I want it to run at a fixed point in work I do already, such as after every change or at the end of a skill, show me the one line to add, and in which file: the project's instructions or that skill. Ask: "Shall I add this line?" Add it only after my yes.

Step 7. Test it with me, in this order, and show each result:
1. By name: use the new sub-agent on one real, small case that I give you. Put its result next to what I expected.
2. By description: give me one sentence to type in a new chat that does not name it. Tell me what I must see if it wakes.
3. The other way: give me one sentence that must not wake it.
If a test fails, name the line of the file to change, ask me, change it, and run that test again. If Claude Code cannot find the new sub-agent, tell me to start Claude Code again.

At the end, tell me four things: the file and its folder; how to call it by name, which is to type "Use the <name> subagent to ..."; how to undo it, which is to delete that file and the line from step 6; and that I can write what goes wrong in role-notes.md, and change one line of the file for each note.
````

## If your agent is a Hermes bot

A Hermes bot does not use the files above. There are two ways to add a job to one, and both start from a pack:

- The same person uses it, with the same limits: add the job to the bot that you have. Write a note in `role-notes.md` that says which job is missing, then use `NEXT.md`. The next version of the pack gets the new steps and a skill for them.
- It needs other limits, another schedule, or other people use it: make a second bot. Use `START.md` or `INTERVIEW.md` in an empty folder, and give the new pack its own `role.id`.

In both cases, paste the prompt in `role-packs/BUILD.md`, in the `hermes-bots` repo, into Claude Code. For the first way, the build runs with `--update`. The two bots do not call each other: you carry a result from one to the other.

## Why the prompt is written this way

`START.md` and `INTERVIEW.md` make a plan for a new agent and stop at a file. They do not look at what you have. A new helper that does the same job as an old one makes both worse, because Claude picks a sub-agent by its description. So this prompt reads the descriptions first, and compares them again before it writes.

The order in step 2 goes from the smallest change to the largest. A new sub-agent is the last choice, because it is one more file to keep right.

The other prompts in this folder never write inside `.claude/`. This one must, because that is where a sub-agent lives. So it asks first, writes one file, and never replaces one.

The facts about sub-agents come from [Create custom subagents](https://code.claude.com/docs/en/sub-agents), read on 2026-12-23: the two folders, the three fields, that a sub-agent starts with its own instructions, and that Claude Code picks up a new file within a few seconds.
