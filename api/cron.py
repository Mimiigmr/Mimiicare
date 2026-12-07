from http.server import BaseHTTPRequestHandler

from _boot import reply


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        from fitbot import routes
        code, payload, ctype = routes.cron(self.headers, routes.query(self.path))
        reply(self, code, payload, ctype)

    do_POST = do_GET

    def log_message(self, *a):
        pass
