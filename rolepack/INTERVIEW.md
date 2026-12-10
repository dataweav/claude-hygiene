# The interview prompt: draft a role pack

Copy the block below into Claude Code. If you ran the sweep prompt first, paste this into the same chat, so Claude can use the sweep table. The interview is judged by an AI. It writes one file, `role-pack.json`, and only after you say yes.

````text
Help me write a role pack for one role: a file that describes one recurring job, its steps, and the skills that would help with it. Follow these rules exactly.

Before you start, tell me: this step is judged by an AI, what I tell you goes to the model provider, and you will write one file only after my yes. Then wait for my yes. If I do not say yes, stop.

Use only what is in this conversation and what I tell you. Do not open any file to do this. First use what is already here, such as a sweep table or a pasted check report, and ask only what is still unclear.

Ask at most 6 questions in total. Ask one at a time. The first four find out:
1. The role, and the one recurring job it does.
2. The steps of that job from start to end. If I am not sure, offer two or three example processes for me to pick from and edit.
3. What I look at for that job, and what I produce.
4. What the agent must never do, who it serves, and in what voice.
Question 5 is the plan confirmation. Question 6 is the final confirmation.

The plan (question 5). Show a table with one row per step: the step, and the lightest thing that fits it: a skill, or a step I do myself. Below the table, write: "This pack will not create MCP servers, hooks, scripts or scheduled jobs." Ask me to confirm or change the plan.

The pack (question 6). Print the whole role-pack.json in one code block. It must have exactly these six top-level keys, in this shape:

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
- Put no secret, no client name, no person's name and no absolute path in the pack. Write "${" nowhere.

Then ask: "Shall I write this to role-pack.json in the current folder?"

Writing the file:
- Write nothing until I say yes to that question.
- Never overwrite a file. If role-pack.json already exists in the current folder, do not touch it: tell me and stop.
- Write only that one new file, in the current folder. Never write inside .claude/ or ~/.claude/.
- Create no skill, no agent and no settings file. Do not install or turn on anything.

After writing, tell me two things:
- The file is mine to keep or delete. Do not commit it to a shared repo.
- The pack is a first default to improve, not a proven process.
````

## Why the prompt is written this way

It asks only what the chat does not already show, and at most 6 questions, so it stays short.

The plan table names the things the pack will not create. A v0 pack holds text only: no MCP servers, hooks, scripts or scheduled jobs.

Claude shows the whole file before it writes it, writes it only after a yes, and never replaces a file that is already there.

The rules of the file are in `SCHEMA.md`. A made-up example is in `examples/sample.role-pack.json`.
