"""Mimii server for Render (or any VPS / Railway / Docker): python server.py
One process: Telegram webhook, mini-app + API, health check for UptimeRobot, and a built-in reminder scheduler."""
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from fitbot import bootstrap, config, reminders, routes, store, tg  # noqa: E402

PUBLIC = os.path.realpath(os.path.join(ROOT, "public"))


def run_bg(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    server_version = "Mimii"

    def _send(self, code, payload, ctype="application/json", head=False, extra=None):
        import json
        body = payload if isinstance(payload, (bytes, bytearray)) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store" if ctype == "application/json" else "no-cache")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _static(self, path, head):
        rel = unquote(path.lstrip("/"))
        full = os.path.realpath(os.path.join(PUBLIC, rel))
        if not (full == PUBLIC or full.startswith(PUBLIC + os.sep)):
            return self._send(403, {"error": "no"}, head=head)
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
        if not os.path.isfile(full):
            return self._send(404, {"error": "not found"}, head=head)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype, head=head)

    def _route(self, method):
        head = method == "HEAD"
        u = urlparse(self.path)
        path, q = u.path, routes.query(self.path)
        if path in ("/", "/health", "/healthz"):
            code, payload, ctype = routes.health(self.headers, q)
            return self._send(code, payload, ctype, head=head)
        if path == "/app":
            return self._send(301, b"", "text/plain", head=head, extra={"Location": "/app/"})
        if path.startswith("/app/"):
            return self._static(path, head)
        if path == "/api/webhook":
            if method == "POST":
                code, payload, ctype = routes.webhook(self.headers, self._body(), run=run_bg)
            else:
                code, payload, ctype = 200, {"ok": True, "bot": config.bot_name() + " alive"}, "application/json"
            return self._send(code, payload, ctype, head=head)
        if path == "/api/cron" and method in ("GET", "POST", "HEAD"):
            code, payload, ctype = routes.cron(self.headers, q)
            return self._send(code, payload, ctype, head=head)
        if path == "/api/setup" and method == "GET":
            code, payload, ctype = routes.setup(self.headers, q, self.headers.get("Host", ""))
            return self._send(code, payload, ctype)
        if path == "/api/app" and method == "POST":
            code, payload, ctype = routes.app(self._body())
            return self._send(code, payload, ctype)
        if path == "/api/photo" and method == "GET":
            code, payload, ctype = routes.photo(q)
            return self._send(code, payload, ctype)
        self._send(404, {"error": "not found"}, head=head)

    def do_GET(self):
        self._route("GET")

    def do_HEAD(self):
        self._route("HEAD")      # UptimeRobot can use HEAD or GET

    def do_POST(self):
        self._route("POST")

    def log_message(self, fmt, *args):
        if "/health" not in (args[0] if args else ""):
            line = re.sub(r"(key|initData)=[^&\s]+", r"\1=***", fmt % args)      # never print secrets into the logs
            sys.stderr.write("%s - %s\n" % (self.address_string(), line))


def scheduler():
    """Reminders without any external cron: runs every SCHEDULER_INTERVAL seconds while the server is awake."""
    time.sleep(15)
    while True:
        try:
            n = reminders.tick()
            if n:
                print("scheduler: sent %d reminder(s)" % n)
        except Exception as e:  # noqa
            print("scheduler error:", e)
        time.sleep(config.scheduler_interval())


def self_pinger(url):
    """Optional (SELF_PING=1): hit our own public URL every 10 min. UptimeRobot is more reliable, use both."""
    while True:
        time.sleep(600)
        try:
            urllib.request.urlopen(url + "/health", timeout=20).read()
        except Exception as e:  # noqa
            print("self ping failed:", e)


def startup():
    print("Mimii starting | bot=%s storage=%s base_url=%s" % (config.bot_name(), store.backend(), config.base_url() or "(not set)"))
    if store.backend() == "memory":
        print("WARNING: no MONGO_URI / UPSTASH_* set -> data is kept in memory and will be LOST on every restart.")
    if not config.bot_token():
        print("WARNING: BOT_TOKEN missing.")
    elif config.auto_setup() and config.base_url():
        def setup():
            try:
                print("webhook setup:", bootstrap.run(config.base_url(), force=False))
            except Exception as e:  # noqa
                print("webhook setup failed:", e)
        run_bg(setup)
    if config.scheduler_on():
        run_bg(scheduler)
    if config.self_ping() and config.base_url():
        run_bg(self_pinger, config.base_url())


if __name__ == "__main__":
    startup()
    srv = ThreadingHTTPServer(("0.0.0.0", config.port()), Handler)
    srv.daemon_threads = True
    print("listening on :%d" % config.port())
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
