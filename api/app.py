from http.server import BaseHTTPRequestHandler

from _boot import reply


class handler(BaseHTTPRequestHandler):
    """Mini-app API. Body: {initData, action?, ...}. Returns the user's state."""

    def do_POST(self):
        from fitbot import routes
        n = int(self.headers.get("Content-Length") or 0)
        code, payload, ctype = routes.app(self.rfile.read(n) if n else b"")
        reply(self, code, payload, ctype)

    def log_message(self, *a):
        pass
