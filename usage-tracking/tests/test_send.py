import json
import os
import socket
import unittest

from fake_posthog import closed_port
from helpers import Sandbox


class Send(unittest.TestCase):
    def sb(self, behaviour="ok", **kw):
        sb = Sandbox(behaviour, **kw)
        self.addCleanup(sb.close)
        return sb

    def last(self, sb):
        return json.loads(sb.read("last_send.json"))

    def test_body_and_path(self):
        sb = self.sb()
        sb.run("session_start_startup")
        self.assertEqual(len(sb.requests), 2)
        for r in sb.requests:
            self.assertEqual((r["method"], r["path"]), ("POST", "/i/v0/e/"))
            self.assertEqual(r["headers"]["Content-Type"], "application/json")
            self.assertEqual(set(r["body"]), {"api_key", "event", "distinct_id", "timestamp", "properties"})
        self.assertEqual([r["body"]["event"] for r in sb.requests], ["session_started", "skills_loaded"])
        last = self.last(sb)
        self.assertTrue(last["ok"])
        self.assertEqual(set(last), {"ts", "ok", "status"})

    def test_server_error(self):
        sb = self.sb("error")
        sb.run("pretool_skill")
        last = self.last(sb)
        self.assertEqual((last["ok"], last["status"]), (False, 500))

    def test_hanging_server(self):
        sb = self.sb("hang")
        rc, out, err, _ = sb.run("pretool_skill")
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertFalse(self.last(sb)["ok"])

    def test_closed_port_and_localhost(self):
        for host in ("http://127.0.0.1:%d" % closed_port(), "http://localhost:%d" % closed_port()):
            sb = self.sb(server=False)
            sb.run("pretool_skill", USAGE_POSTHOG_HOST=host)
            last = self.last(sb)
            self.assertFalse(last["ok"])
            self.assertIn("error_class", last)

    def test_refused_hosts(self):
        listener = socket.socket()
        try:
            listener.bind(("127.0.0.2", 0))
        except OSError:
            listener = None
        sb = self.sb()
        hosts = ["http://example.invalid", "ftp://127.0.0.1"]
        if listener:
            listener.listen(5)
            listener.settimeout(1)
            hosts.append("http://127.0.0.2:%d" % listener.getsockname()[1])
        for host in hosts:
            rc, out, err, _ = sb.run("pretool_skill", USAGE_POSTHOG_HOST=host)
            last = self.last(sb)
            self.assertEqual((last["ok"], last["error_class"]), (False, "refused_host"), host)
        self.assertEqual(sb.requests, [])
        if listener:
            with self.assertRaises(socket.timeout):
                listener.accept()
            listener.close()

    def test_detached_hang(self):
        sb = self.sb("hang")
        rc, out, err, elapsed = sb.run("pretool_skill", USAGE_SYNC=None)
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertLess(elapsed, 1.0)
        self.assertTrue(sb.wait_for(lambda: sb.read("last_send.json"), timeout=7))
        self.assertFalse(self.last(sb)["ok"])

    def test_detached_ok(self):
        sb = self.sb()
        rc, out, err, elapsed = sb.run("pretool_skill", USAGE_SYNC=None)
        self.assertLess(elapsed, 1.0)
        self.assertTrue(sb.wait_for(lambda: sb.requests, timeout=3))
        self.assertEqual(sb.bodies()[0]["event"], "skill_used")

    def test_debug_log(self):
        sb = self.sb()
        sb.run("pretool_skill")
        self.assertIsNone(sb.read("debug.log"))
        sb.run("pretool_skill", USAGE_DEBUG="1")
        self.assertIn("skill_used", sb.read("debug.log"))

    def test_dry_run_file_mode(self):
        sb = self.sb()
        sb.run("pretool_skill", USAGE_DRY_RUN="1")
        self.assertEqual(oct(os.stat(sb.dry_file()).st_mode & 0o777), "0o600")


if __name__ == "__main__":
    unittest.main()
