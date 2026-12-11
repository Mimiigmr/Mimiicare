"""Fancy unicode fonts for every bot reply. Skips HTML tags, entities, URLs, /commands and @mentions."""
import re
from . import config

# (first capital, first small) code points of the Unicode math alphabets
_BASE = {
    "bold": (0x1D5D4, 0x1D5EE),     # sans-serif bold  -> 𝗛𝗲𝗹𝗹𝗼
    "italic": (0x1D63C, 0x1D656),   # sans-serif bold italic
    "mono": (0x1D670, 0x1D68A),     # monospace
    "script": (0x1D4D0, 0x1D4EA),   # bold script
    "serif": (0x1D400, 0x1D41A),    # serif bold
}
_SC_LOWER = "abcdefghijklmnopqrstuvwxyz"
_SC_FANCY = "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ"

_SKIP = re.compile(r"(<[^>]*>|&#?\w+;|https?://\S+|(?<!\S)/\w+|(?<!\S)@\w+)")
_CACHE = {}


def _table(font):
    if font in _CACHE:
        return _CACHE[font]
    t = {}
    if font == "smallcaps":
        for a, b in zip(_SC_LOWER, _SC_FANCY):
            t[a] = b
            t[a.upper()] = b
    elif font in _BASE:
        cap, low = _BASE[font]
        for i in range(26):
            t[chr(65 + i)] = chr(cap + i)
            t[chr(97 + i)] = chr(low + i)
    _CACHE[font] = t
    return t


def fy(text, font=None):
    """Convert plain text to the fancy font (HTML-safe)."""
    if not text:
        return text
    f = font or config.font()
    if f in ("plain", "none", "off"):
        return text
    table = _table(f)
    if not table:
        return text
    parts = _SKIP.split(text)
    for i in range(0, len(parts), 2):
        parts[i] = "".join(table.get(c, c) for c in parts[i])
    return "".join(parts)


def _build_reverse():
    rev = {}
    for f in list(_BASE) + ["smallcaps"]:
        for plain_ch, fancy_ch in _table(f).items():
            if f == "smallcaps":
                rev.setdefault(fancy_ch, plain_ch.lower())
            else:
                rev[fancy_ch] = plain_ch
    return rev


_REV = _build_reverse()


def plain(text):
    """Undo any fancy font so incoming button labels can be matched."""
    if not text:
        return text
    return "".join(_REV.get(c, c) for c in text)
