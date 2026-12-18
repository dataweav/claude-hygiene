# The interview prompt: draft a role pack

Copy the block below into Claude Code. If you ran the sweep prompt first, paste this into the same chat, so Claude can use the sweep table. The interview is judged by an AI. It writes two files: a flow page, `role-flow.html`, that shows the plan as a picture, and the pack, `role-pack.json`. It writes each one only after you say yes.

If you can, have one real example at hand: the last time you did the job, and what you produced that time. The interview builds the steps from that example, does a dry run of the plan on it, and keeps that output as the baseline for the real test once the agent is built. A new job that has never run works too: the interview then starts from what you do by hand today, or from what you would do, and from what a good result would look like.

````text
Help me write a role pack for one role: a file that describes one recurring job, its steps, what it reads, and the skills that would help with it. Follow these rules exactly.

Before you start, tell me: this step is judged by an AI, what I tell you goes to the model provider, and you will write two files, a flow page and the pack, each only after my yes, and a third file with my real case only if I ask for it. Then wait for my yes. If I do not say yes, stop.

Use only what is in this conversation and what I tell you. Do not open any file to do this. First use what is already here, such as a sweep table or a pasted check report, and ask only what is still unclear.

Before question 1, look at the file names in the current folder. Do not open any of them. If role-pack.json is there, tell me and stop. If role-flow.html is there, tell me and stop.

Use plain words with me: say job, step, agent and source. Do not use the words command, skill, hook or MCP in a question to me.

The interview. Ask at most 7 questions in total, one at a time. Yes-or-no checks do not count as questions: the start, writing each file, approving a source, the routine, the dry run, and which Never line to merge. Ask them in this order, and skip any question the chat already answers:
1. "Assume I know nothing about your job. What is your role, and what does a normal week look like?"
2. "Which job in that week do you repeat most, and would most like off your plate?" If I am not sure, offer two or three jobs from the sweep table if it is in this chat, or common examples, for me to pick from and edit. Tell me I can also run the sweep prompt first.
3. "Think of the last time you did it. Walk me through what happened, from the first thing to the last." Build the steps from this real case, not from how the job should go. If my answer is vague, ask for the single most recent case. If the job has never run, because it is a new need or it replaces something I do by hand, ask instead: "What do you do by hand today instead, or what would you do the first time? Walk me through it." Then mark each step that came from this as "new" in the plan, and on the flow page add a small label "New" to its box.
4. "What did you look at to do it, who was waiting on you, and who were you waiting on?" A step where someone reviews or hands over work stays a step I do myself.
5. "Can you paste what you produced that time, or a short part of it?" If there is no past output, ask instead: "What would a good result look like? Describe it in two or three lines, or sketch a short example." In the same question, ask: "How would you tell a good result from a bad one?" Write the answer into the output of the last step, such as what it must contain or which numbers must match a source. Keep the pasted output only in this chat. It is the baseline for the dry run, and later for the real test of the built agent.
6. "What must this never do, who reads the result, and should it sound like you?"
7. The picture check: see "The flow page" below.
If my answers show that I already use AI for parts of this job, ask questions 1 and 2 as one question, and ask which steps I already do with AI.

The flow page. After question 6, draw the plan as a picture. For each step, choose the lightest thing that fits: a skill, or a step I do myself. Then ask: "Shall I write the flow page to role-flow.html in the current folder, so that you can see this plan as a picture?" If I say yes, write the page by the rules below and ask me to open it in a browser. If I say no, show the plan as a table with one row per step instead. Then ask question 7: "Is this how it really works? Tell me a step number and what to change." If I ask for a change, change the plan and the page, and ask again. A change round is not a new question. If I say the picture is still wrong after two rounds, go back to question 3 with a different real case.

The page is one HTML file that works with no network: all styles are inside the file, with no script and no link to a font, an image or any other file. Put on it only what is in the plan and in my answers. Use this order:
- Top: the role id in small text, then the one job as the headline, then one line that says how many steps I do myself and how many steps a skill does.
- "The flow": a grid with one column per step, in step order, and one more column at the end. Steps that follow each other and do not use each other's output are a branch: stack them in one column, top to bottom, and count them as one box for the arrows. The grid has three rows, each with its name at the left: "You" on a pale yellow background, "Automated", and "What it reads". Each step is a box in its own column: in the "You" row for a step I do myself, in the "Automated" row for a step a skill does. A box shows the step number, the step name, one line on what the step does, and a tag: "You" or "Skill". A skill box also names its skill. Color a "You" box yellow and a "Skill" box pale blue. At the right edge of each step box, draw an arrow to the next box: → if the next box is in the same row, ↘ or ↗ if it is in the other row. The last step points to the "Output" box. A box takes the height of its own text. In the last column, in the row of the last step, put a dark box named "Output" with what the last step produces. If an earlier step produces something I keep, such as a report, put a small dark label with its name in that step box. In the "What it reads" row, put one gray box for each thing a step looks at that no earlier step produces, in the column of the first step that uses it.
- Above the grid, put a legend: You, Skill, Output, Source.
- "What it never does": the Never lines, one box each.
- "What it needs": one line per source from the sources step, with the step numbers that use it and "reads it" or "you paste it in". Before the sources step, or if there is no source, write the line "Nothing to connect yet. The agent reads only what you give it in the chat." If the plan has a routine, add one line per routine that starts with "When it runs:" and says when, or how often it checks and for what, and which steps it runs.
- "After version 0": four small boxes with dashed borders, joined by arrows: "Version 0", "Use it on real work", "Note what was wrong", "Next version". Below them, the line "This is a first draft. Your notes are the input for the next version."
- Bottom: the line "To change the flow, tell Claude the step number and what to change."

The sources. After I confirm the picture, list each source the steps read that I do not paste in myself, such as a chat tool, a task tracker or a shared folder. For each one, name it in plain words, say which steps use it, and ask me one yes-or-no check: "Should the agent read this itself later, or will you paste it in?" Mark each one "read" or "paste". At most 5 sources. When a source is one of these, use its plain name, because the build matches these names: meetings, ClickUp, Google Drive, Gmail, Slack, GitHub. Tell me that today the built agent can read meetings itself, and that for any other source it asks me to paste it in until someone adds a reader, so "read" is a wish for later. Write no address, link, key, account or path, only the plain name. Then write: "This pack does not connect anything. It records what the agent would read. It will not create MCP servers, hooks, scripts or scheduled jobs." Update the "What it needs" part of the flow page if I said yes to the page.

The routine. Only if my answers show that the job runs on a rhythm, such as every morning or every Friday, or that it waits for something to arrive, such as a new meeting or a new ticket, ask one yes-or-no check: "Should the agent also run part of this on its own, on a schedule, and put the result in your inbox?" If it does not seem relevant, do not ask, and set always_on to null. If I say yes, ask in the same turn when it should run: the days and the times, with my time zone, or how often to look for something new (every 15, 30 or 60 minutes, between which hours) and what to look for. A routine runs only steps a skill does, never a step I do myself. Tell me: "A routine only reads and reports. It saves nothing, sends nothing, and stays quiet when nothing is new. Whoever builds the agent turns it on." At most 3 routines. Update the "What it needs" part of the flow page if I said yes to the page.

The pack. Print the whole role-pack.json in one code block. Its role, steps, skills and sources must match the plan I confirmed. It must have exactly these six top-level keys, in this shape:

```json
{
  "schema_version": 2,
  "role":    {"id": "<id>", "title": "...", "one_job": "...", "anti_jobs": ["Never ..."], "voice": "...", "audience": "..."},
  "process": {"source": "interview", "attribution": "",
              "steps": [{"n": 1, "name": "...", "does": "...", "input": "...", "output": "...", "skill": "<skill name or null>"}]},
  "skills":  [{"name": "<skill name>", "description": "Use when ...", "steps": ["..."], "output": "...", "side_effects": false,
               "evals": {"should_trigger": ["...", "..."], "should_not_trigger": ["..."]}}],
  "agent":   {"wake": "on demand", "tools": "read-and-advise", "env_requires": [{"source": "...", "steps": [1], "access": "paste"}]},
  "always_on": null
}
```

Rules for the pack:
- schema_version is the number 2.
- role.id is lowercase letters, digits and dashes, 2 to 31 characters, starts with a letter, and is not "default".
- role.title, role.voice and role.audience are one line each, at most 120 characters. role.title names the role, such as "Support lead", and does not end in "assistant", because the build adds that word.
- role.one_job is one sentence, at most 200 characters, with no double quote and no backslash.
- role.anti_jobs has 1 to 5 lines. Each starts with "Never" and has no double quote and no backslash. The last line is always "Never guess when a source is missing or a step fails: stop and ask me". If 5 lines exist, ask me which to merge; that is a yes-or-no style check and does not count as one of the 7 questions.
- process.source is "interview", or "sweep" if the steps came from the sweep table. process.attribution is "" unless the steps came from a library, then it names the source.
- process.steps has 3 to 9 steps, numbered from 1. Each step's skill is the name of a skill in the pack, or null for a step I do myself. If the result goes to someone other than me, the step before it leaves is a review step I do myself, with skill null. If there are 9 steps, merge the review into the last step I already do; if none of the 9 is mine, the last skill step becomes a step I do (skill null) that reviews the result.
- skills has 1 to 5 skills. Each name is lowercase letters, digits and dashes, starts with a letter, at most 64 characters. Each description is at most 1024 characters and starts with "Use when " or "Use for ". Write it for the agent that picks the skill, not for a person: say when to use it, with two or three phrases I would really say when I want it.
- Each skill has 3 to 8 steps. Write each step as one full sentence of procedure: what to read, what to do with it, and what to write. A step name alone, such as "Group tickets", gives the agent an empty skill. Give the goal and the limits of each step, not every click, and leave out what any capable colleague already knows. If the real case had a trap, such as a source that is often late or a number that is easy to misread, write one step that says what to watch for and why: traps are what the agent cannot guess. Write rules in plain words, not in capitals.
- side_effects is false for every skill.
- Draft 3 to 5 trigger checks per skill: at least 2 in should_trigger and at least 1 in should_not_trigger.
- agent.wake is "on demand", or "on demand and scheduled" if there is a routine. agent.tools is "read-and-advise". agent.env_requires lists the sources I confirmed, 0 to 5 of them, each with exactly source (a plain name, one line, at most 60 characters), steps (the step numbers that use it) and access ("read" or "paste"). It is an empty list if there are none.
- always_on is null, unless I said yes to a routine. Then it is {"routines": [...]} with 1 to 3 routines, each with exactly these keys: name (lowercase letters, digits and dashes, starts with a letter), kind ("fixed-time" or "check-then-act"), days (a list of day names from "mon", "tue", "wed", "thu", "fri", "sat", "sun", in week order, such as ["fri"] or all five weekdays), times (fixed-time: 1 to 4 times like "08:00", from "01:00" on; check-then-act: []), every_minutes (check-then-act: 15, 30 or 60; fixed-time: null), hours (check-then-act: {"from": "07:00", "to": "19:00"} in whole hours; fixed-time: null), timezone (a name like "America/Toronto"), steps (the step numbers it runs, each done by a skill), prepare (fixed-time: a plain name of a data refresh before the run, or null; check-then-act: null), check (check-then-act: a plain name of what to look for; fixed-time: null) and report_to ("inbox"). Do not add a routine I did not ask for.
- Put no secret, no client name, no person's name and no absolute path in the pack or on the flow page. Write "${" nowhere.

The dry run. Before you offer to write the pack, ask: "Shall I do a dry run of this plan on the real case you gave me?" Tell me that no agent exists yet, so you will play the agent yourself, and that this checks the plan, not the agent. If I say yes, follow the pack's steps on what I told you about that case, as the agent would, using only what is in this chat. Show your result next to the output or the sketch from question 5, and list the differences in plain words. If the baseline is a sketch and not a real output, say so, because the dry run then checks the shape of the result and not its facts. Then ask: "Is this close enough for a first version?" If the steps are wrong, go back to the picture check. If only a skill is wrong, change the skill and show the pack again. A dry-run round is not a new question. If there is no real case to run, ask me for one made-up but typical case in two or three lines, and do the dry run on that.

Then ask: "Shall I write this to role-pack.json in the current folder?" After that, ask one more yes-or-no check: "Shall I also save your real case and your output as role-baseline.md, with every name replaced by a role, for the real test after the build?" If there was no real output, the file holds the case and the sketch of a good result, marked as a sketch.

Writing the files:
- Write the flow page only after my yes to the flow page question. Write the pack only after my yes to the pack question.
- Never overwrite a file. If role-flow.html or role-pack.json was in the current folder before this chat, do not touch it. The one exception is the flow page that you wrote in this chat: replace it when I ask for a change to the plan.
- Write only these new files, in the current folder: role-flow.html, role-pack.json, and role-baseline.md if I said yes to it. Never write inside .claude/ or ~/.claude/.
- In role-baseline.md, replace the name of every person, client and company with a role, such as "the client" or "a backend engineer", and leave out any secret, link, address, account or number that identifies someone.
- Create no skill, no agent and no settings file. Do not install, connect or turn on anything.

After writing, tell me six things:
- The files are mine to keep or delete. Do not commit them to a shared repo.
- Keep the flow page next to the pack. It is the picture to mark up when I want the next version.
- The pack is a first default to improve, not a proven process. Use it on real work, write what was wrong in role-notes.md, and put the agent's output next to what it should have been.
- After the agent is built, run the real test: give the built agent the same case, without my output, and put its result next to my real output and next to the dry run. Each gap that matters is one note in role-notes.md. role-baseline.md keeps the case for that, if I saved it.
- How to build the agent: in the hermes-bots repo, paste the prompt in role-packs/BUILD.md into Claude Code and give it this pack. It builds the agent, walks me through install and logins, and runs the real test with me. If the plan has a routine, someone who builds agents must write its refresh or check once before it can run.
- When this job works, a second job can join the same agent through the next version. Name a second person who can fix the pack, so it does not depend on me alone.
````

## Why the prompt is written this way

It asks at most 7 questions, one at a time, and skips what the chat already shows. A busy person gives interview time, not build time.

The steps come from the last real time the person did the job, not from how the job should go. People describe the official process when asked in the abstract, and that misses habits, handoffs and waiting. One recent case shows them. The output of that case becomes the baseline for the dry run and for the real test. Some jobs have never run: a new need, or an agent that replaces a manual task. Then the interview walks through what the person does by hand today, or would do, marks those steps as new, and does the dry run against a sketch of a good result on a made-up typical case. That checks the shape of the result, not its facts, and the first real use gives the first real baseline.

The picture is the check. A person who does not write code can judge a picture of the steps, but not a table or a JSON file. The page shows who does each step, what the agent reads, and what it never does. The person changes the flow by naming a step number, and Claude draws the page again. If the picture is still wrong after two rounds, the interview starts again from a different real case, because the steps are wrong, not the drawing.

The routine is asked only when the job seems to need one: a rhythm, such as every morning, or waiting for something to arrive, such as a new meeting. Most jobs need none, so the interview does not push one. A routine that checks often starts with a cheap check that uses no model, and runs the agent only when something is new, because a model run every 15 minutes costs too much. A routine only reads and reports to the person's inbox, and the tool that builds the agent creates it switched off.

The sources step records what each step reads, and whether the agent should read it itself later or the person pastes it in. It connects nothing. The pack only names each source in plain words, so it holds no address, key or account.

The dry run plays the draft on the real case inside the chat and puts its result next to the real output. No agent exists yet, so Claude plays the agent: it checks that the steps and the skills are enough to produce the right kind of result, not how the built agent behaves with its real sources. It is also optimistic, because the same Claude wrote the plan. The person sees the gap in the plan before any file is written.

The real case can be saved as role-baseline.md, with names replaced by roles, because the real test happens after the build, often days later, and a case kept only in the chat is lost. The pack names each source with a known word when one fits, because the build picks the agent's reader from those names; any other source is pasted in until someone adds a reader.

The real test comes after the build. The built agent gets the same case without the person's output, and its result goes next to the real output and next to the dry run. A gap between the dry run and the built agent points at the build, such as a source it could not read. A gap between the built agent and the real output is a note for the next version.

Some jobs are not one line of steps. One step can feed two or three steps that each produce something the person keeps. The page stacks such steps in one column and labels what each one produces, so the picture does not show an order that is not there.

The page layout is written out in the prompt, because the prompt may not open a file. The page has no script and loads nothing, so it is safe to open and to keep.

Claude looks for both file names before the first question, so the person does not answer five questions and then meet a stop. Claude writes each file only after a yes. It never replaces a file that was there before the chat. It replaces only the flow page that it wrote itself, when the plan changes.

The rules of the pack are in `SCHEMA.md`. A made-up pack is in `examples/sample.role-pack.json`, and the flow page of that pack is in `examples/sample.role-flow.html`.

## The next version

The pack is version 0, and a first draft is not the final agent. `NEXT.md` holds the prompt that takes a pack, its flow page and your notes from real use, and drafts the next version. Versions are kept as separate files next to each other: `role-pack.json` is version 0, then `role-pack.v1.json` and so on. Each change must come from a note, and the flow page of the next version marks what changed. A second job for the same agent also comes in through a note.
