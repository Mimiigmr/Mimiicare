"""Mimii - Telegram bot logic: onboarding, profile editing, logging, memory, products, media, callbacks."""
import datetime
import json
import random
import re
import time

from . import ai, calc, config, content, exdata, fancy, llm, media, memory, profile, safety, shelf, store, tg
from .ai import esc
from .ui import bar, card, ik, main_kb, say, web

MINOR_MSG = ("Ye bot sirf 18+ ke liye hai (AI part Google Gemini pe chalta hai aur uski terms mein under-18 allowed nahi). "
             "Isliye main aage help nahi kar paungi 🙏 Diet ya health ke liye parents/doctor se baat karna best hai. Data hatana ho to /deletedata.")
_FLOOD = {}

MENU = {"pani": "water", "meal": "meal", "workout": "workout", "weight": "weight", "photo": "photo", "care": "care",
        "report": "report", "settings": "settings", "exercises": "exercises", "progress": "progress",
        "products": "products", "memory": "memory"}
NEEDS_PLAN = {"water", "meal", "workout", "report", "diet", "plan", "progress"}


def hour_frac(u):
    n = store.now_local(u)
    return n.hour + n.minute / 60.0


def done_plan(u):
    return bool(u["profile"].get("plan"))


def tplan(u):
    return u["profile"].get("plan") or {"kcal": 1900, "protein": 120, "water": 3000, "goal": u["profile"].get("goal", "?"), "eta": "-"}


# ================================================================== entry point
def _blocked(uid):
    allowed = config.allowed_ids()
    return bool(allowed) and int(uid) not in allowed


def _throttled(uid):
    """Max MSG_PER_MIN messages / user / minute (a public bot must not let one person burn the free LLM quota)."""
    now = time.time()
    if len(_FLOOD) > 5000:
        _FLOOD.clear()
    q = _FLOOD.setdefault(uid, [])
    q[:] = [t for t in q if now - t < 60]
    q.append(now)
    lim = config.msg_per_min()
    if len(q) == lim + 1:
        tg.send(uid, "😭 slow down bestie, itna fast nahi. 1 min ruk ke phir bhej.")
    return len(q) > lim


def _oops(upd):
    try:
        if "callback_query" in upd:
            tg.answer_cb(upd["callback_query"]["id"], "Oops, ek baar fir try kar")
        else:
            m = upd.get("message") or {}
            if m.get("chat", {}).get("type") == "private":
                tg.send(m["chat"]["id"], "😵 oops, kuch glitch ho gaya. Ek baar fir bhej, nahi to /menu.")
    except Exception:  # noqa
        pass


def handle_update(upd):
    try:
        if "callback_query" in upd:
            uid = upd["callback_query"]["from"]["id"]
            if _blocked(uid):
                return
            with store.user_lock(uid):
                return on_callback(upd["callback_query"])
        if "message_reaction" in upd:
            r = upd["message_reaction"]
            if r.get("chat", {}).get("type") == "private" and r.get("user") and not _blocked(r["user"]["id"]):
                with store.user_lock(r["user"]["id"]):
                    u = store.load_user(r["user"]["id"], r["user"].get("first_name", ""))
                    try:
                        media.reaction(u, r)
                    finally:
                        store.save_user(u)
            return
        msg = upd.get("message") or {}
        if not msg or msg.get("chat", {}).get("type") != "private":
            return
        frm = msg.get("from", {})
        if _blocked(frm["id"]):
            tg.send(frm["id"], "Ye ek private bot hai.")
            return
        if _throttled(frm["id"]):
            return
        with store.user_lock(frm["id"]):
            u = store.load_user(frm["id"], frm.get("first_name", ""))
            uid = upd.get("update_id", 0)
            if uid and uid <= u.get("last_upd", 0):
                return   # Telegram retry of an update we already handled
            u["last_upd"] = uid
            if frm.get("first_name") and u["name"] in ("", "bro"):
                u["name"] = frm["first_name"]
            try:
                on_message(u, msg)
                try:
                    if memory.pending(u) >= 40:
                        memory.consolidate(u)
                except Exception as e:  # noqa
                    print("consolidate failed", e)
            finally:
                store.save_user(u)
    except Exception as e:  # never let Telegram see a 500 (it would retry forever)
        import traceback
        print("handle_update error:", e)
        traceback.print_exc()
        _oops(upd)


def on_message(u, msg):
    if u.get("minor"):                      # 18+ gate: no chat, no logging, only data deletion
        t0 = (msg.get("text") or "").strip().lower()
        if t0.startswith("/deletedata"):
            return ask_delete(u)
        return tg.send(u["id"], MINOR_MSG)
    hist = memory.recent(u["id"], 12)
    text = (msg.get("text") or "").strip()
    from_voice = False
    if not text:
        r = media.handle(u, msg)
        if not (r and r.get("text")):
            return
        text, from_voice = r["text"], True
        memory.log(u["id"], "u", "(voice) " + text)
    else:
        memory.log(u["id"], "u", text)
    if text.startswith("/") and not from_voice:
        return on_command(u, text)
    label = fancy.plain(text).lower()
    key = re.sub(r"[^a-z ]", "", label).strip()
    if key in MENU and not from_voice:
        u["state"] = {}
        return do_menu(u, MENU[key])
    if safety.eating_flag(text):
        u["state"] = {}
        return say(u, safety.ED_REPLY)
    if u["state"].get("step") and on_state(u, text, hist):
        return
    free_chat(u, text, hist, msg)


def on_command(u, text):
    cmd = text.split()[0].split("@")[0].lower()
    arg = text[len(text.split()[0]):].strip()
    if cmd in ("/start", "/restart"):
        return start(u)
    if cmd in ("/menu", "/help"):
        return say(u, help_text(), main_kb())
    if cmd == "/tz":
        return set_tz(u, arg)
    if cmd == "/undo":
        return show_undo(u)
    if cmd == "/deletedata":
        return ask_delete(u)
    if cmd == "/privacy":
        return say(u, privacy_text())
    if cmd == "/remember":
        if not arg:
            return say(u, "Aise: /remember mujhe dahi se allergy hai")
        memory.add_facts(u, [arg])
        return say(u, "🧠 Yaad rakh liya.")
    if cmd == "/forget":
        if not arg:
            return show_memory(u)
        n = memory.forget_text(u, arg)
        return say(u, "🧹 %d cheez bhula di." % n if n else "Aisa kuch yaad nahi tha.")
    if cmd == "/export":
        return do_export(u)
    if cmd == "/mode":
        return show_settings(u)
    if cmd in ("/stats", "/broadcast") and u["id"] in config.admin_ids():
        return admin_cmd(u, cmd, arg)
    alias = {"/plan": "plan", "/diet": "diet", "/workout": "workout", "/exercises": "exercises", "/care": "care",
             "/water": "water", "/weight": "weight", "/photo": "photo", "/report": "report", "/settings": "settings",
             "/meal": "meal", "/progress": "progress", "/products": "products", "/shelf": "products",
             "/routine": "routine", "/memory": "memory", "/profile": "profile", "/reminders": "reminders",
             "/measure": "measure"}
    if cmd in alias:
        u["state"] = {}
        return do_menu(u, alias[cmd])
    say(u, "Ye command nahi pata 😅 /menu dekh.")


def admin_cmd(u, cmd, arg):
    """Owner-only (ADMIN_IDS): /stats and /broadcast <text>."""
    ids = store.all_user_ids()
    if cmd == "/stats":
        done = 0
        for i in ids:
            try:
                if store.load_user(i)["profile"].get("plan"):
                    done += 1
            except Exception:  # noqa
                pass
        ls = llm.status()
        return say(u, "📊 Users: %d (plan bana: %d)\nStorage: %s | Scheduler: %s\nAI: %d keys x %d models, cooling %d | ok %d / fail %d" % (
            len(ids), done, store.backend(), "on" if config.scheduler_on() else "off", ls["keys"], len(ls["models"]), ls["cooling"], ls["ok"], ls["fail"]))
    if not arg:
        return say(u, "Aise: /broadcast sabko ye message")
    n = 0
    for i in ids:
        if tg.send(i, arg):
            n += 1
        time.sleep(0.05)
    say(u, "📣 %d users ko bheja." % n)


def help_text():
    return card("✨", "%s · tera gym + skin + hair bestie" % esc(config.bot_name()), [
        "Seedha likh ya bol: 'pani piya 500ml', '2 roti dal 3 egg khaya', '74.5 kg', 'gym done', 'mere paas Cetaphil face wash hai'.",
        "Photo, sticker, voice, GIF sab bhej, main dekh/sun leti hoon. Jo bataya sab yaad rakhti hoon 🧠",
        "",
        "/profile /plan /diet /workout /exercises /care /products /routine /memory /reminders /measure /report /settings",
        "/undo /tz /export /privacy /deletedata"])


def greeting(u):
    h = store.now_local(u).hour
    return "good morning ☀️" if 5 <= h < 12 else "good afternoon 🌤" if h < 17 else "good evening 🌆" if h < 21 else "late night vibes 🌙"


def privacy_text():
    return card("🔒", "Privacy", [
        "Store hota hai: profile, logs (meals/water/weight), products, photo ke Telegram file-ids, chat history aur memory.",
        "AI: text, voice aur photos jawab ke liye Google Gemini API ko jaate hain. Free tier pe Google data apne products improve karne ke liye use kar sakta hai (paid tier pe nahi).",
        "/export = poora data download. /deletedata = sab permanently delete.",
        "Main coach hoon, doctor nahi."])


def ask_delete(u):
    say(u, card("🗑", "Sab delete karna hai?", [
        "Profile, logs, weights, products, memory, chat history, sab permanently hat jayega. Undo nahi hoga.",
        "Telegram chat mein bheji photos/messages Telegram ke paas rehte hain, unhe wahan se delete kar sakte ho."]),
        ik([[("🗑 Haan, sab delete", "dd:yes"), ("↩ Nahi, rehne de", "dd:no")]]))


def _tzs(mins):
    return "UTC%s%d:%02d" % ("-" if mins < 0 else "+", abs(mins) // 60, abs(mins) % 60)


def set_tz(u, arg):
    m = re.match(r"^([+-]?)(\d{1,2})(?::(\d{2}))?$", arg.strip())
    if m and int(m.group(2)) <= 14:
        mins = int(m.group(2)) * 60 + int(m.group(3) or 0)
        u["tz"] = -mins if m.group(1) == "-" else mins
        return say(u, "🕐 Timezone set: %s. Ab reminders tumhare time pe aayenge ✅" % _tzs(u["tz"]))
    say(u, card("🕐", "Timezone", ["Abhi: %s" % _tzs(u.get("tz", 330)), "Neeche se chun ya type kar: /tz 5:30"]),
        ik([[("🇮🇳 India +5:30", "tz:330"), ("🇦🇪 UAE +4", "tz:240")], [("🇬🇧 UK 0", "tz:0"), ("🇺🇸 US East -5", "tz:-300")],
            [("🇺🇸 US West -8", "tz:-480"), ("🇦🇺 Sydney +10", "tz:600")]]))


# ================================================================== onboarding
def start(u):
    if u.get("minor"):
        return tg.send(u["id"], MINOR_MSG)
    name = esc(u["name"])
    if done_plan(u):
        d = store.day(u)
        return say(u, card("👋", "Welcome back, %s!" % name, [
            "%s ✨" % greeting(u), "🔥 streak: %d din  ·  💧 %s/%s ml aaj" % (ai.streak(u), d["water"], tplan(u)["water"]),
            "Bata aaj ka kya scene hai?"]), main_kb())
    u["state"] = {"step": "name"}
    say(u, ("Hey <b>%s</b>! %s ✨\n"
            "Main %s, teri gym + skin + hair + self-care bestie 🫶\n\n"
            "no cap, sab yaad rakhti hoon: meals, water, weight, products, sab. Bas chat kar, logging khud ho jayegi 💬\n\n"
            "⚡ <b>quick notes</b>\n"
            "• main coach hoon, doctor nahi (health issue = doctor first)\n"
            "• AI part Google Gemini pe chalta hai, text/photos wahan process hote hain. Kabhi bhi /deletedata se sab delete ho sakta hai\n"
            "• 18+ only  •  timezone default India (IST), alag ho to /tz\n\n"
            "Chal shuru karte hain. Tujhe <b>%s</b> bulau ya kuch aur? 👇") % (name, greeting(u), esc(config.bot_name()), name),
        ik([[("✅ %s chalega" % u["name"][:18], "ob:name:ok"), ("✏ Alag naam", "ob:name:edit")]]))


def ask_sex(u):
    u["state"] = {"step": "sex"}
    say(u, card("🧬", "Quick one, %s" % esc(u["name"]), ["Calories ka formula male/female ke liye alag hota hai, isliye puch raha/rahi hoon. Skip bhi kar sakte ho."]),
        ik([[("👦 Male", "ob:sex:m"), ("👧 Female", "ob:sex:f"), ("🫥 Skip", "ob:sex:x")]]))


def _target_date(today):
    try:
        td = datetime.date.fromisoformat(config.target_date()) if config.target_date() else None
    except ValueError:
        td = None
    return td if td and td > today else today + datetime.timedelta(weeks=16)


def on_state(u, text, hist=None):
    st = u["state"]
    step = st.get("step")
    t = text.strip()
    if step == "name_edit":
        n = re.sub(r"\s+", " ", t)[:24]
        if not n or n.startswith("/"):
            say(u, "Naam likh de (max 24 letters).")
            return True
        u["name"] = n
        ask_sex(u)
        return True
    if step in ("age", "h", "w"):
        ok, m = profile.apply(u, step, t)
        if not ok:
            if u.get("minor"):
                u["state"] = {}
                tg.send(u["id"], MINOR_MSG)
                return True
            say(u, m)
            return True
        nxt = {"age": ("h", "Height? (jaise 5.8, 1.72 m ya 172 cm)"),
               "h": ("w", "Abhi ka weight (kg)? Andaza nahi, subah khali pet machine pe dekh ke bata."),
               "w": ("goal", None)}[step]
        st["step"] = nxt[0]
        if nxt[0] == "goal":
            say(u, "Goal weight? Number bhej ya auto chun (safe pace, ~16 hafte ya TARGET_DATE tak).", ik([[("🎯 Safe max (auto)", "ob:goal:auto")]]))
        else:
            say(u, nxt[1])
        return True
    if step == "goal":
        ok, m = profile.apply(u, "goal", t)
        if not ok:
            say(u, "Number bhej ya auto daba.")
            return True
        ask_diet(u)
        return True
    if step == "meal":
        u["state"] = {}
        return meal_text(u, text, hist)
    if step == "weight":
        try:
            kg = float(t.lower().replace("kg", "").strip())
        except ValueError:
            say(u, "Sirf number bhej, jaise 74.5")
            return True
        u["state"] = {}
        log_weight(u, kg)
        return True
    if step == "prod_add":
        shelf.add_from_text(u, text, hist)
        return True
    if step == "pf":
        field = st.get("field")
        ok, m = profile.apply(u, field, t)
        say(u, ("✅ " if ok else "⚠ ") + esc(m))
        if ok:
            u["state"] = {}
            show_profile(u)
        return True
    if step == "photo":
        say(u, "Photo bhej (text nahi). Ya ❌ cancel: /menu")
        return True
    return False


def ask_diet(u):
    u["state"] = {"step": "diet"}
    say(u, card("🍽", "Khana kaisa hai?", ["Jo tum mostly khate ho, wahi chun."]), ik([[("🥗 Veg", "ob:diet:veg"), ("🍳 Veg + Egg", "ob:diet:vegegg")], [("🍗 Non-veg", "ob:diet:nonveg")]]))


def finish_onboarding(u):
    p = u["profile"]
    u["state"] = {}
    plan = profile.recompute(u, reset_days=True)
    if not u["weights"]:
        u["weights"].append([store.today_key(u), p["w"]])
    say(u, plan_card(u, "Plan ready, %s!" % esc(u["name"])), main_kb())
    say(u, "Ab kya dekhna hai?", ik([[("📋 Diet", "m:diet"), ("🏋 Workout plan", "m:workout")],
                                    [("🧪 Products add", "m:products"), ("🎬 Exercises", "m:exercises")]]))


def plan_card(u, title="Your plan"):
    p = u["profile"]
    pl = p["plan"]
    mode = pl.get("mode", "lose")
    if mode == "lose":
        head = "🎯 %s → %s kg  (~%s hafte, %s tak)" % (p["w"], pl["goal"], pl["weeks"], pl["eta"] or "-")
        speed = "safe speed ~%s kg/week" % pl["loss_wk"]
        foot = "Pehle 1-2 hafte 1-2 kg jaldi girta hai (paani), phir slow. Normal hai. /profile se kuch bhi edit kar sakte ho."
    elif mode == "gain":
        head = "🎯 %s → %s kg  (healthy gain, ~%s hafte)" % (p["w"], pl["goal"], pl["weeks"])
        speed = "slow & steady ~%s kg/week" % pl["gain_wk"]
        foot = "Weight-loss nahi, strength + healthy gain plan. /profile se kuch bhi edit kar sakte ho."
    else:
        head = "🎯 %s kg maintain (goal = abhi ka weight)" % p["w"]
        speed = "maintenance calories"
        foot = "Abhi deficit ki zarurat nahi. Muscle/strength pe focus. /profile se goal badal sakte ho."
    lines = [head, "🔥 %s kcal  ·  🥚 %sg protein" % (pl["kcal"], pl["protein"]), "💧 %.1f L  ·  👟 9k steps" % (pl["water"] / 1000.0),
             "BMI %s  ·  %s" % (pl["bmi"], speed)]
    if pl.get("goal_note"):
        lines.append("⚠ " + esc(pl["goal_note"]))
    return card("✨", title, lines, foot)


# ================================================================== menu screens
def do_menu(u, act):
    if act in NEEDS_PLAN and not done_plan(u):
        return start(u)
    {"water": show_water, "meal": ask_meal, "workout": show_workout, "weight": ask_weight, "photo": ask_photo,
     "care": show_care, "report": show_report, "settings": show_settings, "exercises": show_groups,
     "progress": show_progress, "diet": show_diet, "plan": show_plan, "products": shelf.show_products,
     "memory": show_memory, "profile": show_profile, "routine": shelf.show_routine, "reminders": show_reminders,
     "measure": show_measures, "undo": show_undo, "tz": lambda x: set_tz(x, "")}[act](u)


def show_plan(u):
    p = u["profile"]
    pl = p["plan"]
    say(u, plan_card(u, "Your plan") + "\n\n🔥 Streak: %s din" % ai.streak(u),
        ik([[("📋 Diet", "m:diet"), ("🏋 Workout", "m:workout")], [("✏ Profile edit", "m:profile")]]))


def show_diet(u):
    pl = u["profile"]["plan"]
    lines = []
    for n, f, k in content.DIET:
        lines.append("• %s: %s (%s)" % (n, f, k))
    lines.append("")
    lines += ["▫ " + s for s in content.DIET_SWAP]
    if u["profile"].get("allergy"):
        lines.append("⚠ Avoid (tune bataya): " + esc(u["profile"]["allergy"]))
    say(u, card("📋", "Din ka khana (~%s kcal)" % pl["kcal"], lines), ik([[("🍽 Meal log kar", "meal:ask")]]))


def show_water(u, edit=None):
    d = store.day(u)
    tgt = tplan(u)["water"]
    expected = tgt * max(0.0, min(1.0, (hour_frac(u) - 8) / 12.0))
    note = None
    if d["water"] < expected * 0.7:
        note = content.pick("water_low")
    elif d["water"] >= tgt:
        note = "✅ Target done, W!"
    text = card("💧", "Hydration", ["%s / %s ml" % (d["water"], tgt), bar(d["water"], tgt), note])
    kb = ik([[("+250", "w:250"), ("+500", "w:500"), ("+1 L", "w:1000"), ("↩ Undo", "w:undo")]])
    if edit:
        tg.edit(u["id"], edit, text, kb)
    else:
        say(u, text, kb)


def add_water(u, ml):
    d = store.day(u)
    if ml == "undo":
        d["water"] = max(0, d["water"] - d.get("lastw", 0))
        d["lastw"] = 0
    else:
        d["water"] += int(ml)
        d["lastw"] = int(ml)


def ask_meal(u):
    u["state"] = {"step": "meal"}
    say(u, card("🍽", "Kya khaya?", ["Likh de, jaise: 2 roti dal 3 egg (ya kcal ke saath: samosa 250 kcal).", "Photo bhi bhej do 📸"]))


def meal_text(u, text, hist=None):
    j = ai.understand(u, text, hist) if llm.enabled() else ai.regex_parse(text)
    m = j.get("meal") if isinstance(j, dict) else None
    if not m or not m.get("kcal"):
        m = ai.meal_from_text(text.lower())
    mk = re.search(r"(\d{2,4})\s*kcal", text.lower())
    if mk:
        m = {"items": text[:60], "kcal": int(mk.group(1)), "protein": (m or {}).get("protein", 0)}
    if not m:
        u["state"] = {"step": "meal"}
        return say(u, "Hmm samajh nahi aaya 😅 Kuch aisa likh: '2 roti dal paneer' ya 'samosa 250 kcal'.")
    d = store.day(u)
    d["meals"].append({"t": store.now_local(u).strftime("%H:%M"), "items": str(m.get("items", text))[:80],
                       "kcal": int(m.get("kcal", 0)), "protein": int(m.get("protein", 0) or 0)})
    d["kcal"] += int(m.get("kcal", 0))
    d["protein"] += int(m.get("protein", 0) or 0)
    pl = tplan(u)
    left = pl["kcal"] - d["kcal"]
    comment = j.get("reply") if isinstance(j, dict) and j.get("reply") else (
        content.pick("meal_junk") if any(w in text.lower() for w in ("samosa", "maggi", "pizza", "burger", "cold", "chips")) else content.pick("meal_ok"))
    say(u, card("🍽", "Logged ✅", [
        "%s: ~%s kcal · %sg protein" % (esc(str(m.get("items", ""))[:40]), m["kcal"], m.get("protein", 0)),
        "Aaj: %s/%s kcal  ·  %s/%sg protein" % (d["kcal"], pl["kcal"], d["protein"], pl["protein"]),
        "%s  %s kcal %s" % (bar(d["kcal"], pl["kcal"]), abs(left), "baaki" if left >= 0 else "zyada ⚠"), esc(comment)]))
    return True


def today_plan(u):
    p = u["profile"]
    gd = p.get("gymdays") or [0, 1, 3, 4]
    wd = store.now_local(u).weekday()
    split = exdata.split_for(p.get("days", 4))
    if wd in gd:
        return gd.index(wd), split[gd.index(wd) % len(split)]
    return None, None


def show_workout(u):
    idx, day = today_plan(u)
    if not day:
        return say(u, card("😴", "Rest day", ["Par bethna nahi: 8-10k steps + 5 min stretching.", "Kal ka plan dekhna hai?"]),
                   ik([[("📚 Exercise library", "m:exercises"), ("✅ Walk kiya", "wo:walk")]]))
    lines = []
    rows = []
    for eid in day["ex"]:
        e = exdata.by_id(eid)
        lines.append("• %s - %s" % (e["name"], e["sr"]))
        rows.append([(e["name"], "ex:id:" + eid)])
    lines.append("\nWarm-up 5 min, rest 60-90 sec har set ke beech.")
    kb = [[("✅ Ho gaya", "wo:done"), ("😴 Off", "wo:off")]] + rows
    w = web("?plan=1")
    if w:
        kb.insert(0, [tg.ib("🎬 Live dekho", web=w)])
    say(u, card("🏋", "Aaj: %s" % day["name"], lines), ik(kb))


def log_workout(u, name, mins=45):
    store.day(u)["workouts"].append({"name": name[:40], "mins": mins, "t": store.now_local(u).strftime("%H:%M")})


def ask_weight(u):
    u["state"] = {"step": "weight"}
    say(u, card("⚖", "Weight check", ["Weight bata (kg). Subah khali pet wala hi sahi hota hai."]))


def log_weight(u, kg):
    if not 35 <= kg <= 200:
        return say(u, "Ye weight sahi nahi lag raha. 35-200 kg ke beech bhej.")
    today = store.today_key(u)
    prev = [w for w in u["weights"] if w[0] != today]
    profile.set_weight(u, kg)
    lines = ["%s kg" % kg]
    if prev:
        lines[0] += " (%+.1f vs pichli baar)" % round(kg - prev[-1][1], 1)
    tr = calc.trend(u["weights"])
    if tr is not None:
        lines.append("Trend: %+.2f kg/week" % tr)
        mode = (u["profile"].get("plan") or {}).get("mode", "lose")
        if tr < -1.0:
            lines.append("⚠ Bohot tez gir raha hai. Kam khana nahi: target kcal pura kha, warna muscle jayega.")
        elif tr > 0.3 and mode == "lose":
            lines.append(content.pick("skip") + " Weekly trend upar hai, khana + steps check kar.")
    goal = u["profile"].get("goal")
    mode = (u["profile"].get("plan") or {}).get("mode", "lose")
    if goal and mode == "lose" and kg <= goal:
        lines.append("🎯 Goal done, W! Ab maintain kar, aur neeche mat ja.")
    elif goal and mode == "gain" and kg >= goal:
        lines.append("🎯 Goal reached! Ab maintain karte hain 💪")
    elif prev and kg > prev[-1][1] + 0.5 and mode == "lose":
        lines.append("1 din ka upar-neeche paani/namak se hota hai. Panic mat kar, hafte ka trend dekh.")
    say(u, card("⚖", "Weight logged", lines))


def ask_photo(u):
    u["state"] = {"step": "photo"}
    say(u, card("📸", "Photo time", ["Progress photo (front / side / back) ho to caption mein likh de, main pichli se compare karungi.",
                                     "Khana, product, ya kuch bhi bhej do, main dekh ke samajh lungi."]))


# ---------------------------------------------------------------- measurements
def log_measure(u, part, cm):
    part = esc(str(part).lower()[:20])
    today = store.today_key(u)
    prev = [m for m in u["measures"] if m[1] == part and m[0] != today]
    u["measures"] = [m for m in u["measures"] if not (m[0] == today and m[1] == part)] + [[today, part, round(float(cm), 1)]]
    msg = "📏 %s: %s cm" % (part, round(float(cm), 1))
    if prev:
        msg += " (%+.1f vs %s)" % (round(float(cm) - prev[-1][2], 1), prev[-1][0][5:])
    return msg


def show_measures(u):
    if not u["measures"]:
        return say(u, "📏 Abhi koi naap nahi. Aise bhej: 'waist 84 cm', 'chest 96', 'arm 31'. Mahine mein ek baar kaafi hai.")
    last = {}
    first = {}
    for d, part, cm in u["measures"]:
        first.setdefault(part, (d, cm))
        last[part] = (d, cm)
    lines = ["📏 Tere naap (cm):"]
    for part, (d, cm) in last.items():
        lines.append("• %s: %s (%+.1f since %s)" % (part, cm, cm - first[part][1], first[part][0][5:]))
    say(u, "\n".join(lines))


# ---------------------------------------------------------------- care
def care_key(cat, slot, item):
    return "%s.%s.%s" % (cat, slot, item)


def show_care(u, cat=None, slot=None, edit=None):
    if not cat:
        txt = "🧴 Kya dekhna hai?"
        kb = ik([[("🧴 Skin", "care:skin"), ("💇 Hair", "care:hair")], [("🦶 Body", "care:body"), ("😬 Face puffy fix", "care:puffy")],
                 [("🧪 Mere products", "pr:list"), ("📅 Aaj kya lagau", "pr:today")]])
        return tg.edit(u["id"], edit, txt, kb) if edit else say(u, txt, kb)
    if cat == "puffy":
        txt = ("😬 Face puffy/dull fix:\n• Namak aur packaged food kam\n• 3 L paani\n• 7-8 ghante neend\n• Subah thande paani ke chheente\n"
               "• Weight kam hone par chehra khud patla hota hai (4-6 hafte)\n• Sujan + dard ya aankhon ke neeche heavy ho to doctor")
        kb = ik([[("⬅ Back", "care:menu")]])
        return tg.edit(u["id"], edit, txt, kb) if edit else say(u, txt, kb)
    c = content.CARE[cat]
    d = store.day(u)
    if not slot:
        txt = "%s\n💡 %s" % (c["title"], random.choice(c["tips"]))
        rows = [[(lab, "care:%s:%s" % (cat, s))] for s, (lab, _) in c["slots"].items()]
        rows.append([("⬅ Back", "care:menu")])
        return tg.edit(u["id"], edit, txt, ik(rows)) if edit else say(u, txt, ik(rows))
    lab, items = c["slots"][slot]
    rows = []
    for key, name in items:
        on = d["care"].get(care_key(cat, slot, key))
        rows.append([("%s %s" % ("✅" if on else "⬜", name[:30]), "care:tick:%s:%s:%s" % (cat, slot, key))])
    rows.append([("✅ Sab ho gaya", "care:tick:%s:%s:all" % (cat, slot)), ("⬅ Back", "care:" + cat)])
    txt = "%s - %s\nTap karke tick kar:" % (c["title"], lab)
    return tg.edit(u["id"], edit, txt, ik(rows)) if edit else say(u, txt, ik(rows))


def tick_care(u, cat, slot, item):
    d = store.day(u)
    items = content.CARE[cat]["slots"][slot][1]
    if item == "all":
        for key, _ in items:
            d["care"][care_key(cat, slot, key)] = True
    else:
        k = care_key(cat, slot, item)
        if d["care"].get(k):
            d["care"].pop(k)
        else:
            d["care"][k] = True


# ---------------------------------------------------------------- exercises
def show_groups(u, edit=None):
    gs = exdata.groups()
    rows = [[("%s %s" % (g["emoji"], g["name"]), "ex:grp:" + g["id"]) for g in gs[i:i + 2]] for i in range(0, len(gs), 2)]
    w = web("?tab=lib")
    if w:
        rows.append([tg.ib("🎬 Live animation library", web=w)])
    txt = "🎬 Kaunsa body part?"
    return tg.edit(u["id"], edit, txt, ik(rows)) if edit else say(u, txt, ik(rows))


def show_group(u, gid, edit=None):
    rows = [[(e["name"], "ex:id:" + e["id"])] for e in exdata.in_group(gid)]
    rows.append([("⬅ Back", "ex:menu")])
    g = [x for x in exdata.groups() if x["id"] == gid][0]
    tg.edit(u["id"], edit, "%s %s - exercise chun:" % (g["emoji"], g["name"]), ik(rows)) if edit else say(u, "%s %s:" % (g["emoji"], g["name"]), ik(rows))


def show_exercise(u, eid, edit=None):
    e = exdata.by_id(eid)
    if not e:
        return
    lines = ["%s (%s)" % (e["name"], e["equip"]), "🎯 %s" % e["muscles"], "📌 %s" % e["sr"], ""]
    lines += ["%d. %s" % (i + 1, s) for i, s in enumerate(e["steps"])]
    lines += ["", "💡 " + e["tips"][0], "🚫 " + e["mistakes"][0]]
    rows = []
    w = web("?ex=" + eid)
    if w:
        rows.append([tg.ib("🎬 Live dekho", web=w)])
    rows.append([("⬅ Back", "ex:grp:" + e["group"])])
    tg.edit(u["id"], edit, "\n".join(lines), ik(rows)) if edit else say(u, "\n".join(lines), ik(rows))


# ---------------------------------------------------------------- report / progress
def show_report(u):
    tg.typing(u["id"])
    say(u, ai.daily_report(u), ik([[tg.ib("📈 Full progress", web=web("?tab=me"))]]) if web() else None)


def show_progress(u):
    ws = u["weights"]
    if not ws:
        return say(u, "Abhi weight log nahi hai. ⚖ Weight daba.")
    first, last = ws[0], ws[-1]
    tr = calc.trend(ws)
    lines = ["📈 %s → %s kg (%+.1f)" % (first[1], last[1], last[1] - first[1])]
    if tr is not None:
        lines.append("Trend %+.2f kg/week" % tr)
    lines.append("Photos: %d | Products: %d | Streak: %d din" % (len(u["photos"]), len(shelf.active(u)), ai.streak(u)))
    say(u, "\n".join(lines), ik([[tg.ib("📈 Chart dekh", web=web("?tab=me"))]]) if web() else None)


# ================================================================== profile (everything editable)
def show_profile(u, edit=None):
    txt = card("✏", "Tera profile", [esc(profile.summary(u)), "", "Kuch bhi edit kar sakte ho 👇"])
    f = profile.FIELDS
    rows = [[("✏ " + profile.LABEL[k], "pf:" + k) for k in f[i:i + 2]] for i in range(0, len(f), 2)]
    tg.edit(u["id"], edit, txt, ik(rows)) if edit else say(u, txt, ik(rows))


def pf_prompt(u, field):
    if field == "diet":
        return say(u, "Diet chun:", ik([[("🥗 Veg", "pf:set:diet:veg"), ("🍳 Veg + Egg", "pf:set:diet:vegegg"), ("🍗 Non-veg", "pf:set:diet:nonveg")]]))
    if field == "sex":
        return say(u, "Gender chun:", ik([[("👦 Male", "pf:set:sex:m"), ("👧 Female", "pf:set:sex:f"), ("🫥 Other", "pf:set:sex:x")]]))
    if field == "days":
        return say(u, "Gym kitne din/week?", ik([[("3", "pf:set:days:3"), ("4", "pf:set:days:4"), ("5", "pf:set:days:5")]]))
    if field == "skin":
        return say(u, "Skin type?", ik([[(s.title(), "pf:set:skin:" + s) for s in profile.SKIN[:3]], [(s.title(), "pf:set:skin:" + s) for s in profile.SKIN[3:]]]))
    if field == "hair":
        return say(u, "Hair type?", ik([[(s.title(), "pf:set:hair:" + s.split()[0]) for s in profile.HAIR[:3]], [(s.title(), "pf:set:hair:" + s.split()[0]) for s in profile.HAIR[3:]]]))
    u["state"] = {"step": "pf", "field": field}
    hint = {"name": "Naya naam?", "age": "Umar? (18+)", "h": "Height? (5.8, 1.72 m ya 172)", "w": "Weight (kg)?", "goal": "Goal weight (kg)?",
            "allergy": "Kis cheez se allergy / kya avoid karna hai? ('-' likh ke clear)"}[field]
    say(u, hint)


# ================================================================== memory
def show_memory(u, edit=None):
    facts = u["facts"][-15:]
    n = len(u["facts"])
    lines = ["🧠 Mujhe yaad hai (%d baatein, %d messages):" % (n, memory.total(u["id"]))]
    if facts:
        lines += ["%d. %s" % (i + 1, esc(f["x"])) for i, f in enumerate(facts)]
        if n > 15:
            lines.append("... aur %d purani" % (n - 15))
    else:
        lines.append("Abhi kuch khaas nahi. Bata: 'yaad rakh mujhe dahi se allergy hai'.")
    rows = [[("🗑 %d" % (i + 1), "mem:del:%d" % f["id"]) for i, f in enumerate(facts)][j:j + 5] for j in range(0, len(facts), 5)]
    rows.append([("📜 Summary", "mem:sum"), ("📤 Export", "mem:export")])
    rows.append([("🧹 Sab bhula do", "mem:all")])
    tg.edit(u["id"], edit, "\n".join(lines), ik(rows)) if edit else say(u, "\n".join(lines), ik(rows))


def do_export(u):
    data = memory.export_all(u)
    raw = json.dumps(data, ensure_ascii=False, indent=1, default=str).encode()
    ok = tg.send_document(u["id"], "mimii-data-%s.json" % store.today_key(u), raw, "Tera poora data (chat, logs, products, facts).")
    if not ok:
        say(u, "Export nahi ho paya, thodi der baad try kar.")


# ================================================================== custom reminders
def add_custom(u, r):
    text = str(r.get("text") or "").strip()[:140]
    if not text:
        return None
    item = {"id": store.next_id(u), "text": text, "at": None, "daily": None}
    now = store.now_local(u)
    if r.get("daily") and re.match(r"^\d{1,2}:\d{2}$", str(r["daily"])):
        h, m = map(int, r["daily"].split(":"))
        item["daily"] = "%02d:%02d" % (h, m)
    else:
        local = None
        if r.get("at"):
            try:
                local = datetime.datetime.strptime(str(r["at"])[:16], "%Y-%m-%d %H:%M")
            except ValueError:
                local = None
        if not local and r.get("hhmm"):
            h, m = map(int, r["hhmm"].split(":"))
            local = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if local <= now:
                local += datetime.timedelta(days=1)
        if not local:
            return None
        utc = local - datetime.timedelta(minutes=u.get("tz", 330))
        item["at"] = utc.replace(tzinfo=datetime.timezone.utc).timestamp()
    u["custom"].append(item)
    u["custom"] = u["custom"][-40:]
    return item


def show_reminders(u, edit=None):
    items = u["custom"]
    if not items:
        txt = card("⏰", "Reminders", ["Koi custom reminder nahi. Bol: 'kal 6 baje gym bag yaad dila' ya 'roz 10 baje creatine yaad dila'."])
        return tg.edit(u["id"], edit, txt) if edit else say(u, txt)
    lines = []
    rows = []
    for it in items:
        when = ("roz " + it["daily"]) if it.get("daily") else store.utc_from_ts(it["at"] + u.get("tz", 330) * 60).strftime("%d %b %H:%M")
        lines.append("• %s - %s" % (when, esc(it["text"])))
        rows.append([("🗑 " + it["text"][:24], "cr:del:%d" % it["id"])])
    txt = card("⏰", "Tere reminders (%s)" % _tzs(u.get("tz", 330)), lines)
    tg.edit(u["id"], edit, txt, ik(rows)) if edit else say(u, txt, ik(rows))


# ================================================================== settings
def show_settings(u, edit=None):
    on = u["rem"]["on"]
    names = {"water": "💧 Pani", "meals": "🍽 Meals", "workout": "🏋 Gym", "care": "🧴 Care", "sleep": "😴 Sleep",
             "weigh": "⚖ Weigh-in", "report": "📊 Report", "products": "🧪 Products"}
    items = list(names.items())
    rows = [[("%s %s" % ("✅" if on.get(k, True) else "❌", v), "set:rem:" + k) for k, v in items[i:i + 2]] for i in range(0, len(items), 2)]
    rows.append([("%s Roast" % ("🔘" if u["mode"] == "roast" else "⚪"), "set:mode:roast"),
                 ("%s Sweet" % ("🔘" if u["mode"] == "sweet" else "⚪"), "set:mode:sweet"),
                 ("%s Strict" % ("🔘" if u["mode"] == "strict" else "⚪"), "set:mode:strict")])
    rows.append([("✏ Profile edit", "m:profile"), ("⏰ Mere reminders", "m:reminders")])
    rows.append([("📏 Naap", "m:measure"), ("🔄 Plan dobara", "set:reset")])
    rows.append([("↩ Undo", "m:undo"), ("🕐 Timezone", "m:tz")])
    txt = card("⚙", "Settings", ["Reminders on/off + %s ka mood 👇" % esc(config.bot_name())])
    tg.edit(u["id"], edit, txt, ik(rows)) if edit else say(u, txt, ik(rows))


# ================================================================== free chat (AI)
PROFILE_MAP = {"name": "name", "age": "age", "h_cm": "h", "goal": "goal", "diet": "diet", "days": "days", "skin": "skin", "hair": "hair", "allergy": "allergy"}


def free_chat(u, text, hist, msg=None):
    tg.typing(u["id"])
    j = ai.understand(u, text, hist)
    it = j.get("intent", "chat")
    d = store.day(u)
    lines = []
    new_facts = memory.add_facts(u, j.get("remember"))
    ok_react = None
    if it == "product_add" and j.get("products"):
        res = shelf.add(u, j["products"])
        if res:
            return shelf.announce(u, res, j.get("reply"))
    elif it == "product_use":
        p = shelf.find(u, j.get("product_name") or text)
        if p:
            shelf.mark_used(u, p)
            lines.append("✅ %s use noted" % esc(p["name"]))
            ok_react = "👍"
        else:
            lines.append("Ye product shelf mein nahi mila. Pehle add kar: 🧪 Products.")
    elif it == "product_remove":
        p = shelf.find(u, j.get("product_name") or text)
        if p:
            p["status"] = "finished"
            lines.append("🏁 %s shelf se hata diya" % esc(p["name"]))
    elif it == "profile" and j.get("profile"):
        done = []
        for k, v in (j["profile"] or {}).items():
            f = PROFILE_MAP.get(k)
            if f and v not in (None, "", 0):
                ok, m = profile.apply(u, f, v)
                done.append(("✅ " if ok else "⚠ ") + m)
        lines += [esc(x) for x in done]
    elif it == "reminder" and j.get("reminder"):
        item = add_custom(u, j["reminder"])
        if item:
            when = ("roz " + item["daily"]) if item.get("daily") else store.utc_from_ts(item["at"] + u.get("tz", 330) * 60).strftime("%d %b %H:%M")
            lines.append("⏰ Reminder set: %s ke liye %s (%s)" % (when, esc(item["text"]), _tzs(u.get("tz", 330))))
        else:
            lines.append("Time samajh nahi aaya 😅 Aise bol: 'kal 6 baje gym bag yaad dila'.")
    elif it == "measure" and (j.get("measure") or {}).get("cm"):
        lines.append(log_measure(u, j["measure"].get("part") or "waist", j["measure"]["cm"]))
    elif it == "forget":
        n = memory.forget_text(u, j.get("forget") or text)
        lines.append("🧹 %d baat bhula di." % n if n else "Aisa kuch yaad nahi tha.")
    elif it == "water" and j.get("water_ml"):
        add_water(u, int(j["water_ml"]))
        lines.append("💧 +%s ml → %s/%s" % (int(j["water_ml"]), d["water"], tplan(u)["water"]))
        ok_react = "👍"
    elif it == "meal" and (j.get("meal") or {}).get("kcal"):
        m = j["meal"]
        d["meals"].append({"t": store.now_local(u).strftime("%H:%M"), "items": str(m.get("items", text))[:80],
                           "kcal": int(m["kcal"]), "protein": int(m.get("protein", 0) or 0)})
        d["kcal"] += int(m["kcal"])
        d["protein"] += int(m.get("protein", 0) or 0)
        lines.append("🍽 ~%s kcal | %sg protein → aaj %s/%s kcal" % (m["kcal"], m.get("protein", 0), d["kcal"], tplan(u)["kcal"]))
    elif it == "weight" and j.get("weight"):
        try:
            kg = float(j["weight"])
        except (TypeError, ValueError):
            kg = None
        if kg:
            return log_weight(u, kg)
    elif it == "workout":
        w = j.get("workout") or {}
        log_workout(u, w.get("name") or text, int(w.get("mins") or 45))
        lines.append("🏋 Workout logged ✅")
        ok_react = "🔥"
    elif it == "sleep" and j.get("sleep_h"):
        d["sleep"] = float(j["sleep_h"])
        lines.append("😴 Sleep %s hr logged" % d["sleep"])
        if d["sleep"] < 6:
            lines.append("6 se kam? Face puffy ka ek kaaran yahi hai.")
    elif it == "note":
        d["notes"].append(text[:100])
    reply = j.get("reply")
    if reply:
        lines.append(esc(reply))
    elif not lines or it == "chat":
        if llm.enabled():
            r = ai.reply_for(u, text, hist)
            lines.append(esc(r) if r else "brain thoda lag kar raha 😵 thodi der baad try kar.")
        elif not lines:
            lines.append("Menu se kuch chun ya seedha likh: 'pani piya 500ml', '2 roti dal khaya', '74 kg', 'mere paas X shampoo hai'. (AI key lagegi to baatein bhi karungi.)")
    if new_facts:
        lines.append("🧠 yaad rakha: %s" % esc(new_facts[0][:80]))
    if safety.medical_flag(text) and u.get("med_note_d") != store.today_key(u):
        lines.append(safety.MED_NOTE)
        u["med_note_d"] = store.today_key(u)
    say(u, "\n".join(lines))
    if ok_react and msg and msg.get("message_id"):
        tg.react(u["id"], msg["message_id"], ok_react)


# ================================================================== undo
def show_undo(u, edit=None):
    d = store.day(u)
    rows = []
    for i, m in list(enumerate(d["meals"]))[-3:]:
        rows.append([("🗑 Meal: %s (%s kcal)" % (m["items"][:18], m["kcal"]), "un:meal:%d" % i)])
    for i, w in list(enumerate(d["workouts"]))[-3:]:
        rows.append([("🗑 Workout: %s" % w["name"][:22], "un:wo:%d" % i)])
    if d.get("lastw"):
        rows.append([("↩ Last water (+%s ml)" % d["lastw"], "un:water")])
    if d.get("sleep"):
        rows.append([("🗑 Sleep %s hr" % d["sleep"], "un:sleep")])
    if u["weights"]:
        last = u["weights"][-1]
        rows.append([("🗑 Last weight %s kg (%s)" % (last[1], last[0][5:]), "un:w")])
    if not rows:
        txt = card("↩", "Undo", ["Aaj hataane layak kuch nahi."])
        return tg.edit(u["id"], edit, txt) if edit else say(u, txt)
    txt = card("↩", "Undo", ["Kya hataana hai? (aaj ki entries + last weight)"])
    tg.edit(u["id"], edit, txt, ik(rows)) if edit else say(u, txt, ik(rows))


def do_undo(u, what, idx=None):
    d = store.day(u)
    if what == "meal" and idx is not None and 0 <= idx < len(d["meals"]):
        m = d["meals"].pop(idx)
        d["kcal"] = max(0, d["kcal"] - int(m.get("kcal", 0)))
        d["protein"] = max(0, d["protein"] - int(m.get("protein", 0)))
    elif what == "wo" and idx is not None and 0 <= idx < len(d["workouts"]):
        d["workouts"].pop(idx)
    elif what == "water":
        add_water(u, "undo")
    elif what == "sleep":
        d["sleep"] = None
    elif what == "w" and u["weights"]:
        u["weights"].pop()
        if u["weights"]:
            u["profile"]["w"] = u["weights"][-1][1]
            profile.recompute(u)


# ================================================================== callbacks
def on_callback(cb):
    data = cb.get("data", "")
    msg = cb.get("message") or {}
    mid = msg.get("message_id")
    frm = cb["from"]
    u = store.load_user(frm["id"], frm.get("first_name", ""))
    toast = ""
    try:
        toast = route_callback(u, data, mid) or ""
    except Exception as e:
        import traceback
        print("callback error", data, e)
        traceback.print_exc()
    finally:
        store.save_user(u)
    tg.answer_cb(cb["id"], toast)


def route_callback(u, data, mid):
    a = data.split(":")
    k = a[0]
    if k == "tz":
        u["tz"] = int(a[1])
        say(u, "🕐 Timezone set: %s. Reminders ab tumhare time pe aayenge ✅" % _tzs(u["tz"]))
        return "Saved"
    if k == "un":
        do_undo(u, a[1], int(a[2]) if len(a) > 2 else None)
        show_undo(u, edit=mid)
        return "Removed"
    if k == "dd":
        if a[1] == "yes":
            store.wipe_user(u)
            tg.edit(u["id"], mid, "✅ Done. Tumhara saara data delete ho gaya. Kabhi wapas aana ho to /start 🫶")
            return "Deleted"
        tg.edit(u["id"], mid, "Cool, kuch delete nahi hua 🫶")
        return ""
    if k == "ob":
        if a[1] == "name":
            if a[2] == "ok":
                ask_sex(u)
            else:
                u["state"] = {"step": "name_edit"}
                say(u, "Theek hai, kya naam se bulau? Likh de ✍️")
            return ""
        if a[1] == "sex":
            profile.apply(u, "sex", a[2])
            u["state"] = {"step": "age"}
            say(u, card("🎂", "Age?", ["Umar kitni hai? (18+)"]))
            return ""
        if a[1] == "goal":
            p = u["profile"]
            today = store.now_local(u).date()
            weeks = max(4, (_target_date(today) - today).days // 7)
            g = max(p["w"] - 0.6 * weeks, 22.0 * (p["h"] / 100.0) ** 2)
            g = min(round(g * 2) / 2.0, p["w"])
            if calc.bmi(p["w"], p["h"]) < 18.5:           # underweight: never auto-pick a loss goal
                g = max(round(calc.healthy_min(p["h"]) * 2) / 2.0, p["w"])
            profile.apply(u, "goal", g)
            ask_diet(u)
            return "Goal %s kg" % g
        if a[1] == "diet":
            profile.apply(u, "diet", a[2])
            u["state"] = {"step": "days"}
            say(u, "Hafte mein gym kitne din?", ik([[("3", "ob:days:3"), ("4", "ob:days:4"), ("5", "ob:days:5")]]))
            return ""
        if a[1] == "days":
            profile.apply(u, "days", a[2])
            u["state"] = {"step": "skin"}
            say(u, "Skin type? (skip bhi kar sakte ho)", ik([[(s.title(), "ob:skin:" + s) for s in profile.SKIN[:3]],
                                                                [(s.title(), "ob:skin:" + s) for s in profile.SKIN[3:]] + [("⏭ Skip", "ob:skin:-")]]))
            return ""
        if a[1] == "skin":
            if a[2] != "-":
                profile.apply(u, "skin", a[2])
            u["state"] = {"step": "hair"}
            say(u, "Hair type?", ik([[(s.title(), "ob:hair:" + s.split()[0]) for s in profile.HAIR[:3]],
                                    [(s.title(), "ob:hair:" + s.split()[0]) for s in profile.HAIR[3:]] + [("⏭ Skip", "ob:hair:-")]]))
            return ""
        if a[1] == "hair":
            if a[2] != "-":
                profile.apply(u, "hair", a[2])
            finish_onboarding(u)
            return "Ready!"
    if k == "m":
        do_menu(u, a[1])
        return ""
    if k == "w":
        add_water(u, "undo" if a[1] == "undo" else int(a[1]))
        show_water(u, edit=mid)
        return "Done"
    if k == "meal" and a[1] == "ask":
        ask_meal(u)
        return ""
    if k == "wo":
        if a[1] == "going":
            say(u, "let's gooo 💪 wapas aake ✅ daba dena.", ik([[("✅ Ho gaya", "wo:done"), ("🎬 Plan", "wo:plan")]]))
        elif a[1] == "plan":
            show_workout(u)
        elif a[1] == "done":
            idx, day = today_plan(u)
            log_workout(u, day["name"] if day else "Workout")
            say(u, "✅ Logged. " + content.pick("done"))
        elif a[1] == "walk":
            log_workout(u, "Walk", 30)
            say(u, "✅ Walk logged.")
        elif a[1] == "off":
            store.day(u)["notes"].append("workout off")
            say(u, "Theek hai, par kal compensate karna. Aaj 8k steps to banta hai.")
        elif a[1] == "skip":
            store.day(u)["notes"].append("workout skipped")
            say(u, content.pick("skip"))
        return ""
    if k == "care":
        if a[1] == "tick":
            tick_care(u, a[2], a[3], a[4])
            show_care(u, a[2], a[3], edit=mid)
            return "Done"
        if a[1] == "menu":
            show_care(u, edit=mid)
        elif len(a) == 2:
            show_care(u, a[1], edit=mid)
        else:
            show_care(u, a[1], a[2], edit=mid)
        return ""
    if k == "ex":
        if a[1] == "menu":
            show_groups(u, edit=mid)
        elif a[1] == "grp":
            show_group(u, a[2], edit=mid)
        elif a[1] == "id":
            show_exercise(u, a[2], edit=mid)
        return ""
    if k == "pr":
        return shelf.handle_cb(u, a, mid)
    if k == "pf":
        if a[1] == "set":
            ok, m = profile.apply(u, a[2], a[3])
            say(u, ("✅ " if ok else "⚠ ") + esc(m))
            show_profile(u)
            return "Saved"
        pf_prompt(u, a[1])
        return ""
    if k == "mem":
        if a[1] == "del":
            memory.forget_id(u, int(a[2]))
            show_memory(u, edit=mid)
            return "Bhula diya"
        if a[1] == "sum":
            say(u, "📜 " + (esc(u["summary"]) if u["summary"] else "Abhi summary nahi bani. Thodi aur baat kar, main khud bana lungi."))
        elif a[1] == "export":
            do_export(u)
        elif a[1] == "all":
            tg.edit(u["id"], mid, "Pakka? Saare facts + summary mit jayenge. Purani chat history search mein rahegi. Sab kuch hatana ho to /deletedata.",
                    ik([[("🧹 Haan, bhula do", "mem:allok"), ("⬅ Nahi", "mem:back")]]))
        elif a[1] == "allok":
            for f in u["facts"]:
                memory._remember_forgotten(u, memory._tokens(f["x"]))
            u["facts"], u["summary"] = [], ""
            show_memory(u, edit=mid)
            return "Bhula diya"
        elif a[1] == "back":
            show_memory(u, edit=mid)
        return ""
    if k == "cr":
        if a[1] == "del":
            u["custom"] = [c for c in u["custom"] if c["id"] != int(a[2])]
            show_reminders(u, edit=mid)
            return "Removed"
    if k == "rem":
        key = a[2]
        if a[1] == "later":
            u["rem"]["snooze"].append([time.time() + 1800, key])
            return "30 min baad yaad dilaungi"
        if a[1] == "skip":
            store.day(u)["notes"].append("skipped " + key)
            say(u, content.pick("skip"))
        return ""
    if k == "sleep":
        say(u, "gn 🌙 subah bata kitne ghante sleep mili (jaise '7 hr')." if a[1] == "ok" else "Phone rakh de and sleep. Kal ka face tum hi bhugtoge 😭")
        return ""
    if k == "weigh":
        ask_weight(u)
        return ""
    if k == "set":
        if a[1] == "rem":
            u["rem"]["on"][a[2]] = not u["rem"]["on"].get(a[2], True)
        elif a[1] == "mode":
            u["mode"] = a[2]
        elif a[1] == "reset":
            say(u, "Chal dobara setup karte hain ✨")
            ask_sex(u)
            return ""
        show_settings(u, edit=mid)
        return "Saved"
    return ""
