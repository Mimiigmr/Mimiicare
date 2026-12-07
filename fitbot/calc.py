"""Body maths + safe targets. Hard safety rails live here (calorie floor, max loss per week)."""
import datetime

MIN_KCAL = 1800        # never plan below this for an adult male
MAX_LOSS_KG_WEEK = 0.8  # never plan faster than this
ACT = {"low": 1.2, "light": 1.375, "mod": 1.55, "high": 1.725}


def bmi(w, h):
    return round(w / ((h / 100.0) ** 2), 1)


def healthy_min(h):
    """Lowest weight we are willing to target (BMI 19.5)."""
    return round(19.5 * (h / 100.0) ** 2, 1)


def bmr(w, h, age, sex="m"):
    return 10 * w + 6.25 * h - 5 * age + (5 if sex == "m" else -161)


def make_plan(p, today=None):
    """p: profile dict with w, h, age, goal, sex, act, days(gym days/week), deadline(YYYY-MM-DD optional)."""
    w, h, age = float(p["w"]), float(p["h"]), int(p.get("age", 19))
    sex = p.get("sex", "m")
    goal = float(p.get("goal") or w)
    floor_w = healthy_min(h)
    goal_note = ""
    if goal < floor_w:
        goal = floor_w
        goal_note = "goal bohot low tha, healthy minimum %.1f kg pe set kiya" % floor_w
    tdee = bmr(w, h, age, sex) * ACT.get(p.get("act", "light"), 1.375)
    deficit = 500
    kcal = max(MIN_KCAL, round((tdee - deficit) / 50.0) * 50)
    real_deficit = max(0, tdee - kcal)
    loss_wk = min(MAX_LOSS_KG_WEEK, real_deficit * 7 / 7700.0 + 0.1)   # +0.1: steps/gym extra
    to_lose = max(0.0, w - goal)
    weeks = int(round(to_lose / loss_wk)) if loss_wk > 0 and to_lose > 0 else 0
    today = today or datetime.date.today()
    eta = (today + datetime.timedelta(weeks=weeks)).isoformat() if weeks else None
    return {
        "bmi": bmi(w, h), "bmr": round(bmr(w, h, age, sex)), "tdee": round(tdee), "kcal": int(kcal),
        "protein": int(round(w * 1.7 / 5.0) * 5), "water": int(min(4000, max(2500, round(w * 40 / 250.0) * 250))),
        "steps": 9000, "loss_wk": round(loss_wk, 2), "weeks": weeks, "eta": eta, "goal": goal,
        "goal_note": goal_note, "to_lose": round(to_lose, 1),
    }


def trend(weights):
    """weights: [[date, kg], ...] -> kg change per week over the last ~14 days (None if too little data)."""
    if len(weights) < 2:
        return None
    last = weights[-1]
    d1 = datetime.date.fromisoformat(last[0])
    base = None
    for d, kg in weights:
        if (d1 - datetime.date.fromisoformat(d)).days <= 14:
            base = (d, kg)
            break
    if not base or base[0] == last[0]:
        base = weights[0]
    days = (d1 - datetime.date.fromisoformat(base[0])).days
    if days < 3:
        return None
    return round((last[1] - base[1]) / days * 7, 2)
