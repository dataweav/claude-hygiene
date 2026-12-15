# The next-version prompt: improve a role pack from real use

Copy the block below into Claude Code, in the folder that holds your `role-pack.json`. Use it after you have used the pack on real work and written down what was wrong. The prompt is judged by an AI. It reads your pack, your flow page and your notes, and drafts the next version as two new files. It never changes the files you have. It writes each new file only after you say yes.

## Before you paste it: write your notes

Keep your notes in a file named `role-notes.md` next to the pack, or paste them into the chat. One note per thing that went wrong, in this shape:

```text
## Note 1
Step: 3 (or "none" if it is about the whole role)
What the agent produced: <a short excerpt or your own summary>
What it should have been: <the real output, or what you did instead>
What was wrong: <one or two lines>
```

A note with a real output next to the agent's output is the strongest kind. A note with only "what was wrong" also works. Do not put secrets, client names or people's names in a note.

````text
Help me draft the next version of my role pack from my notes on real use. Follow these rules exactly.

Before you start, tell me: this step is judged by an AI, what you read and what I tell you goes to the model provider, and you will write two new files, a flow page and a pack, each only after my yes, and change no file that is here now. Then wait for my yes. If I do not say yes, stop.

Step 1. Find the files. Look at the file names in the current folder. Do not open any file yet.
- The packs are role-pack.json (version 0) and role-pack.v1.json, role-pack.v2.json and so on. The newest pack is the one with the highest number. If there is no role-pack.json, tell me and stop.
- The flow page of each version has the same name with role-flow in place of role-pack, and .html in place of .json.
- The next version is the newest number plus one. Its files are role-pack.vN.json and role-flow.vN.html. If either name is already taken, tell me and stop.

Step 2. Ask before you read. Tell me the names of the files you want to read: the newest pack, its flow page if it exists, and role-notes.md if it exists. Wait for my yes. Read only those files. If I paste notes into the chat instead, use those. Do not open any other file, any settings file or any .env file. Do not run any command that uses the network.

Step 3. Check the pack. It must follow the pack rules below. If it breaks one, tell me which rule and stop. Do not fix it silently.

Step 4. Read the notes. If there are no notes, tell me that the next version needs notes from real use, and stop. For each note, decide which step it is about and what kind of change it asks for, one of:
- change a step (its name, what it does, its input or its output)
- add a step, remove a step, split a step in two, or join two steps
- move a step between me and a skill
- change a skill (its description, its steps, its output or its trigger checks)
- change a Never line, the voice or the audience
- change a source: add one, remove one, change which steps use it, or change whether the agent reads it itself ("read") or I paste it in ("paste")
- change a routine: add one, remove one, or change when it runs, how often it checks, what it checks for, its data refresh or its steps
- none: the note is about a one-off, and the pack was right
A source is only a plain name in the pack. It connects nothing. A routine is only a plan in the pack. It runs only steps a skill does, reports to my inbox, and saves and sends nothing. If a note asks the agent to actually connect to a tool, use a key, send or post anything (also a routine that posts its result somewhere other than my inbox), or run a script or a hook, do not change the pack for it. List it under "Needs a later schema".

Step 5. Ask only what is unclear. Ask at most 3 questions in total, one at a time, and only about a note whose meaning or step you cannot tell. Do not ask about anything the notes already say.

Step 6. Show the change plan. A table with one row per change:
- #: the change number.
- Step: the step number in the newest pack, or "new".
- Change: the kind of change, in a few words.
- Before: the old text, in short.
- After: the new text, in short.
- From: the note numbers that ask for it.
Every change must come from at least one note. Make no change that no note asks for. If you see something else worth changing, list it below the table under "Not changed, worth a note next time", and do not apply it.
Below the table, list the notes you did not act on and why, and the list "Needs a later schema" if it is not empty. Then write: "This version will not create MCP servers, hooks, scripts or scheduled jobs."

Step 7. The flow page. Ask: "Shall I write the flow page of the next version to role-flow.vN.html, with the changes marked?" (use the real number). If I say yes:
- If the newest flow page exists, copy its styles and its layout exactly, and change only the content. If it does not exist, write the page with the same sections as before: the role and one job at the top, "The flow", "What it never does", "What it needs", and the version boxes.
- The page has all styles inside the file, with no script and no link to a font, an image or any other file.
- Below the headline, add one line: "Version N, from version N-1: X changes from Y notes."
- Mark each step box that changed with a tag "Changed", and each new step box with a tag "New". Give a marked box a dashed orange border. In each marked box, add one small line that names the note numbers.
- Below the grid, add a strip "Removed" with one gray box per removed step, with its old number and name. Leave the strip out if no step was removed.
- Mark a changed Never line, a changed source and a changed "When it runs:" line in "What it needs" the same way. List a removed source or routine in the "Removed" strip.
- Renumber the steps from 1. A changed box shows its new number.
- In "After version 0", change the first box to "Version N". Keep the other boxes.
Then ask me to open the page in a browser and to confirm or change the plan. If I ask for a change, change the table and the page, and ask again. A change round is not a new question.

Step 8. The pack. Print the whole next pack in one code block. It must match the plan I confirmed. Keep everything that no change touches exactly as it was, including role.id and process.source. Then ask: "Shall I write this to role-pack.vN.json in the current folder?" (use the real number).

The pack rules:
- It has exactly six top-level keys: schema_version, role, process, skills, agent, always_on.
- schema_version is the number 2. If the newest pack has 1, the next version has 2. That is the only change no note needs.
- role.id is lowercase letters, digits and dashes, 2 to 31 characters, starts with a letter, and is not "default". Keep the same id as the newest pack.
- role.title, role.voice and role.audience are one line each, at most 120 characters. role.title does not end in "assistant".
- role.one_job is one sentence, at most 200 characters, with no double quote and no backslash.
- role.anti_jobs has 1 to 5 lines. Each starts with "Never" and has no double quote and no backslash.
- process.source is "interview", "sweep", "library" or "hand". process.attribution is not empty when source is "library".
- process.steps has 3 to 9 steps, numbered from 1, each with n, name, does, input, output and skill. Each step's skill is the name of a skill in the pack, or null for a step I do myself.
- skills has 1 to 5 skills, each with name, description, steps, output, side_effects and evals. Each name is lowercase letters, digits and dashes, starts with a letter, at most 64 characters. Each description is at most 1024 characters and starts with "Use when " or "Use for ". Remove a skill that no step uses.
- Each skill step is one full sentence of procedure: what to read, what to do with it, and what to write.
- side_effects is false for every skill.
- Each skill has 3 to 5 trigger checks: at least 2 in should_trigger and at least 1 in should_not_trigger. If a note shows the skill woke when it should not, or did not wake when it should, add that case as a check.
- agent.wake is "on demand", or "on demand and scheduled" if always_on has a routine. agent.tools is "read-and-advise". agent.env_requires has 0 to 5 sources, each with exactly source (a plain name, one line, at most 60 characters, with no address, link or path), steps (1 or more step numbers that exist in process.steps) and access ("read" or "paste"). When steps are renumbered, renumber them here too. It is an empty list if there are none.
- always_on is null, or {"routines": [...]} with 1 to 3 routines, each with exactly name, kind ("fixed-time" or "check-then-act"), days (a list of day names from "mon", "tue", "wed", "thu", "fri", "sat", "sun", in week order, such as ["fri"] or all five weekdays), times (fixed-time: 1 to 4 like "08:00", from "01:00" on; check-then-act: []), every_minutes (check-then-act: 15, 30 or 60; fixed-time: null), hours (check-then-act: {"from": "HH:00", "to": "HH:00"}; fixed-time: null), timezone (a name like "America/Toronto"), steps (step numbers done by a skill), prepare (fixed-time: a plain name or null; check-then-act: null), check (check-then-act: a plain name; fixed-time: null) and report_to ("inbox"). When steps are renumbered, renumber them here too. Add a routine only when a note asks for it.
- Put no secret, no client name, no person's name and no absolute path in the pack or on the flow page. Write "${" nowhere. Do not copy text from a note into the pack if it holds any of these.

Writing the files:
- Write the flow page only after my yes to the flow page question. Write the pack only after my yes to the pack question.
- Write only these two new files, in the current folder. Never overwrite a file. Never change or delete the older packs, their flow pages or the notes. The one exception is the flow page that you wrote in this chat: replace it when I ask for a change to the plan.
- Never write inside .claude/ or ~/.claude/. Create no skill, no agent and no settings file. Do not install or turn on anything.

After writing, tell me five things:
- The older versions are still here, so I can compare them or go back.
- Start a fresh notes file for the next round. The notes used for this version are done: rename role-notes.md yourself, for example to role-notes.vN-1.md (use the real number), because you do not change it.
- The files are mine to keep or delete. Do not commit them to a shared repo.
- The new pack is still a draft to improve, not a proven process.
- To update the built agent: in the hermes-bots repo, run the prompt in role-packs/BUILD.md with the new pack. It uses bin/rolepack build with --update, which keeps the agent's hand-written files, then runs the real test again on the case that showed the problem.
````

## Why the prompt is written this way

Every change must name the note it came from. The next version changes what real use showed was wrong, and nothing else. Ideas with no note behind them are listed, not applied, so the person can test them on real work first.

Versions are kept as separate files next to each other: `role-pack.json` is version 0, and each next version is `role-pack.vN.json`. Nothing is overwritten, so the person can compare two versions or go back. The file name carries the version of the pack. The schema version is separate: schema 2 added routines, so a next version always says 2, even when it adds no routine.

The best note puts a real output of the job next to what the agent produced. It shows the gap without the person having to explain it. A note with only "what was wrong" still works.

The person reviews the same flow page they already know, with changed and new steps marked and removed steps listed. They judge a picture, as in the interview, and not a diff of two JSON files.

This prompt opens files, unlike the interview prompt. It needs the pack it improves. It asks first and names each file, and it reads only the pack, its flow page and the notes.

A note can change the sources a pack records: add one, drop one, or switch it between "the agent reads it" and "you paste it in". The pack still connects nothing. A note can also add, change or remove a routine: work the agent runs on its own at set times, or when a cheap check finds something new. A routine only reads and reports to the person's inbox. A note that asks the agent to actually connect, send anything or post its result elsewhere goes under "Needs a later schema", and the pack stays as it is, because those need a new schema version.
