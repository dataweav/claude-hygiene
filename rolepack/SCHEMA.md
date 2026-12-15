# role-pack.json, schema version 2

A role pack is one JSON file. It describes one role: its one job, the steps of that job, the skills that help with those steps, and how the agent may act. The interview prompt drafts it. A tool that turns a pack into an agent must refuse a pack that breaks these rules.

The file is JSON so that tools with no YAML reader can check it.

Schema 2 adds routines: work the agent can run on its own on a schedule, in `always_on`. A schema 1 pack is still valid. It is a schema 2 pack with `always_on` set to `null`, so a tool reads both.

## The six top-level keys

A pack has exactly these six top-level keys, and no other.

| Key | What it holds |
|---|---|
| `schema_version` | The version of these rules |
| `role` | Who the agent is: its id, title, one job, what it never does, voice and audience |
| `process` | The steps of the job, and where the steps came from |
| `skills` | The skills that the steps use |
| `agent` | How the agent wakes, what it may do, and what it reads |
| `always_on` | Routines: work the agent runs on its own on a schedule, or `null` |

## The shape

```json
{
  "schema_version": 1,
  "role":    {"id": "<id>", "title": "...", "one_job": "...", "anti_jobs": ["Never ..."], "voice": "...", "audience": "..."},
  "process": {"source": "hand", "attribution": "",
              "steps": [{"n": 1, "name": "...", "does": "...", "input": "...", "output": "...", "skill": "<skill name or null>"}]},
  "skills":  [{"name": "<skill name>", "description": "Use when ...", "steps": ["..."], "output": "...", "side_effects": false,
               "evals": {"should_trigger": ["...", "..."], "should_not_trigger": ["..."]}}],
  "agent":   {"wake": "on demand", "tools": "read-and-advise", "env_requires": [{"source": "...", "steps": [1], "access": "paste"}]},
  "always_on": null
}
```

A pack with a routine has `"wake": "on demand and scheduled"` and an `always_on` like this:

```json
{"routines": [
  {"name": "daily-standup", "kind": "fixed-time", "days": ["mon", "tue", "wed", "thu", "fri"], "times": ["08:00"], "every_minutes": null,
   "hours": null, "timezone": "America/Toronto", "steps": [1, 2, 3, 4], "prepare": "Task tracker sync", "check": null,
   "report_to": "inbox"},
  {"name": "new-meeting-summary", "kind": "check-then-act", "days": ["mon", "tue", "wed", "thu", "fri"], "times": [], "every_minutes": 15,
   "hours": {"from": "07:00", "to": "19:00"}, "timezone": "America/Toronto", "steps": [1, 2], "prepare": null,
   "check": "New meetings", "report_to": "inbox"}
]}
```

## The rules

| Key | Rule | Why |
|---|---|---|
| `schema_version` | the integer `2`, or `1` for an older pack. A schema 1 pack must have `always_on` set to `null`. Anything else is refused | So a tool knows which rules apply |
| `role.id` | `^[a-z][a-z0-9-]{1,30}$`, not `default`. The bot is named `<id>-agent` | It becomes a folder and agent name |
| `role.title`, `role.voice`, `role.audience` | one line each, at most 120 characters. `role.title` does not end in `assistant` | They are short fields in the agent's instructions. The build adds the word assistant after the title |
| `role.one_job` | one sentence, at most 200 characters, no `"` and no `\` | It is used twice: in the instructions and in a description that must be quote-safe |
| `role.anti_jobs` | 1 to 5 lines, each starts with `Never`, no `"` and no `\` (the first one also goes into `description`) | The limits of the agent, said plainly |
| `process.source` | `interview`, `sweep`, `library` or `hand` | Where the steps came from |
| `process.attribution` | text. Must not be empty when `source` is `library` | Some process libraries require credit |
| `process.steps` | 3 to 9 items: `n`, `name`, `does`, `input`, `output`, `skill`. `skill` is a name from `skills`, or `null` for a step the person does | One page, each step tied to a skill or to the person |
| `skills` | 1 to 5 items: `name`, `description`, `steps`, `output`, `side_effects`, `evals` | A small starter set. A skill's body is only its steps, so each step is a full sentence of procedure; a tool warns on a step under five words |
| `skills[].name` | `^[a-z][a-z0-9-]{1,63}$` | At most 64 characters |
| `skills[].description` | at most 1024 characters, starts with `Use when ` or `Use for ` | The limit of the skill format, and it says when to use the skill |
| `skills[].side_effects` | must be `false` in v0 | A v0 skill reads and advises only |
| `skills[].evals` | `should_trigger` (2 or more) and `should_not_trigger` (1 or more), 3 to 5 in total | A few checks that the skill wakes when it should, and only then |
| `agent` | exactly `wake`, `tools` and `env_requires`. `wake` is `"on demand"` when `always_on` is `null`, and `"on demand and scheduled"` when it is not. `tools` is `"read-and-advise"`. No other value is accepted | No terminal, keys, MCP servers, scripts or network in the agent itself |
| `agent.env_requires` | 0 to 5 items, each exactly `source`, `steps` and `access`. `source` is a plain name, one line, at most 60 characters, with no address, link or path. `steps` is a list of 1 or more step numbers that exist in `process.steps`. `access` is `read` or `paste` | It records what each step reads and whether the agent should read it itself later or the person pastes it in. It connects nothing: a tool that builds the agent must ask before it connects any source |
| `always_on` | `null`, or exactly `routines`: a list of 1 to 3 routines | Most roles need none. A routine is only a plan: a tool that builds the agent creates it switched off |
| `routines[]` | exactly `name`, `kind`, `days`, `times`, `every_minutes`, `hours`, `timezone`, `steps`, `prepare`, `check` and `report_to` | Every key is always there, so a tool never guesses |
| `routines[].name` | `^[a-z][a-z0-9-]{1,40}$`, unique in the pack | It becomes the name of the scheduled job |
| `routines[].kind` | `fixed-time` (run at set times) or `check-then-act` (look often for something new, and run only when there is) | A frequent run of the model costs too much, so a frequent routine starts with a cheap check that uses no model |
| `routines[].days` | 1 to 7 day names from `mon`, `tue`, `wed`, `thu`, `fri`, `sat`, `sun`, each once, in week order | Weekdays, one day a week, or every day |
| `routines[].times` | `fixed-time`: 1 to 4 times, `HH:MM`, from `01:00` to `23:59`, no time twice. `check-then-act`: an empty list | Before 01:00 the preparation would fall on the day before |
| `routines[].every_minutes` | `check-then-act`: `15`, `30` or `60`. `fixed-time`: `null` | Not more often than every 15 minutes |
| `routines[].hours` | `check-then-act`: exactly `from` and `to`, whole hours (`HH:00`), `from` before `to`. `fixed-time`: `null` | The check runs only in working hours |
| `routines[].timezone` | an IANA time zone name, such as `America/Toronto` | Each machine may sit in another zone |
| `routines[].steps` | 1 or more step numbers that exist in `process.steps`, in order, each a step that a skill does (not `null`) | A routine has no person to do a step |
| `routines[].prepare` | `fixed-time`: a plain name, one line, at most 60 characters, or `null`. `check-then-act`: `null` | Something that refreshes local data with no model before the run, such as a task tracker sync. It connects nothing: the person who builds the agent writes it |
| `routines[].check` | `check-then-act`: a plain name, one line, at most 60 characters. `fixed-time`: `null` | What the cheap check looks for, such as new meetings. The person who builds the agent writes it |
| `routines[].report_to` | `inbox` | The result goes to the person's own inbox. Posting it anywhere else would be a send, which the agent never does |

Every routine only reads and reports. It saves nothing, sends nothing, and stays quiet when nothing is new. It arrives switched off, and the person turns it on for one machine.
| every string | no absolute machine path, no secret-shaped text, no `${`, no control character | A pack can be shared and rendered, so it must hold nothing private or executable |

## What a pack never holds

No secret, no client name, no person's name, no absolute path. A pack describes how one person works, so keep your own pack out of shared repos.
