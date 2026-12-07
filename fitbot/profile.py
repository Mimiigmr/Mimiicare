"""Profile editing: everything starts EMPTY and the user fills/edits it any time (bot chat or mini app)."""
import re

from . import calc, store

FIELDS = ["name", "age", "h", "w", "goal", "diet", "days", "skin", "hair", "allergy"]
LABEL = {"name": "Naam", "age": "Umar", "h": "Height", "w": "Weight", "goal": "Goal weight", "diet": "Diet",
         "days": "Gym days/week", "skin": "Skin type", "hair": "Hair type", "allergy": "Allergy / avoid"}
SKIN = ["oily", "dry", "combination", "sensitive", "normal"]
HAIR = ["straight", "wavy", "curly", "thin / hairfall", "dandruff", "normal"]
DIETS = {"veg": "veg", "vegegg": "veg+egg", "veg+egg": "veg+egg", "egg": "veg+egg", "nonveg": "non-veg", "non-veg": "non-veg"}


def parse_height(t):
    t = str(t).lower().replace("’", "'").replace("”", '"').strip()
    m = re.match(r"^(\d)\s*(?:'|ft|feet|\.|,)\s*(\d{1,2})?\s*(?:\"|in|inch)?$", t)
    if m:
        return round(int(m.group(1)) * 30.48 + int(m.group(2) or 0) * 2.54)
    m = re.match(r"^(\d{3}(?:\.\d)?)\s*(?:cm)?$", t)
    return round(float(m.group(1))) if m else None


def recompute(u, reset_days=False):
    p = u["profile"]
    if not (p.get("w") and p.get("h")):
        return None
    p.setdefault("age", 19)
    p.setdefault("days", 4)
    p["goal"] = p.get("goal") or p["w"]
    if reset_days or not p.get("gymdays"):
        p["gymdays"] = {3: [0, 2, 4], 4: [0, 1, 3, 4], 5: [0, 1, 2, 4, 5]}.get(int(p["days"]), [0, 1, 3, 4])
    p["act"] = p.get("act", "light")
    plan = calc.make_plan(p, store.now_local(u).date())
    p["goal"] = plan["goal"]
    p["plan"] = plan
    return plan


def set_weight(u, kg):
    today = store.today_key(u)
    u["weights"] = [w for w in u["weights"] if w[0] != today] + [[today, round(float(kg), 1)]]
    u["profile"]["w"] = round(float(kg), 1)
    recompute(u)


def apply(u, field, value):
    """Validate + apply. Returns (ok, message)."""
    p = u["profile"]
    v = str(value).strip()
    try:
        if field == "name":
            if not v or len(v) > 30:
                return False, "Naam 1-30 letters ka rakh."
            u["name"] = v
        elif field == "age":
            n = int(float(v))
            if not 13 <= n <= 70:
                return False, "Umar 13-70 ke beech bhej."
            p["age"] = n
        elif field == "h":
            h = parse_height(v)
            if not h or not 120 <= h <= 230:
                return False, "Height aise bhej: 5.8 ya 172."
            p["h"] = h
        elif field == "w":
            kg = float(v.lower().replace("kg", "").strip())
            if not 35 <= kg <= 200:
                return False, "Weight 35-200 kg ke beech bhej."
            set_weight(u, kg)
            return True, "Weight %s kg" % kg
        elif field == "goal":
            g = float(v.lower().replace("kg", "").strip())
            if not 35 <= g <= 200:
                return False, "Goal 35-200 kg ke beech bhej."
            p["goal"] = g
        elif field == "diet":
            d = DIETS.get(v.lower().replace(" ", ""), None)
            if not d:
                return False, "Diet: veg / veg+egg / non-veg."
            p["diet"] = d
        elif field == "days":
            n = int(float(v))
            if not 3 <= n <= 5:
                return False, "Gym days 3, 4 ya 5 chun."
            p["days"] = n
            recompute(u, reset_days=True)
            return True, "Gym days %s/week" % n
        elif field in ("skin", "hair"):
            p[field] = v[:30]
        elif field == "allergy":
            p["allergy"] = "" if v.lower() in ("-", "none", "nahi", "koi nahi", "no") else v[:140]
        else:
            return False, "Ye field nahi hai."
    except ValueError:
        return False, "Value samajh nahi aayi, number mein bhej."
    recompute(u)
    return True, "%s update ho gaya" % LABEL.get(field, field)


def summary(u):
    p = u["profile"]
    pl = p.get("plan") or {}
    rows = [("name", u["name"]), ("age", p.get("age")), ("h", ("%s cm" % p["h"]) if p.get("h") else None),
            ("w", ("%s kg" % p["w"]) if p.get("w") else None), ("goal", ("%s kg" % p["goal"]) if p.get("goal") else None),
            ("diet", p.get("diet")), ("days", p.get("days")), ("skin", p.get("skin")), ("hair", p.get("hair")),
            ("allergy", p.get("allergy"))]
    lines = ["%s: %s" % (LABEL[k], v if v not in (None, "") else "—") for k, v in rows]
    if pl:
        lines.append("Plan: %s kcal | %sg protein | %.1f L paani | ETA %s" % (pl["kcal"], pl["protein"], pl["water"] / 1000.0, pl["eta"]))
    return "\n".join(lines)
