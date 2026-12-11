from http.server import BaseHTTPRequestHandler

from _boot import reply


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        from fitbot import routes
        n = int(self.headers.get("Content-Length") or 0)
        code, payload, ctype = routes.webhook(self.headers, self.rfile.read(n) if n else b"")
        reply(self, code, payload, ctype)

    def do_GET(self):
        from fitbot import config
        reply(self, 200, {"ok": True, "bot": config.bot_name() + " alive"})

    def log_message(self, *a):
        pass
