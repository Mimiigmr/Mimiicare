"""Server side of the Telegram Mini App: initData verification + state/actions."""
import hashlib
import hmac
import json
import time
import urllib.parse

from . import ai, calc, config, exdata, memory, profile, shelf, store


def verify_init_data(init_data, max_age=86400):
    """Validate Telegram WebApp initData. Returns the user dict or None."""
    token = config.bot_token()
    if not init_data or not token:
        return None
    try:
        pairs = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
        got = pairs.pop("hash", "")
        check = "\n".join("%s=%s" % (k, pairs[k]) for k in sorted(pairs))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        calc_hash = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc_hash, got):
            return None
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            return None
        return json.loads(pairs.get("user", "{}"))
    except Exception:
        return None


def state(u):
    p = u["profile"]
    d = store.day(u)
    gd = p.get("gymdays") or [0, 1, 3, 4]
    split = exdata.split_for(p.get("days", 4))
    wd = store.now_local(u).weekday()
    today_idx = gd.index(wd) if wd in gd else None
    week = []
    for i, day in enumerate(gd):
        week.append({"wd": day, "name": split[i % len(split)]["name"], "ex": split[i % len(split)]["ex"]})
    hist = []
    for k in sorted(u["days"])[-14:]:
        x = u["days"][k]
        hist.append({"d": k, "water": x["water"], "kcal": x["kcal"], "protein": x["protein"], "score": ai.day_score(x),
                     "workouts": len(x["workouts"])})
    return {
        "name": u["name"], "profile": {k: p.get(k) for k in ("age", "h", "w", "goal", "diet", "days")},
        "plan": p.get("plan"), "today": d, "weights": u["weights"], "hist": hist,
        "photos": [{"i": i, "date": ph["date"], "kind": ph["kind"], "w": ph.get("w"), "note": ph.get("note", "")}
                   for i, ph in enumerate(u["photos"])],
        "streak": ai.streak(u), "week": week, "today_idx": today_idx, "mode": u.get("mode"),
        "trend": calc.trend(u["weights"]),
        "products": [{"id": p["id"], "name": p["name"], "brand": p.get("brand", ""), "cat": p["cat"], "kind": p["kind"],
                      "when": p["when"], "how": p.get("how_to_use", ""), "used_today": shelf.used_today(u, p),
                      "uses": len(p.get("used", []))} for p in shelf.active(u)],
        "routine": (u.get("routine") or {}).get("json"),
        "measures": u.get("measures", [])[-40:],
        "facts": [{"id": f["id"], "x": f["x"]} for f in u.get("facts", [])[-60:]],
        "full_profile": {"name": u["name"], "age": u["profile"].get("age"), "h": u["profile"].get("h"), "w": u["profile"].get("w"),
                         "goal": u["profile"].get("goal"), "diet": u["profile"].get("diet"), "days": u["profile"].get("days"),
                         "skin": u["profile"].get("skin"), "hair": u["profile"].get("hair"), "allergy": u["profile"].get("allergy")},
    }


def act(u, body):
    try:
        return _act(u, body)
    except (ValueError, TypeError, KeyError):          # bad numbers from the client must never crash the request
        out = state(u)
        out["ok"], out["msg"] = False, "Invalid input"
        return out


def _app_workout(u, d, name=None):
    w = next((x for x in d["workouts"] if x.get("app")), None)
    if not w:
        w = {"name": str(name or "Workout")[:40], "mins": 0, "t": store.now_local(u).strftime("%H:%M"), "app": True, "ex": []}
        d["workouts"].append(w)
    return w


def _act(u, body):
    a = body.get("action")
    d = store.day(u)
    if a == "water":
        ml = max(-1000, min(1500, int(body.get("ml", 250))))
        d["water"] = max(0, d["water"] + ml)
    elif a == "care":
        k = str(body.get("key", ""))[:40]
        if k:
            if d["care"].get(k):
                d["care"].pop(k)
            else:
                d["care"][k] = True
    elif a == "weight":
        kg = float(body.get("kg", 0))
        if 35 <= kg <= 200:
            profile.set_weight(u, kg)                      # also recomputes the plan, same as the bot
    elif a == "prod_use":
        p = shelf.get(u, body.get("id", 0))
        if p:
            if shelf.used_today(u, p):
                p["used"] = [x for x in p["used"] if x != store.today_key(u)]
                d["care"].pop("prod.%s" % p["id"], None)
            else:
                shelf.mark_used(u, p)
    elif a == "profile":
        ok, msg = profile.apply(u, str(body.get("field", "")), body.get("value", ""))
        store.save_user(u)
        out = state(u)
        out["msg"] = msg
        out["ok"] = ok
        return out
    elif a == "forget":
        memory.forget_id(u, int(body.get("id", 0)))
    elif a == "measure":
        part, cm = str(body.get("part", "waist")).lower()[:20], float(body.get("cm", 0))
        if 15 <= cm <= 200:
            t = store.today_key(u)
            u["measures"] = [m for m in u["measures"] if not (m[0] == t and m[1] == part)] + [[t, part, round(cm, 1)]]
    elif a == "ex_done":                                   # one exercise ticked -> ONE workout entry per day, not one per exercise
        w = _app_workout(u, d)
        n = str(body.get("name", "Exercise"))[:40]
        if n not in w["ex"]:
            w["ex"].append(n)
        w["mins"] = min(180, max(w["mins"], 10 * len(w["ex"])))
    elif a == "workout":
        w = _app_workout(u, d, body.get("name"))
        w["name"] = str(body.get("name") or w["name"])[:40]
        w["mins"] = max(w["mins"], min(240, int(body.get("mins", 45))))
    store.save_user(u)
    return state(u)
