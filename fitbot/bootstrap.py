"""Telegram webhook / commands / menu-button setup (used by /api/setup and by server.py at boot)."""
from . import config, tg

COMMANDS = [
    ("menu", "Main menu"), ("profile", "Profile edit"), ("plan", "Mera plan"), ("diet", "Diet chart"),
    ("workout", "Aaj ka workout"), ("exercises", "Exercise library"), ("care", "Skin / hair / body care"),
    ("products", "Mere products (shelf)"), ("routine", "Products se routine"), ("memory", "Mimii ko kya yaad hai"),
    ("reminders", "Mere reminders"), ("report", "Aaj ka report"), ("settings", "Reminders + mood"),
    ("undo", "Galat entry hatao"), ("tz", "Timezone set karo"), ("export", "Mera data download"),
    ("privacy", "Data kahan jaata hai"), ("deletedata", "Mera sara data delete"),
]


def run(base, force=True):
    """force=True: always (re)register. force=False: do nothing if the webhook already points here (safe at every boot)."""
    target = base + "/api/webhook"
    out = {"base": base}
    info = tg.call("getWebhookInfo") or {}
    if not force and info.get("url") == target:
        out["webhook"] = "already set"
        return out
    hook = {"url": target, "allowed_updates": ["message", "callback_query", "message_reaction"],
            "drop_pending_updates": bool(force)}
    if config.webhook_secret():
        hook["secret_token"] = config.webhook_secret()
    out["webhook"] = tg.call("setWebhook", **hook)
    out["commands"] = tg.call("setMyCommands", commands=[{"command": c, "description": d} for c, d in COMMANDS])
    out["menu_button"] = tg.call("setChatMenuButton", menu_button={
        "type": "web_app", "text": "Open App", "web_app": {"url": base + "/app/"}})
    return out
