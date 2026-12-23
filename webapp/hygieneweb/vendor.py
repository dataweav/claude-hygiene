"""The two code bases the web app shares with the machines: the checks and the event schema.

In the repository they are read from where they live. In the deployed bundle deploy.py puts copies in shared/."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
SHARED = os.path.join(WEBAPP, "shared")
REPO = os.path.dirname(WEBAPP)
SCRIPTS = os.path.join(REPO, "usage-tracking", "plugins", "usage-tracking", "scripts")
HOOKS = os.path.join(REPO, "usage-tracking", "plugins", "usage-tracking", "hooks", "hooks.json")
CLIENT = os.path.join(WEBAPP, "client")

if os.path.isdir(SHARED):
    sys.path.insert(0, SHARED)
else:
    sys.path[:0] = [REPO, SCRIPTS]

import common  # noqa: E402,F401
import hygiene_check as checks  # noqa: E402,F401
import summary_schema as schema  # noqa: E402,F401

ROLEPACK = os.path.join(SHARED if os.path.isdir(SHARED) else REPO, "rolepack")
CHECK_COUNT = len(checks.CHECKS)


def check_info(n):
    title, short, source, _ = checks.CHECKS[n - 1]
    return {"n": n, "title": title, "short": short, "area": checks.check_area(n), "source": source,
            "fix": checks.fix_prompt(n)}


def prompt(name):
    """The one prompt in a rolepack file, so that the guides never hold a second copy of it."""
    with open(os.path.join(ROLEPACK, name), encoding="utf-8") as f:
        return re.search(r"^(`{3,})text\n(.*?)^\1$", f.read(), re.M | re.S).group(2).rstrip()
