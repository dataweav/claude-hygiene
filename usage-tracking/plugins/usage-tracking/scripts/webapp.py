"""Sender for the team web app: one POST with a bearer token, and an outbox for what could not be sent.
Python 3.8+, stdlib only. The server takes identity from the token, so no email is sent."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import send

MAX_OUTBOX_BYTES = 1024 * 1024
CHUNK = 100


def _outbox(udir):
    return os.path.join(udir, "outbox.jsonl")


def _take_outbox(udir):
    """Read and clear the outbox. The rename makes sure two processes never send the same lines."""
    src, mine = _outbox(udir), "%s.%s" % (_outbox(udir), uuid.uuid4().hex[:8])
    out = []
    try:
        os.rename(src, mine)
    except OSError:
        return out
    try:
        with open(mine, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict) and item.get("kind") in ("events", "hygiene"):
                    out.append(item)
    finally:
        os.remove(mine)
    return out


def _keep(udir, items):
    if not items:
        return
    path = _outbox(udir)
    if os.path.exists(path) and os.path.getsize(path) > MAX_OUTBOX_BYTES:
        return  # a machine that has been offline for long: keep the oldest, drop the newest
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a") as f:
        for i in items:
            f.write(json.dumps(i, separators=(",", ":")) + "\n")


def local_day(ts):
    """The person's own calendar day for a UTC timestamp, so that the daily numbers match their day."""
    try:
        import common
        return time.strftime("%Y-%m-%d", time.localtime(common.ts_ms(ts) / 1000.0))
    except Exception:
        return ""


def _item(event):
    props = {k: v for k, v in event["properties"].items() if not k.startswith("$")}
    return {"kind": "events", "data": {"event": event["event"], "timestamp": event["timestamp"],
                                       "day": local_day(event["timestamp"]), "properties": props}}


def post(host, path, body, token="", timeout=6):
    """Returns (status, parsed JSON or {}). Raises on a network error. Never follows a redirect with the token."""
    if not send.host_allowed(host):
        raise ValueError("refused host")

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None

    handlers = [NoRedirect()]
    if urllib.parse.urlparse(host).hostname in send.LOOPBACK:
        handlers.append(urllib.request.ProxyHandler({}))
    headers = {"Content-Type": "application/json", "User-Agent": "claude-hygiene"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(host.rstrip("/") + path, data=json.dumps(body).encode("utf-8"),
                                 headers=headers, method="POST")
    try:
        with urllib.request.build_opener(*handlers).open(req, timeout=timeout) as r:
            status, raw = r.status, r.read(1024 * 1024)
    except urllib.error.HTTPError as ex:
        status, raw = ex.code, ex.read(65536)
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        data = {}
    return status, data if isinstance(data, dict) else {}


def deliver(udir, host, token, items, timeout=6):
    """Send the outbox and then these items. What could not be sent goes back to the outbox. Returns the result."""
    items = _take_outbox(udir) + list(items)
    result = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "ok": True, "status": 200}
    for i in range(0, len(items), CHUNK):
        part = items[i:i + CHUNK]
        body = {"events": [x["data"] for x in part if x["kind"] == "events"],
                "hygiene": [x["data"] for x in part if x["kind"] == "hygiene"]}
        try:
            status, _ = post(host, "/api/v1/ingest", body, token, timeout)
        except Exception as ex:
            result = {"ts": result["ts"], "ok": False, "error_class": type(ex).__name__}
            _keep(udir, items[i:])
            break
        if status != 200:
            result = {"ts": result["ts"], "ok": False, "status": status}
            if status == 429 or status >= 500 or status == 401:
                _keep(udir, items[i:])
                break
            # any other 4xx: the server will never take this part, so do not keep it
    return result


def send_items(ctx, items, timeout=6):
    result = deliver(ctx["user_dir"], ctx["host"], ctx["key"], items, timeout)
    send._write_json(os.path.join(ctx["user_dir"], "last_send.json"), result)
    return result


def send_events(payload):
    send_items(payload, [_item(e) for e in payload["events"]])
