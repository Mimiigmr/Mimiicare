from http.server import BaseHTTPRequestHandler

from _boot import reply


class handler(BaseHTTPRequestHandler):
    """Open https://YOUR-APP.vercel.app/api/setup?key=CRON_SECRET once after deploying."""

    def do_GET(self):
        from fitbot import routes
        host = self.headers.get("x-forwarded-host") or self.headers.get("host") or ""
        code, payload, ctype = routes.setup(self.headers, routes.query(self.path), host)
        reply(self, code, payload, ctype)

    def log_message(self, *a):
        pass
