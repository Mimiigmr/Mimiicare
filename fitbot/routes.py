"""HTTP logic shared by the Vercel functions (api/*.py) and the Render server (server.py).
Every function returns (status_code, payload, content_type); payload is a dict (JSON) or bytes."""
import json
from urllib.parse import urlparse, parse_qs

from . import config


def query(path):
    return {k: v[0] for k, v in parse_qs(urlparse(path).query).items()}


def authed(headers, q):
    """Cron/setup auth: 'Authorization: Bearer <CRON_SECRET>' or ?key=<CRON_SECRET>."""
    secret = config.cron_secret()
    if not secret:
        return False
    return headers.get("Authorization", "") == "Bearer " + secret or q.get("key") == secret


def health():
    from . import llm, store
    return 200, {"ok": True, "bot": config.bot_name(), "storage": store.backend(), "ai": llm.enabled()}, "application/json"


def webhook(headers, body, run=None):
    """run: optional callable(fn, *args) to process the update in the background (server mode)."""
    secret = config.webhook_secret()
    if secret and headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
        return 403, {"ok": False}, "application/json"
    try:
        upd = json.loads((body or b"{}").decode() or "{}")
    except Exception:
        return 400, {"ok": False}, "application/json"
    from . import bot
    (run or (lambda fn, *a: fn(*a)))(bot.handle_update, upd)   # errors are swallowed inside; Telegram always gets 200
    return 200, {"ok": True}, "application/json"


def cron(headers, q):
    if not authed(headers, q):
        return 403, {"ok": False, "error": "set CRON_SECRET and pass ?key= or Bearer"}, "application/json"
    from . import reminders
    return 200, {"ok": True, "sent": reminders.tick()}, "application/json"


def setup(headers, q, host):
    if not authed(headers, q):
        return 403, {"ok": False, "error": "wrong key"}, "application/json"
    from . import bootstrap
    base = config.base_url() or ("https://" + host)
    return 200, bootstrap.run(base, force=True), "application/json"


def app(body):
    from . import store, webapi
    try:
        data = json.loads((body or b"{}").decode() or "{}")
    except Exception:
        return 400, {"error": "bad json"}, "application/json"
    user = webapi.verify_init_data(data.get("initData", ""))
    if not user:
        return 401, {"error": "open this from Telegram"}, "application/json"
    if config.allowed_ids() and user["id"] not in config.allowed_ids():
        return 403, {"error": "private"}, "application/json"
    with store.user_lock(user["id"]):
        u = store.load_user(user["id"], user.get("first_name", ""))
        if not u["profile"].get("plan"):
            return 200, {"needs_setup": True, "name": u["name"]}, "application/json"
        if data.get("action"):
            return 200, webapi.act(u, data), "application/json"
        return 200, webapi.state(u), "application/json"


def photo(q):
    from . import store, tg, webapi
    user = webapi.verify_init_data(q.get("initData", ""))
    if not user:
        return 401, {"error": "auth"}, "application/json"
    u = store.load_user(user["id"])
    try:
        ph = u["photos"][int(q.get("i", "-1"))]
    except Exception:
        return 404, {"error": "no photo"}, "application/json"
    data, mime = tg.get_file(ph["file_id"])
    if not data:
        return 404, {"error": "gone"}, "application/json"
    return 200, data, mime
