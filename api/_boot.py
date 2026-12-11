"""Shared helpers for the Vercel functions (underscore = not exposed as a route)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def reply(h, code, obj, ctype="application/json"):
    body = obj if isinstance(obj, (bytes, bytearray)) else (json.dumps(obj) if ctype == "application/json" else str(obj)).encode()
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    h.wfile.write(body)


def read_json(h):
    n = int(h.headers.get("Content-Length") or 0)
    raw = h.rfile.read(n) if n else b"{}"
    return json.loads(raw.decode() or "{}")


def query(h):
    from urllib.parse import urlparse, parse_qs
    return {k: v[0] for k, v in parse_qs(urlparse(h.path).query).items()}


def authed(h):
    """Cron/setup auth: Authorization: Bearer <CRON_SECRET> or ?key=<CRON_SECRET>."""
    from fitbot import config
    secret = config.cron_secret()
    if not secret:
        return False
    if h.headers.get("Authorization", "") == "Bearer " + secret:
        return True
    return query(h).get("key") == secret
