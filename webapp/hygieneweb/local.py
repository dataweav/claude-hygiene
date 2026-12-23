"""Run the web app on this computer: python3 -m hygieneweb.local [--port 8787] [--db file.sqlite]"""
import argparse
import secrets
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .accounts import digest
from .app import MAX_BODY, App, Request
from .store import SqliteStore


def serve(app, port):
    class Handler(BaseHTTPRequestHandler):
        def _do(self):
            path, _, query = self.path.partition("?")
            n = min(int(self.headers.get("Content-Length") or 0), MAX_BODY + 1)
            cookies = {k: m.value for k, m in SimpleCookie(self.headers.get("Cookie", "")).items()}
            r = app.handle(Request(self.command, path, query, dict(self.headers), self.rfile.read(n),
                                   self.client_address[0], cookies))
            self.send_response(r.status)
            for k, v in r.headers.items():
                self.send_header(k, v)
            for c in r.cookies:
                self.send_header("Set-Cookie", c)
            self.send_header("Content-Length", str(len(r.body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(r.body)
        do_GET = do_POST = do_HEAD = _do

        def log_message(self, *a):
            pass
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--db", default=":memory:")
    a = p.parse_args()
    first = secrets.token_urlsafe(24)
    base = "http://127.0.0.1:%d" % a.port
    server = serve(App(SqliteStore(a.db), base, digest(first)), a.port)
    print("Open %s/start/%s to make the first admin account." % (base, first), flush=True)
    server.serve_forever()
