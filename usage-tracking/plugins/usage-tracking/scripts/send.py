"""Detached sender: POST events to PostHog, or append them to a JSONL file. Always exits 0."""
import json
import os
import signal
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

MAX_LOG_BYTES = 5 * 1024 * 1024
LOOPBACK = ("127.0.0.1", "localhost")


def _write_json(path, obj):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(obj, f)
    except Exception:
        pass


def host_allowed(host):
    try:
        u = urllib.parse.urlparse(host)
        return u.scheme == "https" or (u.scheme == "http" and u.hostname in LOOPBACK)
    except Exception:
        return False


def append_events(path, events, max_bytes=MAX_LOG_BYTES):
    """Append events as JSON lines (mode 0600). Past max_bytes the file moves to <path>.1 first."""
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > max_bytes:
            os.replace(path, path + ".1")
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a") as f:
            for e in events:
                f.write(json.dumps(e, separators=(",", ":")) + "\n")
    except Exception:
        pass


def _dry_run(payload):
    append_events(payload["dry_run_file"], payload["events"])


def _post(url, body, loopback):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    if loopback:  # never route loopback traffic through a proxy
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        resp = opener.open(req, timeout=3)
    else:
        resp = urllib.request.urlopen(req, timeout=3)
    with resp:
        return resp.status


def _debug(payload, line):
    if payload.get("debug"):
        try:
            with open(os.path.join(payload["data_dir"], "debug.log"), "a") as f:
                f.write(line + "\n")
        except Exception:
            pass


def send_payload(payload):
    if "job" in payload:  # SessionEnd: the child does tags, identity, session_ended and the summary
        import summary
        return summary.run_job(payload)
    if payload.get("mode") == "dry_run":
        return _dry_run(payload)
    if payload.get("mode") != "send":
        return
    if payload.get("dest") == "webapp":
        import webapp
        return webapp.send_events(payload)
    last = os.path.join(payload["data_dir"], "last_send.json")
    host = payload.get("host", "")
    result = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "ok": False,
              "error_class": "refused_host"}
    if host_allowed(host):
        url = host.rstrip("/") + payload.get("capture_path", "/i/v0/e/")
        loop = urllib.parse.urlparse(host).hostname in LOOPBACK
        result = {"ts": result["ts"], "ok": True, "status": 200}
        for e in payload["events"]:
            body = dict(e)
            body["api_key"] = payload["key"]
            try:
                status = _post(url, body, loop)
                _debug(payload, "%s %s ok status=%s" % (result["ts"], e.get("event"), status))
            except urllib.error.HTTPError as ex:
                result = {"ts": result["ts"], "ok": False, "status": ex.code}
                _debug(payload, "%s %s http_error status=%s" % (result["ts"], e.get("event"), ex.code))
            except Exception as ex:
                result = {"ts": result["ts"], "ok": False, "error_class": type(ex).__name__}
                _debug(payload, "%s %s error=%s" % (result["ts"], e.get("event"), type(ex).__name__))
                break
    else:
        _debug(payload, "%s refused host" % result["ts"])
    _write_json(last, result)


def main():
    try:
        signal.signal(signal.SIGALRM, lambda *a: os._exit(0))
        signal.alarm(5)
        payload = json.loads(sys.stdin.read())
        if "job" in payload or payload.get("dest") == "webapp":
            signal.alarm(30)  # reads a transcript, or sends the outbox too
        send_payload(payload)
    except BaseException:
        pass
    os._exit(0)


if __name__ == "__main__":
    main()
