"""Shared base for the tests: a made-up home and project in a temporary folder."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import hygiene_check as hc  # noqa: E402


class SetupCase(unittest.TestCase):
    """Builds <tmp>/home and <tmp>/work/proj. No test reads the real home folder."""

    def setUp(self):
        # The check walks up from the project folder, so the temporary folder
        # must not sit under a real home that has its own instruction files.
        base = "/tmp" if os.path.isdir("/tmp") else None
        tmp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        self.work = self.root / "work"
        self.project = self.work / "proj"
        self.home.mkdir()
        self.project.mkdir(parents=True)

    def write(self, path, text="Some instructions.\n"):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def lines(self, count):
        return "".join("line %d\n" % n for n in range(count))

    def found(self, *folders):
        return hc.discover(self.home, list(folders) or [self.project])

    def status(self, path, setup=None):
        """Load status of one instructions file, or None when it was not reported."""
        setup = setup or self.found()
        for project in setup["projects"]:
            for entry in project["instructions"]:
                if entry["path"] == str(path):
                    return entry["status"]
        for entry in setup["user"]["instructions"]:
            if entry["path"] == str(path):
                return entry["status"]
        return None

    def results(self, *folders):
        return hc.run_checks(self.found(*folders))

    def check(self, number, *folders):
        return self.results(*folders)[number - 1]
