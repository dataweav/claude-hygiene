# role-pack.json, schema version 1

A role pack is one JSON file. It describes one role: its one job, the steps of that job, the skills that help with those steps, and how the agent may act. The interview prompt drafts it. A tool that turns a pack into an agent must refuse a pack that breaks these rules.

The file is JSON so that tools with no YAML reader can check it.

## The six top-level keys

A pack has exactly these six top-level keys, and no other.

| Key | What it holds |
|---|---|
| `schema_version` | The version of these rules |
| `role` | Who the agent is: its id, title, one job, what it never does, voice and audience |
| `process` | The steps of the job, and where the steps came from |
| `skills` | The skills that the steps use |
| `agent` | How the agent wakes, what it may do, and what it reads |
| `always_on` | Scheduled work. Kept for later, empty in v0 |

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

## The rules

| Key | Rule | Why |
|---|---|---|
| `schema_version` | the integer `1`. Anything else is refused | So a tool knows which rules apply |
| `role.id` | `^[a-z][a-z0-9-]{1,30}$`, not `default`. The bot is named `<id>-agent` | It becomes a folder and agent name |
| `role.title`, `role.voice`, `role.audience` | one line each, at most 120 characters | They are short fields in the agent's instructions |
| `role.one_job` | one sentence, at most 200 characters, no `"` and no `\` | It is used twice: in the instructions and in a description that must be quote-safe |
| `role.anti_jobs` | 1 to 5 lines, each starts with `Never`, no `"` and no `\` (the first one also goes into `description`) | The limits of the agent, said plainly |
| `process.source` | `interview`, `sweep`, `library` or `hand` | Where the steps came from |
| `process.attribution` | text. Must not be empty when `source` is `library` | Some process libraries require credit |
| `process.steps` | 3 to 9 items: `n`, `name`, `does`, `input`, `output`, `skill`. `skill` is a name from `skills`, or `null` for a step the person does | One page, each step tied to a skill or to the person |
| `skills` | 1 to 5 items: `name`, `description`, `steps`, `output`, `side_effects`, `evals` | A small starter set |
| `skills[].name` | `^[a-z][a-z0-9-]{1,63}$` | At most 64 characters |
| `skills[].description` | at most 1024 characters, starts with `Use when ` or `Use for ` | The limit of the skill format, and it says when to use the skill |
| `skills[].side_effects` | must be `false` in v0 | A v0 skill reads and advises only |
| `skills[].evals` | `should_trigger` (2 or more) and `should_not_trigger` (1 or more), 3 to 5 in total | A few checks that the skill wakes when it should, and only then |
| `agent` | exactly `wake`, `tools` and `env_requires`. `wake` is `"on demand"` and `tools` is `"read-and-advise"`. No other value is accepted in v0 | No terminal, keys, MCP servers, scripts or network in v0 |
| `agent.env_requires` | 0 to 5 items, each exactly `source`, `steps` and `access`. `source` is a plain name, one line, at most 60 characters, with no address, link or path. `steps` is a list of 1 or more step numbers that exist in `process.steps`. `access` is `read` or `paste` | It records what each step reads and whether the agent should read it itself later or the person pastes it in. It connects nothing: a tool that builds the agent must ask before it connects any source |
| `always_on` | must be `null` in v0 | Scheduled work is a later layer. Nothing is switched on |
| every string | no absolute machine path, no secret-shaped text, no `${`, no control character | A pack can be shared and rendered, so it must hold nothing private or executable |

## What a pack never holds

No secret, no client name, no person's name, no absolute path. A pack describes how one person works, so keep your own pack out of shared repos.
