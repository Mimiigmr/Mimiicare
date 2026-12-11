"""Tiny Telegram Bot API client (stdlib only). Every outgoing text goes through the fancy font."""
import html
import json
import re
import threading
import urllib.request
import urllib.error

from . import config, fancy, voice

API = "https://api.telegram.org"
_TL = threading.local()


def last_error():
    return getattr(_TL, "err", "") or ""


def _plain(text):
    """Strip tags/entities so a message that Telegram refused to parse can still be delivered."""
    return html.unescape(re.sub(r"<[^>]+>", "", text or ""))


def call(method, **params):
    _TL.err = ""
    req = urllib.request.Request(
        "%s/bot%s/%s" % (API, config.bot_token(), method),
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            d = json.loads(r.read().decode())
            return d.get("result") if d.get("ok") else None
    except urllib.error.HTTPError as e:
        _TL.err = e.read().decode()[:300]
        print("TG error", method, e.code, _TL.err)
    except Exception as e:  # noqa
        print("TG exception", method, e)
    return None


def send(chat_id, text, kb=None, fancy_on=True, **extra):
    text = voice.fix(text)
    text = fancy.fy(text) if fancy_on else text
    p = {"chat_id": chat_id, "text": text[:4000], "parse_mode": "HTML", "disable_web_page_preview": True}
    if kb:
        p["reply_markup"] = kb
    p.update(extra)
    r = call("sendMessage", **p)
    if r is None and "parse entities" in last_error().lower():      # broken HTML -> resend as plain text
        p["text"], p["parse_mode"] = _plain(p["text"])[:4000], None
        p.pop("parse_mode")
        r = call("sendMessage", **p)
    return r


def edit(chat_id, message_id, text, kb=None):
    p = {"chat_id": chat_id, "message_id": message_id, "text": fancy.fy(voice.fix(text))[:4000],
         "parse_mode": "HTML", "disable_web_page_preview": True}
    if kb:
        p["reply_markup"] = kb
    r = call("editMessageText", **p)
    if r is None and "parse entities" in last_error().lower():
        p["text"] = _plain(p["text"])[:4000]
        p.pop("parse_mode")
        r = call("editMessageText", **p)
    return r


def answer_cb(cb_id, text="", alert=False):
    return call("answerCallbackQuery", callback_query_id=cb_id, text=fancy.fy(text)[:190], show_alert=alert)


def typing(chat_id, action="typing"):
    return call("sendChatAction", chat_id=chat_id, action=action)


def get_file(file_id):
    """Download a Telegram file -> (bytes, mime) or (None, None)."""
    info = call("getFile", file_id=file_id)
    if not info or not info.get("file_path"):
        return None, None
    path = info["file_path"]
    try:
        with urllib.request.urlopen("%s/file/bot%s/%s" % (API, config.bot_token(), path), timeout=25) as r:
            data = r.read()
    except Exception as e:  # noqa
        print("TG download failed", e)
        return None, None
    ext = path.lower().rsplit(".", 1)[-1]
    mime = {"png": "image/png", "webp": "image/webp", "jpg": "image/jpeg", "jpeg": "image/jpeg", "oga": "audio/ogg",
            "ogg": "audio/ogg", "opus": "audio/ogg", "mp3": "audio/mpeg", "m4a": "audio/mp4", "wav": "audio/wav",
            "mp4": "video/mp4", "webm": "video/webm", "tgs": "application/x-tgsticker"}.get(ext, "image/jpeg")
    return data, mime


# ------------------------------------------------------------ keyboards
def ib(label, data=None, url=None, web=None):
    b = {"text": fancy.fy(label)}
    if data is not None:
        b["callback_data"] = data
    elif url:
        b["url"] = url
    elif web:
        b["web_app"] = {"url": web}
    return b


def inline(rows):
    return {"inline_keyboard": rows}


def rb(label, web=None):
    b = {"text": fancy.fy(label)}
    if web:
        b["web_app"] = {"url": web}
    return b


def reply_kb(rows):
    return {"keyboard": rows, "resize_keyboard": True, "is_persistent": True}


def send_document(chat_id, filename, data, caption=""):
    """Upload a file (multipart, stdlib only)."""
    import uuid
    b = uuid.uuid4().hex
    parts = []
    for k, v in (("chat_id", str(chat_id)), ("caption", fancy.fy(voice.fix(caption)))):
        parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v)).encode())
    parts.append(('--%s\r\nContent-Disposition: form-data; name="document"; filename="%s"\r\nContent-Type: application/json\r\n\r\n' % (b, filename)).encode())
    parts.append(data)
    parts.append(("\r\n--%s--\r\n" % b).encode())
    req = urllib.request.Request("%s/bot%s/sendDocument" % (API, config.bot_token()), data=b"".join(parts),
                                 headers={"Content-Type": "multipart/form-data; boundary=" + b})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read().decode()).get("ok")
    except Exception as e:  # noqa
        print("TG sendDocument failed", e)
        return None


def react(chat_id, message_id, emoji):
    """Put an emoji reaction on the user's message (Mimii can react too)."""
    return call("setMessageReaction", chat_id=chat_id, message_id=message_id,
                reaction=[{"type": "emoji", "emoji": emoji}])
