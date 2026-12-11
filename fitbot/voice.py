"""Gender voice for fixed Hindi texts. Texts are written in feminine form (karungi);
set BOT_GENDER=m to get masculine forms (karunga) instead."""
import re

from . import config

_FM = {
    "karungi": "karunga", "bolungi": "bolunga", "dilaungi": "dilaunga", "dungi": "dunga", "banaungi": "banaunga",
    "dekhungi": "dekhunga", "rakhungi": "rakhunga", "bhejungi": "bhejunga", "samjhaungi": "samjhaunga",
    "batati": "batata", "karti": "karta", "bolti": "bolta", "dekhti": "dekhta", "sakti": "sakta", "chahti": "chahta",
    "lagti": "lagta", "sunti": "sunta", "rahungi": "rahunga", "yaad rakhungi": "yaad rakhunga", "milungi": "milunga",
}
_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, _FM), key=len, reverse=True)) + r")\b", re.I)


# generic patterns: "<verb>ti hoon/hu/hun" -> "<verb>ta ...", "<verb>ungi" -> "<verb>unga", "rahi hoon" -> "raha hoon", "gayi" -> "gaya"
_GEN = [
    (re.compile(r"\b(\w{2,}?)ti(\s+(?:hoon|hu|hun|hoon\b))", re.I), r"\1ta\2"),
    (re.compile(r"\b(\w{2,}?)ungi\b", re.I), r"\1unga"),
    (re.compile(r"\brahi(\s+(?:hoon|hu|hun))", re.I), r"raha\1"),
    (re.compile(r"\bpaati(\s+(?:hoon|hu|hun))", re.I), r"paata\1"),
    (re.compile(r"\bgayi\b", re.I), "gaya"),
]
_DUP = re.compile(r"\b(sakta|sakti)/(sakta|sakti)\b", re.I)


def fix(text):
    if not text or config.gender() != "m":
        return text
    text = _RE.sub(lambda m: _FM[m.group(1).lower()], text)
    for rx, rep in _GEN:
        text = rx.sub(rep, text)
    return _DUP.sub("sakta", text)


def persona_gender():
    if config.gender() == "m":
        return "Tu ladke ki tarah baat kar (karta, bolta, karunga)."
    return "Tu ladki ki tarah baat kar (karti, bolti, karungi)."
