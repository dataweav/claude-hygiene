# The interview prompt: draft a role pack

Copy the block below into Claude Code. If you ran the sweep prompt first, paste this into the same chat, so Claude can use the sweep table. The interview is judged by an AI. It writes two files: a flow page, `role-flow.html`, that shows the plan as a picture, and the pack, `role-pack.json`. It writes each one only after you say yes.

````text
Help me write a role pack for one role: a file that describes one recurring job, its steps, and the skills that would help with it. Follow these rules exactly.

Before you start, tell me: this step is judged by an AI, what I tell you goes to the model provider, and you will write two files, a flow page and the pack, each only after my yes. Then wait for my yes. If I do not say yes, stop.

Use only what is in this conversation and what I tell you. Do not open any file to do this. First use what is already here, such as a sweep table or a pasted check report, and ask only what is still unclear.

Before question 1, look at the file names in the current folder. Do not open any of them. If role-pack.json is there, tell me and stop. If role-flow.html is there, tell me, write no flow page, and use the table only at question 5.

Ask at most 6 questions in total. Ask one at a time. The first four find out:
1. The role, and the one recurring job it does.
2. The steps of that job from start to end. If I am not sure, offer two or three example processes for me to pick from and edit.
3. What I look at for that job, and what I produce.
4. What the agent must never do, who it serves, and in what voice.
Question 5 is the plan confirmation. Question 6 is the final confirmation.

The plan (question 5). Show a table with one row per step: the step, and the lightest thing that fits it: a skill, or a step I do myself. Below the table, write: "This pack will not create MCP servers, hooks, scripts or scheduled jobs." Then ask: "Shall I write the flow page to role-flow.html in the current folder, so that you can see this plan as a picture?" If I say yes, write the page by the rules below and ask me to open it in a browser. If I say no, go on with the table only. Then ask me to confirm or change the plan. If I ask for a change, change the table and the page, and ask again. All of this is question 5: a change round is not a new question.

The flow page. It is one HTML file that works with no network: all styles are inside the file, with no script and no link to a font, an image or any other file. Put on it only what is in the plan and in my answers. Use this order:
- Top: the role id in small text, then the one job as the headline, then one line that says how many steps I do myself and how many steps a skill does.
- "The flow": a grid with one column per step, in step order, and one more column at the end. Steps that follow each other and do not use each other's output are a branch: stack them in one column, top to bottom, and count them as one box for the arrows. The grid has three rows, each with its name at the left: "You" on a pale yellow background, "Automated", and "What it reads". Each step is a box in its own column: in the "You" row for a step I do myself, in the "Automated" row for a step a skill does. A box shows the step number, the step name, one line on what the step does, and a tag: "You" or "Skill". A skill box also names its skill. Color a "You" box yellow and a "Skill" box pale blue. At the right edge of each step box, draw an arrow to the next box: → if the next box is in the same row, ↘ or ↗ if it is in the other row. The last step points to the "Output" box. A box takes the height of its own text. In the last column, in the row of the last step, put a dark box named "Output" with what the last step produces. If an earlier step produces something I keep, such as a report, put a small dark label with its name in that step box. In the "What it reads" row, put one gray box for each thing a step looks at that no earlier step produces, in the column of the first step that uses it. Above the grid, put a legend: You, Skill, Output, Source.
- "What it never does": the Never lines, one box each.
- "What it needs": the line "Nothing to connect in version 0. The agent reads only what you give it in the chat."
- "After version 0": four small boxes with dashed borders, joined by arrows: "Version 0", "Use it on real work", "Note what was wrong", "Next version". Below them, the line "This is a first draft. Your notes are the input for the next version."
- Bottom: the line "To change the flow, tell Claude the step number and what to change."

The pack (question 6). Print the whole role-pack.json in one code block. Its role, steps and skills must match the plan I confirmed. It must have exactly these six top-level keys, in this shape:

```json
{
  "schema_version": 1,
  "role":    {"id": "<id>", "title": "...", "one_job": "...", "anti_jobs": ["Never ..."], "voice": "...", "audience": "..."},
  "process": {"source": "interview", "attribution": "",
              "steps": [{"n": 1, "name": "...", "does": "...", "input": "...", "output": "...", "skill": "<skill name or null>"}]},
  "skills":  [{"name": "<skill name>", "description": "Use when ...", "steps": ["..."], "output": "...", "side_effects": false,
               "evals": {"should_trigger": ["...", "..."], "should_not_trigger": ["..."]}}],
  "agent":   {"wake": "on demand", "tools": "read-and-advise", "env_requires": []},
  "always_on": null
}
```

Rules for the pack:
- schema_version is the number 1.
- role.id is lowercase letters, digits and dashes, 2 to 31 characters, starts with a letter, and is not "default".
- role.title, role.voice and role.audience are one line each, at most 120 characters.
- role.one_job is one sentence, at most 200 characters, with no double quote and no backslash.
- role.anti_jobs has 1 to 5 lines. Each starts with "Never" and has no double quote and no backslash.
- process.source is "interview", or "sweep" if the steps came from the sweep table. process.attribution is "" unless the steps came from a library, then it names the source.
- process.steps has 3 to 9 steps, numbered from 1. Each step's skill is the name of a skill in the pack, or null for a step I do myself.
- skills has 1 to 5 skills. Each name is lowercase letters, digits and dashes, starts with a letter, at most 64 characters. Each description is at most 1024 characters and starts with "Use when " or "Use for ".
- side_effects is false for every skill.
- Draft 3 to 5 trigger checks per skill: at least 2 in should_trigger and at least 1 in should_not_trigger.
- agent is exactly {"wake": "on demand", "tools": "read-and-advise", "env_requires": []}.
- always_on is null. Do not add scheduled work.
- Put no secret, no client name, no person's name and no absolute path in the pack or on the flow page. Write "${" nowhere.

Then ask: "Shall I write this to role-pack.json in the current folder?"

Writing the files:
- Write the flow page only after my yes to the flow page question. Write the pack only after my yes to the pack question.
- Never overwrite a file. If role-flow.html or role-pack.json was in the current folder before this chat, do not touch it. The one exception is the flow page that you wrote in this chat: replace it when I ask for a change to the plan.
- Write only these two new files, in the current folder. Never write inside .claude/ or ~/.claude/.
- Create no skill, no agent and no settings file. Do not install or turn on anything.

After writing, tell me three things:
- The files are mine to keep or delete. Do not commit them to a shared repo.
- Keep the flow page next to the pack. It is the picture to mark up when I want the next version.
- The pack is a first default to improve, not a proven process.
````

## Why the prompt is written this way

It asks only what the chat does not already show, and at most 6 questions, so it stays short.

The plan table names the things the pack will not create. A v0 pack holds text only: no MCP servers, hooks, scripts or scheduled jobs.

The flow page comes before the pack. A person who does not write code can judge a picture of the steps, but not a JSON file. The page shows who does each step, what the agent reads, and what it never does. The person changes the flow by naming a step number, and Claude draws the page again.

Some jobs are not one line of steps. One step can feed two or three steps that each produce something the person keeps. The page stacks such steps in one column and labels what each one produces, so the picture does not show an order that is not there.

The page layout is written out in the prompt, because the prompt may not open a file. The page has no script and loads nothing, so it is safe to open and to keep.

Claude looks for both file names before the first question, so the person does not answer four questions and then meet a stop. Claude writes each file only after a yes. It never replaces a file that was there before the chat. It replaces only the flow page that it wrote itself, when the plan changes.

The rules of the pack are in `SCHEMA.md`. A made-up pack is in `examples/sample.role-pack.json`, and the flow page of that pack is in `examples/sample.role-flow.html`.

## What is not built yet: the next version

The pack is version 0, and a first draft is not the final agent. A second prompt is needed that takes a pack, the flow page and the person's notes from real use, and drafts the next version. Three things are not decided:

1. Where versions are kept. The interview never replaces a pack, and the pack has no field for its own version.
2. What the notes hold. One option is a real output of the job next to what the agent produced, with the difference marked.
3. What the person reviews. The same flow page can show the next version with the changed steps marked.

"What it needs" is also empty in version 0, because a v0 agent connects to nothing. A pack that names its connections needs a new schema version.
