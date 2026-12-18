---
title: Lessons from building Claude Code: How we use skills
url: https://claude.dev/blog/lessons-from-building-claude-code-how-we-use-skills/
author: Thariq Shihipar
published: 2026-06-03
fetched: 2026-12-18 (WebFetch summary, not full text)
---
## Summary
An internal-style guide to building and scaling many Claude Code skills, sorted into nine skill types (library reference, product verification, data fetching, business automation, scaffolding, code review, CI/CD, runbooks, infrastructure). It gives practical tips such as a gotchas section, progressive disclosure through files, descriptions written as triggers, and on-demand hooks. It also covers distributing skills via repos or plugin marketplaces, composing skills, and measuring usage with a PreToolUse hook. The author says the practices are still evolving and that good skills usually start small and grow as edge cases appear.

## Key points
- A skill folder can hold `SKILL.md`, `references/api.md` (detailed signatures and examples) and `assets/` (output templates).
- Store setup in `config.json` in the skill directory; if missing, the agent asks the user, using AskUserQuestion for multiple-choice.
- Write the `description` field as a trigger condition, e.g. "Trigger on 'babysit', 'watch CI'", not as a summary.
- For persistent data use `${CLAUDE_PLUGIN_DATA}`; the standup example logs to `~/.claude/standups.log`.
- On-demand hooks: `/careful` (PreToolUse on Bash, blocks `rm -rf`, `DROP TABLE`, force-push, `kubectl delete`) and `/freeze` (blocks Edit/Write outside a chosen directory).
- Check skills into `./.claude/skills` for small teams; use a plugin marketplace for larger sets.
- Log skill usage with a PreToolUse hook to find popular and undertriggered skills.
- Reference docs named: code.claude.com/docs/en/skills and code.claude.com/docs/en/plugin-marketplaces.

## Relevant to us
### Hygiene checks
- Check each skill has a `description` that states when to trigger, and that its folder layout matches the references/assets pattern.
- Check for a gotchas section in each SKILL.md.
- Check whether risky-command hooks (rm -rf, force-push, kubectl delete) are configured in settings.json.

### Usage tracking
- Log skill invocations via a PreToolUse hook and compare popular vs. undertriggered skills.
- Track which skills trigger on the wrong prompts.

### Agent building
- Start skills small and add gotchas as edge cases appear.
- Use progressive disclosure through reference files rather than one large SKILL.md.
