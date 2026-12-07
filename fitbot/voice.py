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


def fix(text):
    if not text or config.gender() != "m":
        return text
    return _RE.sub(lambda m: _FM[m.group(1).lower()], text)


def persona_gender():
    if config.gender() == "m":
        return "Tu ladke ki tarah baat kar (karta, bolta, karunga)."
    return "Tu ladki ki tarah baat kar (karti, bolti, karungi)."
