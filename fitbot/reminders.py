"""Reminder engine. Called every ~5 minutes by an external cron hitting /api/cron.
Texts are written by the AI from the user's real data (progress, products, plan, memory); built-in lines are only the fallback."""
import datetime
import time

from . import ai, config, content, memory, shelf, store, tg
from .ui import bar, ik, plain

GROUP = {"water": "water", "meal": "meals", "workout": "workout", "wo": "workout", "care": "care", "sleep": "sleep",
         "weigh": "weigh", "report": "report", "prod": "products"}


def _group(key):
    return GROUP[key.split("_")[0].rstrip("0123456789")]


def _skip_smart(u, key, now):
    """True when the reminder would be pointless (already done)."""
    d = store.day(u)
    pl = u["profile"]["plan"]
    h = now.hour + now.minute / 60.0
    if key.startswith("water"):
        return d["water"] >= pl["water"] * max(0.0, min(1.0, (h - 8) / 12.0))
    if key.startswith("meal_"):
        return bool(d["meals"]) and d["meals"][-1]["t"] >= (now - datetime.timedelta(minutes=90)).strftime("%H:%M")
    if key in ("workout", "wo_check"):
        return bool(d["workouts"])
    if key.startswith("care_"):
        want = "skin.%s." % ("am" if key == "care_am" else "pm")
        return any(k.startswith(want) for k in d["care"])
    return False


def _hint(u, key):
    """Facts the AI should use when writing this reminder."""
    d = store.day(u)
    pl = u["profile"]["plan"]
    if key.startswith("water"):
        return "Aaj ab tak %s ml piya, target %s ml." % (d["water"], pl["water"])
    if key.startswith("meal_"):
        return "Aaj ab tak %s kcal / %s, %sg protein / %sg." % (d["kcal"], pl["kcal"], d["protein"], pl["protein"])
    if key in ("workout", "wo_check"):
        from .bot import today_plan
        _, day = today_plan(u)
        return "Aaj ka workout: %s." % (day["name"] if day else "rest day")
    if key in ("care_am", "care_pm"):
        steps = shelf.slot_steps(u, "am" if key == "care_am" else "pm")
        return ("Routine (uske apne products): %s." % steps) if steps else "Shelf mein products nahi hain."
    if key == "sleep":
        return "Aaj sleep log: %s. Kal subah face puffy lagta hai to neend bhi wajah." % d["sleep"]
    if key == "weigh":
        return "Pichla weight: %s kg." % (u["weights"][-1][1] if u["weights"] else "?")
    return ""


def _build(u, key, text, buttons):
    d = store.day(u)
    pl = u["profile"]["plan"]
    if text == "__report__":
        return ai.daily_report(u), None
    text = ai.reminder_text(u, key, text, _hint(u, key))
    if key.startswith("water"):
        text = "%s\n%s / %s ml %s" % (text, d["water"], pl["water"], bar(d["water"], pl["water"]))
        b = [("💧 +250", "w:250"), ("💧 +500", "w:500"), ("⏰ 30 min", "rem:later:" + key), ("❌ Skip", "rem:skip:" + key)]
        return text, ik([b[:2], b[2:]])
    if key in ("care_am", "care_pm") and shelf.active(u):
        buttons = list(buttons or []) + [("🧪 Products", "pr:today")]
    if buttons:
        return text, ik([buttons[i:i + 2] for i in range(0, len(buttons), 2)])
    return text, None


def _send(u, text, kb=None):
    memory.log(u["id"], "a", plain(text))
    tg.send(u["id"], text, kb)


def tick(now_utc=None):
    """Process every user. Returns number of messages sent."""
    n_sent = 0
    now_utc = now_utc or datetime.datetime.utcnow()
    for uid in store.all_user_ids():
        try:
            with store.user_lock(uid):
                u = store.load_user(uid)
                n_sent += tick_user(u, now_utc)
        except Exception as e:  # noqa
            print("reminder error for", uid, e)
    return n_sent


def tick_user(u, now_utc):
    now = store.now_local(u, now_utc)
    today = now.strftime("%Y-%m-%d")
    ts_now = now_utc.replace(tzinfo=datetime.timezone.utc).timestamp()
    rem = u["rem"]
    sent = rem.setdefault("sent", {})
    n = 0
    changed = False

    # memory upkeep (cheap): summarise backlog while the user is away
    try:
        if memory.consolidate(u, min_pending=15):
            changed = True
    except Exception as e:  # noqa
        print("consolidate (cron) failed", e)

    # user's own reminders ("kal 6 baje gym bag yaad dila")
    keep = []
    for c in u.get("custom", []):
        if c.get("at"):
            if c["at"] <= ts_now:
                if ts_now - c["at"] < 6 * 3600:
                    _send(u, "⏰ %s" % ai.esc(c["text"]))
                    n += 1
                changed = True
                continue
        elif c.get("daily"):
            hh, mm = map(int, c["daily"].split(":"))
            late = (now - now.replace(hour=hh, minute=mm, second=0, microsecond=0)).total_seconds() / 60.0
            mark = "c%s@%s" % (c["id"], today)
            if 0 <= late <= config.late_min() and mark not in sent:
                sent[mark] = 1
                _send(u, "⏰ %s" % ai.esc(c["text"]))
                n += 1
                changed = True
        keep.append(c)
    u["custom"] = keep

    if u["profile"].get("plan"):
        sch = {s[0]: s for s in content.schedule(u)}
        keepz = []
        for ts, key in rem.get("snooze", []):
            if ts <= ts_now:
                if ts_now - ts < 3 * 3600 and key in sch and rem["on"].get(_group(key), True) and not _skip_smart(u, key, now):
                    t, kb = _build(u, key, sch[key][2], sch[key][3])
                    _send(u, t, kb)
                    n += 1
                changed = True
            else:
                keepz.append([ts, key])
        rem["snooze"] = keepz
        times = rem.get("times", {})
        for key, hhmm, text, buttons, days in content.schedule(u):
            hhmm = times.get(key, hhmm)
            mark = key + "@" + today
            if mark in sent or not rem["on"].get(_group(key), True):
                continue
            if days is not None and now.weekday() not in days:
                continue
            hh, mm = map(int, hhmm.split(":"))
            late = (now - now.replace(hour=hh, minute=mm, second=0, microsecond=0)).total_seconds() / 60.0
            if late < 0 or late > config.late_min():
                continue
            sent[mark] = 1
            changed = True
            if _skip_smart(u, key, now):
                continue
            t, kb = _build(u, key, text, buttons)
            _send(u, t, kb)
            n += 1
        # special product day (weekly masks / oils / scrubs from the saved routine)
        mark = "prod_wk@" + today
        if rem["on"].get("products", True) and mark not in sent and shelf.active(u):
            late = (now - now.replace(hour=21, minute=15, second=0, microsecond=0)).total_seconds() / 60.0
            if 0 <= late <= config.late_min():
                sent[mark] = 1
                changed = True
                items = shelf.weekly_today(u, now.weekday())
                if items:
                    what = "; ".join("%s %s" % (x.get("what", ""), x.get("product", "")) for x in items)
                    base = "⭐ Aaj raat special: " + ai.esc(what)
                    t = ai.reminder_text(u, "product_special", base, "Aaj ke weekly product: %s. Kaise lagana hai ek line mein bata." % what)
                    _send(u, t, ik([[("✅ Laga liya", "pr:today"), ("🧪 Shelf", "pr:list")]]))
                    n += 1
    if changed:
        store.save_user(u)
    return n
