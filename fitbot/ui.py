"""Shared UI helpers (kept out of bot.py so other modules can use them without circular imports)."""
import re

from . import config, memory, tg


def web(path=""):
    b = config.base_url()
    return (b + "/app/" + path) if b.startswith("https://") else ""


DIV = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄"


def bar(v, total, n=10):
    k = int(max(0, min(1, v / float(total or 1))) * n)
    return "▰" * k + "▱" * (n - k)


def card(emoji, title, lines=(), foot=None):
    """Aesthetic block: '✦ 💧 TITLE' + divider + lines (+ footer). Text is turned into small caps by tg.send."""
    out = ["%s <b>%s</b>" % (emoji, title), DIV]
    out += [x for x in lines if x is not None]
    if foot:
        out += ["", "<i>%s</i>" % foot]
    return "\n".join(out)


def ik(rows):
    return tg.inline([[tg.ib(*b) if isinstance(b, tuple) else b for b in r] for r in rows])


def plain(text):
    return re.sub(r"<[^>]+>", "", text or "")


def say(u, text, kb=None):
    """Send + remember what Mimii said."""
    memory.log(u["id"], "a", plain(text))
    return tg.send(u["id"], text, kb)


def main_kb():
    w = web()
    row3 = [tg.rb("🎬 Exercises", web=web("?tab=lib")) if w else tg.rb("🎬 Exercises"),
            tg.rb("📈 Progress", web=web("?tab=me")) if w else tg.rb("📈 Progress")]
    return tg.reply_kb([[tg.rb("💧 Pani"), tg.rb("🍽 Meal")], [tg.rb("🏋 Workout"), tg.rb("⚖ Weight")],
                        [tg.rb("📸 Photo"), tg.rb("🧴 Care")], [tg.rb("🧪 Products"), tg.rb("🧠 Memory")], row3,
                        [tg.rb("📊 Report"), tg.rb("⚙ Settings")]])
