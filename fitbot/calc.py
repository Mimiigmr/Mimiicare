"""Body maths + safe targets. Hard safety rails live here (calorie floor, max loss per week, no deficit for
underweight users, maintenance when there is nothing to lose)."""
import datetime

MAX_LOSS_KG_WEEK = 0.8   # never plan faster than this
GAIN_KG_WEEK = 0.25      # relaxed lean-gain speed
MIN_KCAL = 1800          # male floor (kept for old code / tests)
FLOOR = {"m": 1800, "f": 1400, "x": 1600}   # never plan a deficit below this
BMR_OFFSET = {"m": 5, "f": -161, "x": -78}   # Mifflin-St Jeor; 'x' = average of both
ACT = {"low": 1.2, "light": 1.375, "mod": 1.55, "high": 1.725}


def bmi(w, h):
    return round(w / ((h / 100.0) ** 2), 1)


def healthy_min(h):
    """Lowest weight we are willing to target (BMI 19.5)."""
    return round(19.5 * (h / 100.0) ** 2, 1)


def bmr(w, h, age, sex="m"):
    return 10 * w + 6.25 * h - 5 * age + BMR_OFFSET.get(sex, BMR_OFFSET["x"])


def make_plan(p, today=None):
    """p: profile dict with w, h, age, goal, sex (m/f/x), act, days.
    Returns the plan incl. mode: 'lose' | 'maintain' | 'gain'."""
    w, h, age = float(p["w"]), float(p["h"]), int(p.get("age", 25))
    sex = p.get("sex") if p.get("sex") in BMR_OFFSET else "x"
    goal = float(p.get("goal") or w)
    cur_bmi = bmi(w, h)
    floor_w = healthy_min(h)
    notes = []

    # ---- decide the mode (safety first)
    if age < 18:
        mode = "maintain"
    elif cur_bmi < 18.5:
        mode = "gain"
        if goal < floor_w:
            goal = floor_w
        notes.append("BMI %.1f healthy range se neeche hai, to weight-loss nahi, healthy gain/maintain plan bana raha hoon. Ek baar doctor ya dietitian se check zaroor karwa le." % cur_bmi)
        if cur_bmi < 16:
            notes.append("BMI kaafi kam hai, diet badalne se pehle doctor se milna zaroori hai.")
    elif goal > w + 0.5:
        mode = "gain"
    elif goal >= w - 0.5:
        mode = "maintain"
        goal = w
    else:
        mode = "lose"
        if goal < floor_w:
            goal = floor_w
            notes.append("goal bohot low tha, healthy minimum %.1f kg pe set kiya" % floor_w)
            if goal >= w - 0.5:
                mode, goal = "maintain", w
    tdee = bmr(w, h, age, sex) * ACT.get(p.get("act", "light"), 1.375)

    # ---- calories
    loss_wk = gain_wk = 0.0
    to_lose = max(0.0, w - goal) if mode == "lose" else 0.0
    to_gain = max(0.0, goal - w) if mode == "gain" else 0.0
    if mode == "lose":
        deficit = 500 if to_lose >= 3 else 300
        kcal = max(FLOOR[sex], round((tdee - deficit) / 50.0) * 50)
        real_deficit = max(0, tdee - kcal)
        loss_wk = min(MAX_LOSS_KG_WEEK, real_deficit * 7 / 7700.0 + 0.1)   # +0.1: steps/gym extra
        weeks = int(round(to_lose / loss_wk)) if loss_wk > 0 else 0
    elif mode == "gain":
        kcal = round((tdee + 300) / 50.0) * 50
        gain_wk = GAIN_KG_WEEK
        weeks = int(round(to_gain / gain_wk)) if to_gain > 0 else 0
    else:
        kcal = round(tdee / 50.0) * 50
        weeks = 0
    today = today or datetime.date.today()
    eta = (today + datetime.timedelta(weeks=weeks)).isoformat() if weeks else None
    return {
        "mode": mode, "bmi": cur_bmi, "bmr": round(bmr(w, h, age, sex)), "tdee": round(tdee), "kcal": int(kcal),
        "protein": int(round(w * 1.7 / 5.0) * 5), "water": int(min(4000, max(2500, round(w * 40 / 250.0) * 250))),
        "steps": 9000, "loss_wk": round(loss_wk, 2), "gain_wk": round(gain_wk, 2), "weeks": weeks, "eta": eta,
        "goal": round(goal, 1), "goal_note": " ".join(notes), "to_lose": round(to_lose, 1), "to_gain": round(to_gain, 1),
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
