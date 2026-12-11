"""Everything that is not plain text: photos, stickers, GIFs, videos, voice notes, documents, reactions.
Mimii looks at images with AI, hears voice notes (Gemini), reads sticker emoji/mood and remembers all of it."""
import re

from . import ai, llm, memory, shelf, store, tg
from .ui import ik, say, web

PROGRESS_KINDS = ("front", "side", "back", "face")


def _kind(caption, default="front"):
    c = (caption or "").lower()
    for k in PROGRESS_KINDS:
        if k in c:
            return k
    return default


def _remember(u, summary, extra=None):
    if summary:
        u["media"].append({"d": store.today_key(u), "s": str(summary)[:200]})
    if extra:
        memory.add_facts(u, extra)


def _log_meal(u, m):
    d = store.day(u)
    kc, pr = int(m.get("kcal", 0) or 0), int(m.get("protein", 0) or 0)
    d["meals"].append({"t": store.now_local(u).strftime("%H:%M"), "items": str(m.get("items", "photo"))[:80], "kcal": kc, "protein": pr})
    d["kcal"] += kc
    d["protein"] += pr
    return kc, pr


def handle(u, msg):
    """Returns None when fully handled, or {'text': ...} when the message turned into text (voice)."""
    caption = msg.get("caption") or ""
    if msg.get("photo"):
        return photo(u, msg["photo"][-1]["file_id"], caption)
    doc = msg.get("document") or {}
    if doc.get("mime_type", "").startswith("image/"):
        return photo(u, doc["file_id"], caption)
    if msg.get("sticker"):
        return sticker(u, msg)
    if msg.get("animation") or msg.get("video") or msg.get("video_note"):
        return video(u, msg, caption)
    if msg.get("voice") or msg.get("audio"):
        return voice(u, msg)
    if doc:
        memory.log(u["id"], "u", "(file bheji: %s)" % doc.get("file_name", "file"))
        say(u, "File mil gayi 📎 par abhi main text, photo, sticker, GIF/video ka frame aur voice hi samajhti hoon. Zaroori baat text mein bata de.")
        return None
    if msg.get("location"):
        memory.log(u["id"], "u", "(location bheji)")
        say(u, "📍 Location mili. Gym ya walk ka spot hai to bata, yaad rakh lungi.")
        return None
    if msg.get("dice") or msg.get("poll") or msg.get("contact"):
        memory.log(u["id"], "u", "(%s bheja)" % ("dice" if msg.get("dice") else "poll/contact"))
        tg.react(u["id"], msg["message_id"], "👀")
        return None
    return None


# ---------------------------------------------------------------- photos
def photo(u, fid, caption=""):
    tg.typing(u["id"])
    state = u.get("state", {})
    if state.get("step") == "prod_add":
        hint = "product"
    elif state.get("step") == "photo":
        hint = "progress"
    else:
        hint = "auto"
    c = caption.lower()
    if any(w in c for w in ("product", "shampoo", "face wash", "cream", "serum", "lotion")):
        hint = "product"
    elif any(w in c for w in PROGRESS_KINDS):
        hint = "progress"
    elif any(w in c for w in ("khana", "food", "meal", "lunch", "dinner", "breakfast", "nashta")):
        hint = "food"
    kind = _kind(caption)
    u["state"] = {} if hint in ("product", "progress") else u.get("state", {})
    today = store.today_key(u)
    prev = None
    for ph in reversed(u["photos"]):
        if ph["kind"] == kind and ph["date"] != today:
            prev = ph
            break
    data, mime = tg.get_file(fid)
    if not data:
        return say(u, "Photo download nahi hui 😵 dobara bhej.")
    j = None
    if llm.enabled():
        imgs, has_prev = [], False
        if hint == "progress" and prev:
            pd, pm = tg.get_file(prev["file_id"])
            if pd:
                imgs.append((pd, pm))
                has_prev = True
        imgs.append((data, mime))
        cap = caption + (" [hint: %s photo]" % hint if hint != "auto" else "")
        j = ai.analyze_image(u, imgs, cap, has_prev=has_prev)
        # an auto-detected body/face photo -> compare with the previous one in a 2nd look
        if j and hint == "auto" and j.get("type") in ("body", "face") and prev:
            pd, pm = tg.get_file(prev["file_id"])
            if pd:
                j2 = ai.analyze_image(u, [(pd, pm), (data, mime)], caption + " [progress compare]", has_prev=True)
                if j2:
                    j = j2
    typ = (j or {}).get("type") if j else None
    if hint == "progress" and typ not in ("body", "face"):
        typ = "body" if typ in (None, "other") else typ
    if hint == "product":
        typ = "product"
    if hint == "food" and not typ:
        typ = "food"
    summary = (j or {}).get("summary") or "photo"
    memory.log(u["id"], "u", "(photo bheji%s) %s" % ((": " + caption) if caption else "", summary))
    _remember(u, "photo: %s" % summary, (j or {}).get("remember"))
    lines = []
    kb = None
    if typ in ("body", "face"):
        entry = {"date": today, "file_id": fid, "kind": "face" if typ == "face" and kind == "front" else kind, "w": u["profile"].get("w")}
        if j:
            parts = [j.get(k) for k in ("summary", "face", "change", "posture") if j.get(k)]
            entry["note"] = " | ".join(str(x) for x in parts)[:300]
        u["photos"].append(entry)
        lines.append("📸 %s photo save (%s)" % (entry["kind"], today))
        if j:
            for k, ic in (("summary", "👁"), ("face", "🙂"), ("change", "🔄"), ("posture", "🧍"), ("tip", "💡"), ("roast", "😈")):
                if j.get(k) and str(j[k]).lower() != "null":
                    lines.append("%s %s" % (ic, ai.esc(str(j[k])[:170])))
        else:
            lines.append("(AI abhi nahi chali, photo save hai; agli baar compare karungi.)")
        if prev:
            lines.append("Pichli %s photo: %s (%s kg)" % (entry["kind"], prev["date"], prev.get("w", "?")))
        if web():
            kb = ik([[tg.ib("📈 Progress dekh", web=web("?tab=me"))]])
    elif typ == "food":
        m = (j or {}).get("meal") or {}
        if m.get("kcal"):
            kc, pr = _log_meal(u, m)
            pl = u["profile"].get("plan") or {}
            lines.append("🍽 %s: ~%s kcal | %sg protein" % (ai.esc(m.get("items", "")[:40]), kc, pr))
            if pl:
                lines.append("Aaj: %s/%s kcal" % (store.day(u)["kcal"], pl["kcal"]))
        if j and j.get("reply"):
            lines.append(ai.esc(j["reply"]))
        if not j:
            lines.append("Khane ki photo mili par AI off hai, text mein likh: '2 roti dal'.")
    elif typ == "product":
        prods = (j or {}).get("products") or []
        if prods:
            res = shelf.add(u, prods, photo=fid)
            shelf.announce(u, res, (j or {}).get("reply"))
            return None
        lines.append(ai.esc((j or {}).get("reply") or "Label saaf nahi dikha. Product ka naam likh de, main shelf mein add kar dungi."))
        u["state"] = {"step": "prod_add"}
    else:
        if j and j.get("reply"):
            lines.append(ai.esc(j["reply"]))
        elif j:
            lines.append("👁 " + ai.esc(summary))
        else:
            lines.append("Photo mil gayi 👀 (AI key lagegi to dekh ke bata paungi). Progress photo ho to caption mein front/side/back likh.")
    say(u, "\n".join(lines), kb)
    return None


# ---------------------------------------------------------------- stickers / gif / video
def sticker(u, msg):
    st = msg["sticker"]
    emoji, setname = st.get("emoji", ""), st.get("set_name", "")
    images = None
    if llm.enabled():
        fid = None
        if not st.get("is_animated") and not st.get("is_video"):
            fid = st["file_id"]
        elif (st.get("thumbnail") or {}).get("file_id"):
            fid = st["thumbnail"]["file_id"]
        if fid:
            data, mime = tg.get_file(fid)
            if data:
                images = [(data, mime)]
    j = ai.sticker_reply(u, emoji, setname, images=images)
    summary = (j or {}).get("summary") or "sticker %s" % emoji
    memory.log(u["id"], "u", "(sticker %s) %s" % (emoji, summary))
    mood = (j or {}).get("mood")
    if mood in ("sad", "tired", "angry"):
        memory.add_facts(u, [])   # mood is not a durable fact; it stays in the chat log
    if j and j.get("reply"):
        say(u, ai.esc(j["reply"]))
    else:
        tg.react(u["id"], msg["message_id"], emoji if emoji in ("👍", "❤", "🔥", "😂", "🥰", "💪", "👏") else "👀")
    return None


def video(u, msg, caption):
    v = msg.get("animation") or msg.get("video") or msg.get("video_note")
    kind = "GIF" if msg.get("animation") else ("video note" if msg.get("video_note") else "video")
    thumb = (v.get("thumbnail") or v.get("thumb") or {}).get("file_id")
    images = None
    if thumb and llm.enabled():
        data, mime = tg.get_file(thumb)
        if data:
            images = [(data, mime)]
    j = None
    if images:
        j = ai.analyze_image(u, images, "%s ka ek frame. %s" % (kind, caption))
    summary = (j or {}).get("summary") or kind
    memory.log(u["id"], "u", "(%s bheja, sirf ek frame dekha) %s %s" % (kind, caption, summary))
    note = "Main video ka sirf ek still frame dekh paati hoon, poori movement nahi."
    if any(w in caption.lower() for w in ("form", "sahi", "check", "technique")):
        note += " Form check ke liye sabse neeche wali position ki photo bhej, ya exercise library mein animation se milao."
    reply = ai.esc((j or {}).get("reply") or "")
    say(u, ("🎞 " + reply + "\n" if reply else "🎞 ") + note)
    return None


# ---------------------------------------------------------------- voice
def voice(u, msg):
    v = msg.get("voice") or msg.get("audio")
    tg.typing(u["id"], "typing")
    if not llm.can_hear():
        memory.log(u["id"], "u", "(voice note bheja)")
        say(u, "🎙 Voice mili, par sunne ke liye Gemini key (default LLM_BASE_URL) chahiye. Abhi text mein bhej de.")
        return None
    data, mime = tg.get_file(v["file_id"])
    mime = v.get("mime_type") or mime or "audio/ogg"
    text = ai.hear_voice(u, data, mime) if data else None
    if not text:
        memory.log(u["id"], "u", "(voice note, samajh nahi aaya)")
        say(u, "🎙 Awaaz saaf nahi aayi, dobara bol ya text kar de.")
        return None
    text = re.sub(r"\s+", " ", text).strip()[:600]
    say(u, "🎙 " + ai.esc(text[:200]))
    return {"text": text, "voice": True}


# ---------------------------------------------------------------- reactions on messages
def reaction(u, upd):
    new = [r.get("emoji") for r in upd.get("new_reaction", []) if r.get("emoji")]
    if not new:
        return
    mood = ai.reaction_note(new)
    memory.log(u["id"], "u", "(reaction %s on Mimii's message - %s)" % ("".join(new), mood))
    u["last_react"] = {"e": "".join(new), "mood": mood, "d": store.today_key(u)}
