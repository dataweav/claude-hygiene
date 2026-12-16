---
name: usage-tracking
description: Show or change usage tracking for this machine (status, on, off).
disable-model-invocation: true
---

Run this command with the argument the user gave (`status`, `on` or `off`; use `status` if none) and show
its output. Do nothing else.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/usagectl.py" <status|on|off>
```
