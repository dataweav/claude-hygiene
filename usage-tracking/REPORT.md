# Weekly usage report (for the manager)

This turns the usage events in PostHog into one short page: what to do this week, who used which skill, and a
skills table. It shows names and counts only.

**Status.** The report script was tested with sample files and a stubbed fetch. **It has not been tried against a
live PostHog project, and not against Anthropic's Analytics API.** Treat the first real run as a trial and compare
it with what you see in PostHog.

## 1. Get the events (pick one)

**A. A file.** In PostHog, export events as JSON, or run a query in the SQL editor and save the result as JSON.
The plugin's own dry-run file (`events.jsonl`) also works. Then:

```
python3 usage-tracking/report.py --events events.json
```

**B. Straight from PostHog.** Make a personal API key in PostHog (Settings, Personal API keys) that can read
queries. Keep it out of files and chat.

```
export POSTHOG_PERSONAL_API_KEY=...        # your key
python3 usage-tracking/report.py --posthog --project-id 12345 --team platform
```

`--host` defaults to `https://us.posthog.com` (use `https://eu.posthog.com` for EU). The script only accepts
`https://` addresses, or `http://` for `localhost`, `127.0.0.1` and `::1` (for testing). Anything else is refused
before a request is made. The script sends one
query to `/api/projects/<id>/query/` and never prints the key. **Not tried against a live project.** If it
fails, use way A.

Anyone can send events to a public PostHog project key, so the script treats names as untrusted. It drops any event
whose skill name, person id or team has odd characters (skills and teams: letters, digits and `_ . : @ / -`, up to
100; person ids: letters, digits and `_ . + @ -`, up to 200). An origin that is not one of the four known values
counts as `unknown`. Dropped events are counted in the "could not be read" note at the end of the report. In CSV
output, a cell that starts with `=`, `+`, `-` or `@` gets a `'` in front so a spreadsheet will not run it.

Options: `--days N` (default 7), `--team NAME`, `--format md|csv` (default md), `--out FILE`.
"Active" means a person with any event in the window.

## 2. The accept-rate file (optional)

For the "accepts almost everything" flag you need numbers from Anthropic's Claude Code Analytics API. You need an
Admin API key (an organization admin makes it in the Claude Console). The endpoint gives one day per call:

```
curl "https://api.anthropic.com/v1/organizations/usage_report/claude_code?starting_at=2026-12-10&limit=1000" \
  --header "anthropic-version: 2023-06-01" \
  --header "x-api-key: $ANTHROPIC_ADMIN_KEY"
```

Do this for each day of the week and put all the records into one JSON file: a list, or `{"data": [...]}`.
Several records per person per day are fine; the script adds them up. Then add
`--accept-rates accept.json`. Options: `--accept-threshold` (default 0.98) and `--accept-min` (default 20 decisions).

**The accept-rate flag needs the default email identity.** The accept-rate file is keyed by email. If the plugin
was installed with `--identity hashed_email`, the events do not hold emails and the two cannot be matched. With
`--team`, the report then adds a note saying the flag could not be worked out.

The field names (`actor.email_address`, `tool_actions.edit_tool.accepted` and so on) come from Anthropic's docs and
**were not checked against a live answer**. The script skips records it cannot read (for example API-key actors with
no email) and says how many. This script does not call the Anthropic API itself; it only reads the file.

## 3. What each flag means

| Flag | Meaning | What to do |
| :- | :- | :- |
| Shared skill, one user | A company skill that only one person used, while at least 2 people were active. A third-party skill counts only when at least 2 people have it loaded. | Company: ask that person to show it to the team, or move it to their personal skills. Third party: ask whether the others who have it installed know what it does, or remove it. |
| Loaded, never used | A company skill loaded for 2 or more people, used by nobody in the window. | Ask if the team needs it. If not, remove it. |
| Personal skill worth sharing | One person used their own skill 5 or more times. | Ask if it should become a company skill. |
| Accepts almost everything | Accept rate at or above 98% over at least 20 decisions. | Ask them to read the changes before accepting. Auto-accept modes also give this number, so ask first. It is a prompt for a talk, not a verdict. |

At most 5 actions are shown, mixed across the kinds, with the accept-rate flags first. "Loaded" counts come from all of each
person's `skills_loaded` events in the last 30 days (each event lists the project skills of one repo, so they are added together).

Origin labels: `personal` = the person's own skills, `company` = shared in the repo or from a marketplace listed with
`--company-marketplace` at install, `third_party` = any other plugin, `unknown` = not found. Events from before
version 0.2.0 have no label and show as `unknown`.

## 4. Three queries for PostHog's SQL editor

**Not tried against a live project.** If a column comes back empty, check the property names in PostHog first.

Who used which skill, last 7 days:

```sql
SELECT distinct_id AS person, properties.skill AS skill, count() AS uses
FROM events
WHERE event = 'skill_used' AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY person, skill
ORDER BY person, uses DESC
```

Shared skills with one user:

```sql
SELECT properties.skill AS skill, properties.skill_origin AS origin,
       count(DISTINCT distinct_id) AS people, count() AS uses, min(distinct_id) AS the_one_person
FROM events
WHERE event = 'skill_used' AND timestamp >= now() - INTERVAL 7 DAY
  AND properties.skill_origin IN ('company', 'third_party')
GROUP BY skill, origin
HAVING people = 1
ORDER BY uses DESC
```

Skill counts by origin:

```sql
SELECT properties.skill_origin AS origin, count() AS uses,
       count(DISTINCT properties.skill) AS skills, count(DISTINCT distinct_id) AS people
FROM events
WHERE event = 'skill_used' AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY origin
ORDER BY uses DESC
```

The second query does not check that at least 2 people were active, or that a third-party skill is loaded for at
least 2 people. The report does.
