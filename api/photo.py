from http.server import BaseHTTPRequestHandler

from _boot import reply


class handler(BaseHTTPRequestHandler):
    """GET /api/photo?i=<photo index>&initData=...  -> the user's own progress photo."""

    def do_GET(self):
        from fitbot import routes
        code, payload, ctype = routes.photo(routes.query(self.path))
        reply(self, code, payload, ctype)

    def log_message(self, *a):
        pass
