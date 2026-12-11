"""Offline end-to-end test: fake Telegram, fake storage, fake LLM. Run: python3 tests/smoke.py"""
import os, sys, json, time, hmac, hashlib, urllib.parse, datetime, re, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update({"BOT_TOKEN": "123:TEST", "BASE_URL": "https://demo.example.app", "CRON_SECRET": "s", "LLM_API_KEY": "fake", "MSG_PER_MIN": "1000"})
from fitbot import tg, bot, store, reminders, webapi, fancy, calc, ai, content, llm, memory, shelf, profile, media, voice, config

OUT, DOCS = [], []
def fake_call(method, **p):
    OUT.append((method, p)); return {"ok": True, "message_id": 1}
tg.call = fake_call
tg.send_document = lambda cid, name, data, cap="": DOCS.append((name, data)) or True
FILES = {"food": (b"FOOD", "image/jpeg"), "body": (b"BODY", "image/jpeg"), "body0": (b"BODY0", "image/jpeg"), "prod": (b"PRODUCT", "image/jpeg"),
         "stick": (b"STICK", "image/webp"), "thumb": (b"THUMB", "image/jpeg"), "voice": (b"OGG", "audio/ogg")}
tg.get_file = lambda fid: FILES.get(fid, (None, None))

LLM_ON = [True]; SYSTEMS = []
llm.enabled = lambda: LLM_ON[0]
llm.can_hear = lambda: LLM_ON[0]
llm.hear = lambda data, mime, prompt: "pani piya 500 ml"
def J(o): return json.dumps(o)
def fake_chat(system, user, images=None, history=None, json_mode=False, max_tokens=900, temperature=0.8):
    SYSTEMS.append(system)
    if "memory manager" in system:
        return J({"summary": "User weight loss pe hai, dahi se allergy.", "facts": ["Exam 12 Dec ko hai"]})
    if "ek reminder bhejni hai" in system:
        return "Fake AI reminder 💧"
    if "Mera routine bana" in user:
        return J({"am": [{"step": "cleanse", "product": "Cetaphil Cleanser", "note": "30 sec"}], "pm": [{"step": "serum", "product": "Niacinamide Serum", "note": "3 boond"}],
                  "weekly": [{"day": "Sun", "what": "hair oil", "product": "Amla Oil"}], "warnings": ["Niacinamide dheere shuru karo"], "missing": ["Sunscreen"]})
    if user == "Image dekh.":
        blob = images[-1][0]
        if blob == b"FOOD": return J({"type": "food", "summary": "dal chawal plate", "reply": "Theek hai.", "meal": {"items": "dal chawal", "kcal": 550, "protein": 18}})
        if blob == b"PRODUCT": return J({"type": "product", "summary": "Niacinamide serum bottle", "reply": "Naya active hai, dheere.", "products": [{"name": "Niacinamide Serum", "brand": "Minimalist", "cat": "face", "kind": "serum", "when": "pm"}]})
        if blob.startswith(b"BODY"): return J({"type": "body", "summary": "front photo", "face": "thoda puffy", "change": "pichli se halka farak" if len(images) == 2 else None, "tip": "Paani", "roast": "Bahane band"})
        if blob == b"THUMB": return J({"type": "other", "summary": "gym selfie", "reply": "Mast frame."})
        return J({"type": "other", "summary": "random", "reply": "Dekh liya."})
    if user == "Sticker aaya.":
        return J({"summary": "thaka hua sticker", "reply": "Thak gaya lagta hai, so ja.", "mood": "tired"})
    if user == "Aaj ka report": return "Report line."
    if user == "Reminder likh.": return "x"
    t = user.lower()
    if "mere paas" in t and "serum" in t:
        return J({"intent": "product_add", "reply": "Add kar diya.", "products": [{"name": "Minimalist 10% Niacinamide", "cat": "face", "kind": "serum", "when": "pm", "how_to_use": "3 boond raat ko", "cautions": "Patch test"}]})
    if "kal 6 baje" in t:
        tomorrow = (datetime.datetime.utcnow() + datetime.timedelta(minutes=330) + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        return J({"intent": "reminder", "reply": "Set.", "reminder": {"text": "gym bag rakhna", "at": tomorrow + " 06:00"}})
    if "roz 10 baje" in t:
        return J({"intent": "reminder", "reply": "Set.", "reminder": {"text": "creatine lena", "daily": "10:00"}})
    if t.startswith("yaad rakh"):
        return J({"intent": "chat", "reply": "Noted.", "remember": ["Dahi se allergy hai"]})
    if "meri height" in t:
        return J({"intent": "profile", "reply": "Update.", "profile": {"h_cm": 180}})
    if "bhool ja" in t:
        return J({"intent": "forget", "forget": "dahi allergy", "reply": "ok"})
    if "serum lagaya" in t:
        return J({"intent": "product_use", "product_name": "niacinamide serum", "reply": "Bas lagate reh."})
    if "waist" in t:
        return J({"intent": "measure", "reply": "Noted.", "measure": {"part": "waist", "cm": float(re.search(r"(\d+)", t).group(1))}})
    if "pani piya" in t:
        return J({"intent": "water", "water_ml": 500, "reply": "Sahi."})
    if "kya khaun" in t:
        return J({"intent": "chat", "reply": "CTX-CHECK"})
    return J({"intent": "chat", "reply": "Fake chat reply."})
llm.chat = fake_chat

n = [0]; U = 7
def upd(m, uid=U):
    n[0] += 1
    m = dict(m); m.setdefault("message_id", n[0]); m["chat"] = {"id": uid, "type": "private"}; m["from"] = {"id": uid, "first_name": "Rahul"}
    bot.handle_update({"update_id": n[0], "message": m})
def msg(text): upd({"text": text})
def cb(data, uid=U):
    bot.handle_update({"update_id": 0, "callback_query": {"id": "c", "data": data, "from": {"id": uid, "first_name": "Rahul"}, "message": {"message_id": 5, "chat": {"id": uid}}}})
def user(): return store.load_user(U)
def texts(): return [fancy.plain(p["text"]) for m, p in OUT if m in ("sendMessage", "editMessageText")]
def last(): return texts()[-1] if texts() else ""
def clear(): OUT.clear()
bad = [0]
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, ("" if cond else extra))
    if not cond: bad[0] += 1

# ---------------------------------------------------------------- 1. starts EMPTY, nothing pre-filled
msg("/start")
u = user(); check("profile starts empty (no weight/height prefilled)", u["profile"] == {} and not u["weights"], u["profile"])
check("welcome greets user by name + bot name", "rahul" in last().lower() and "mimii" in last().lower(), last())
check("welcome asks which name to use (buttons)", user()["state"].get("step") == "name")
check("welcome mentions privacy/18+/tz", "/deletedata" in last() and "18+" in last() and "/tz" in last(), last())
cb("ob:name:edit"); msg("Rahu"); check("custom name saved", user()["name"] == "Rahu"); 
check("asks gender next", user()["state"].get("step") == "sex")
cb("ob:sex:m"); check("gender saved + asks age", user()["profile"].get("sex") == "m" and "18+" in last(), last())
msg("abc"); check("bad age rejected", "number" in last().lower() or "18-80" in last(), last())
msg("19"); msg("5.8"); msg("75"); cb("ob:goal:auto"); cb("ob:diet:vegegg"); cb("ob:days:4"); cb("ob:skin:oily"); cb("ob:hair:-")
u = user(); pl = u["profile"]["plan"]
check("plan built from what user typed", u["profile"]["w"] == 75 and u["profile"]["h"] == 173 and pl["kcal"] >= 1800 and pl["loss_wk"] <= 0.8, u["profile"])
check("skin saved from onboarding", u["profile"].get("skin") == "oily")
check("bot replies in fancy font", any(p.get("text", "") != fancy.plain(p.get("text", "")) for m, p in OUT if m == "sendMessage"))

# ---------------------------------------------------------------- 2. profile edit anywhere
cb("pf:h"); msg("5.9"); check("edit height via bot", user()["profile"]["h"] == 175, user()["profile"]["h"])
cb("pf:set:diet:veg"); check("edit diet via button", user()["profile"]["diet"] == "veg")
cb("pf:allergy"); msg("dahi, peanuts"); check("edit allergy", user()["profile"]["allergy"] == "dahi, peanuts")
msg("meri height 180 hai"); check("edit height by plain chat (AI)", user()["profile"]["h"] == 180, user()["profile"]["h"])
cb("pf:w"); msg("74"); check("edit weight adds history", user()["profile"]["w"] == 74 and user()["weights"][-1][1] == 74)
check("plan recomputed after edit", user()["profile"]["plan"]["bmi"] == calc.bmi(74, 180))
cb("m:profile"); check("profile screen lists values", "180" in last() and "74" in last())

# ---------------------------------------------------------------- 3. memory: log, facts, recall, summary
before = memory.total(U)
msg("yaad rakh mujhe dahi se allergy hai"); check("fact from 'yaad rakh'", any("dahi" in f["x"].lower() for f in user()["facts"]))
msg("mera exam 12 december ko hai"); 
for i in range(14): msg("filler baat %d" % i)
SYSTEMS.clear(); msg("kya khaun"); sysmsg = SYSTEMS[0] if SYSTEMS else ""
check("facts reach the AI prompt", "dahi" in sysmsg.lower())
SYSTEMS.clear(); msg("mera exam kab hai december"); 
check("old chat recalled by keyword search", any("exam 12 december" in s.lower() for s in SYSTEMS), "")
check("full chat log grows (user+bot)", memory.total(U) > before + 30, memory.total(U) - before)
u = user(); u["mem_upto"] = 0; store.save_user(u)
u = user(); check("consolidate builds summary + facts", memory.consolidate(u, min_pending=5) and "dahi" in u["summary"].lower() and any("Exam" in f["x"] for f in u["facts"]))
store.save_user(u)
cb("m:memory") if False else msg("🧠 Memory"); check("memory screen", "yaad hai" in last().lower())
fid = user()["facts"][-1]["id"]; cb("mem:del:%d" % fid); check("delete one fact", all(f["id"] != fid for f in user()["facts"]))
msg("bhool ja dahi allergy"); check("forget by chat", not any("dahi" in f["x"].lower() for f in user()["facts"]))
msg("/remember main subah 6 baje gym jaata hoon"); check("/remember", any("6 baje" in f["x"] for f in user()["facts"]))
clear(); msg("/export")
check("export has full chat log", DOCS and json.loads(DOCS[-1][1])["chat_log"] and "exam 12 december" in DOCS[-1][1].decode())

# ---------------------------------------------------------------- 4. product shelf
msg("🧪 Products"); check("empty shelf prompt", "khali" in last().lower())
msg("mere paas Minimalist niacinamide serum hai"); u = user()
check("product added by chat (AI)", len(shelf.active(u)) == 1 and shelf.active(u)[0]["kind"] == "serum", u["products"])
check("product how-to saved", "3 boond" in shelf.active(u)[0]["how_to_use"])
upd({"photo": [{"file_id": "x"}, {"file_id": "prod"}], "caption": "product"}); u = user()
check("product added from photo", any(p["name"] == "Niacinamide Serum" and p.get("photo") == "prod" for p in u["products"]), [p["name"] for p in u["products"]])
cb("pr:add"); msg("Cetaphil face wash, Amla hair oil"); u = user()
names = [p["name"] for p in shelf.active(u)]
check("multiple products by name", "Cetaphil face wash" in names and "Amla hair oil" in names, names)
check("auto category guess", {p["name"]: p["cat"] for p in shelf.active(u)}["Amla hair oil"] == "hair")
cb("pr:rgen"); check("routine from owned products", user()["routine"] and "Cetaphil" in shelf.routine_text(user()["routine"]), last())
cb("pr:today"); check("today's products", "🌅".encode() and "cetaphil" in last().lower())
msg("aaj serum lagaya"); u = user(); check("usage logged by chat", any(shelf.used_today(u, p) for p in shelf.active(u)))
pid = shelf.active(u)[0]["id"]; cb("pr:v:%d" % pid); check("product detail", "baar" in last())
cb("pr:fin:%d" % pid); check("finished product leaves shelf", all(p["id"] != pid for p in shelf.active(user())))
LLM_ON[0] = False
msg("mere paas dove shampoo hai"); check("product add works without AI (regex)", any("dove" in p["name"].lower() for p in shelf.active(user())))
LLM_ON[0] = True

# ---------------------------------------------------------------- 5. SEES everything: photos, stickers, gif/video, voice, reactions
clear(); upd({"photo": [{"file_id": "food"}], "caption": ""}); u = user()
check("food photo -> meal logged by AI", store.day(u)["kcal"] >= 550 and "kcal" in last())
upd({"photo": [{"file_id": "body0"}], "caption": "front"})
u = user(); u["photos"][-1]["date"] = "2026-11-01"; store.save_user(u)
clear(); upd({"photo": [{"file_id": "body"}], "caption": "front"}); u = user()
check("body photo saved as progress", len(u["photos"]) == 2 and u["photos"][-1]["kind"] == "front")
check("compared with previous photo", "farak" in last() or "🔄" in last(), last())
clear(); upd({"sticker": {"file_id": "stick", "emoji": "😴", "set_name": "tired", "is_animated": False, "is_video": False}})
check("sticker understood + replied", "so ja" in last().lower(), last())
check("sticker is remembered in chat log", any("sticker" in r["x"] for r in store.lrange("chat:%s" % U, -6, -1)))
clear(); upd({"sticker": {"file_id": "tgs", "emoji": "🔥", "set_name": "x", "is_animated": True, "thumbnail": {"file_id": "thumb"}}}); check("animated sticker via thumbnail", "so ja" in last().lower())
clear(); upd({"animation": {"file_id": "g", "thumbnail": {"file_id": "thumb"}}, "caption": "form check"})
check("gif/video: honest about seeing one frame", "frame" in last().lower() and "form" in last().lower(), last())
clear(); w0 = store.day(user())["water"]; upd({"voice": {"file_id": "voice", "mime_type": "audio/ogg"}})
check("voice note heard and acted on", store.day(user())["water"] == w0 + 500, store.day(user())["water"] - w0)
LLM_ON[0] = False
clear(); upd({"voice": {"file_id": "voice"}}); check("voice without Gemini = honest message", "gemini" in last().lower() or "key" in last().lower()); LLM_ON[0] = True
clear(); upd({"document": {"file_id": "d", "file_name": "x.pdf", "mime_type": "application/pdf"}}); check("document acknowledged", "file" in last().lower())
bot.handle_update({"update_id": 0, "message_reaction": {"chat": {"id": U, "type": "private"}, "user": {"id": U, "first_name": "R"}, "message_id": 3, "new_reaction": [{"type": "emoji", "emoji": "👎"}]}})
check("reaction logged", any("reaction" in r["x"] for r in store.lrange("chat:%s" % U, -4, -1)) and user().get("last_react", {}).get("mood") == "negative")

# ---------------------------------------------------------------- 6. custom reminders, measurements, standard logs
clear(); msg("kal 6 baje gym bag yaad dila"); u = user(); check("custom one-time reminder", len(u["custom"]) == 1 and u["custom"][0]["at"])
msg("roz 10 baje creatine yaad dila"); check("custom daily reminder", any(c.get("daily") == "10:00" for c in user()["custom"]))
msg("waist 84 cm"); check("measurement logged", any(m[1] == "waist" and m[2] == 84 for m in user()["measures"]))
u = user(); u["measures"].insert(0, ["2026-11-01", "waist", 88.0]); store.save_user(u)
msg("waist 83"); check("measurement diff vs earlier date shown", "-5.0" in last(), last())
clear(); msg("pani piya"); check("water via AI chat", store.day(user())["water"] >= 1000)
check("Mimii reacts with an emoji too", any(m == "setMessageReaction" for m, p in OUT))
LLM_ON[0] = False; msg("chest 96 cm"); check("measurement works without AI (regex)", any(m[1] == "chest" for m in user()["measures"])); LLM_ON[0] = True
msg("74 kg"); check("weight via chat", user()["weights"][-1][1] == 74)
cb("w:250"); cb("wo:done"); check("buttons still work", len(store.day(user())["workouts"]) == 1)

# ---------------------------------------------------------------- 7. reminders (AI written, product aware, custom)
u = user(); u["rem"]["sent"] = {}; u["days"][store.today_key(u)]["water"] = 0; u["days"][store.today_key(u)]["meals"] = []; store.save_user(u)
d0 = datetime.datetime.utcnow().replace(hour=3, minute=40, second=0)   # 09:10 IST
clear(); sent = reminders.tick(d0)
check("reminders fire", sent >= 1, sent)
check("reminder text is AI written", any("fake ai reminder" in t.lower() for t in texts()), texts())
check("reminders get logged in memory", any("Fake AI reminder" in r["x"] for r in store.lrange("chat:%s" % U, -8, -1)))
clear(); check("no duplicate sends", reminders.tick(d0 + datetime.timedelta(minutes=5)) == 0)
u = user(); due = datetime.datetime.utcfromtimestamp([c for c in u["custom"] if c.get("at")][0]["at"]) + datetime.timedelta(minutes=1)  # 1 min after the reminder time
clear(); reminders.tick(due); check("custom reminder delivered at its time", any("gym bag" in t for t in texts()), texts())
check("one-time reminder removed after sending", all(not c.get("at") for c in user()["custom"]))
ten = datetime.datetime.utcnow().replace(hour=4, minute=40, second=0)
clear(); reminders.tick(ten); check("daily custom reminder", any("creatine" in t for t in texts()), texts())
LLM_ON[0] = False
u = user(); u["rem"]["sent"] = {}; store.save_user(u)
clear(); reminders.tick(datetime.datetime.utcnow().replace(hour=3, minute=40, second=0)); check("reminders still work with AI off (fallback text)", any("breakfast" in t.lower() or "hydrate" in t.lower() or "pani" in t.lower() for t in texts()), texts()); LLM_ON[0] = True

# ---------------------------------------------------------------- 8. storage safety
u = user()
for i in range(60):
    u["days"]["2026-0%d-%02d" % (1 + i // 28, 1 + i % 28)] = {"water": 1, "meals": [], "kcal": 0, "protein": 0, "workouts": [], "care": {}, "sleep": None, "notes": []}
store.save_user(u); u = user()
check("old days archived out of the main doc", len(u["days"]) <= 46)
check("archive not lost (kept under separate keys)", store.get("arch:%s:2026-01" % U) is not None)

# ---------------------------------------------------------------- 9. voice (gender switch) + fancy + auth
os.environ["BOT_GENDER"] = "m"; check("masculine voice switch", voice.fix("main karungi aur bolungi") == "main karunga aur bolunga"); del os.environ["BOT_GENDER"]
check("feminine voice default", voice.fix("main karungi") == "main karungi")
check("default font is small caps (capital look, small size)", fancy.fy("Hi <b>yo</b> &amp; /start @bot https://x.co") == "ʜɪ <b>ʏᴏ</b> &amp; /start @bot https://x.co", fancy.fy("Hi"))
os.environ["FONT"] = "bold"
check("FONT=bold still available", fancy.fy("Hi <b>yo</b> &amp; /start @bot https://x.co") == "𝗛𝗶 <b>𝘆𝗼</b> &amp; /start @bot https://x.co")
os.environ["FONT"] = "plain"; check("FONT=plain leaves text alone", fancy.fy("Hi yo") == "Hi yo"); os.environ.pop("FONT")
def init_data(uid, token="123:TEST", age=0):
    f = {"auth_date": str(int(time.time()) - age), "user": json.dumps({"id": uid, "first_name": "Rahul"}), "query_id": "q"}
    chk = "\n".join("%s=%s" % (k, f[k]) for k in sorted(f)); sec = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    f["hash"] = hmac.new(sec, chk.encode(), hashlib.sha256).hexdigest(); return urllib.parse.urlencode(f)
check("initData ok", webapi.verify_init_data(init_data(7))["id"] == 7)
check("initData wrong token rejected", webapi.verify_init_data(init_data(7, "9:WRONG")) is None)
u = user(); st = webapi.state(u)
check("mini-app state has shelf/facts/profile/measures", st["products"] and st["facts"] is not None and st["full_profile"]["h"] == 180 and st["measures"])
st = webapi.act(u, {"action": "profile", "field": "age", "value": "21"}); check("mini-app edits profile", st["full_profile"]["age"] == 21 and st["ok"])
st = webapi.act(u, {"action": "profile", "field": "w", "value": "5"}); check("mini-app validates input", st["ok"] is False)
pid = next(p for p in st["products"] if not p["used_today"])["id"]; st = webapi.act(u, {"action": "prod_use", "id": pid}); check("mini-app marks product used", next(p for p in st["products"] if p["id"] == pid)["used_today"])
fid = st["facts"][-1]["id"]; st = webapi.act(u, {"action": "forget", "id": fid}); check("mini-app forgets a fact", all(f["id"] != fid for f in st["facts"]))
st = webapi.act(u, {"action": "measure", "part": "chest", "cm": 96}); check("mini-app logs measurement", any(m[1] == "chest" for m in st["measures"]))
c = calc.make_plan({"w": 60, "h": 173, "age": 19, "goal": 40}); check("goal clamped to healthy min", c["goal"] >= 58)
check("kcal floor 1800 (male)", calc.make_plan({"w": 52, "h": 160, "age": 25, "goal": 50, "sex": "m"})["kcal"] >= 1800)

# ---------------------------------------------------------------- v2: safety + new features
pm = calc.make_plan({"w": 52, "h": 175, "age": 20, "goal": 65, "sex": "m"})
check("underweight (BMI 17) gets GAIN plan, never a deficit", pm["mode"] == "gain" and pm["kcal"] > pm["tdee"], pm)
check("goal == weight -> maintenance, not endless deficit", calc.make_plan({"w": 70, "h": 175, "age": 25})["mode"] == "maintain")
check("female floor is lower than male floor", calc.make_plan({"w": 60, "h": 165, "age": 25, "goal": 52, "sex": "f"})["kcal"] < 1800)
check("under 18 never gets a deficit", calc.make_plan({"w": 75, "h": 172, "age": 16, "goal": 60})["mode"] == "maintain")
check("height 1.72 m parsed", profile.parse_height("1.72") == 172 and profile.parse_height("5'11") == 180 and profile.parse_height("6") == 183)
check("gym weights are not body weight (fallback parser)", ai.regex_parse("50 kg deadlift kiya")["intent"] != "weight" and ai.regex_parse("60")["intent"] != "weight")
check("'74.5 kg' still logs weight (fallback parser)", ai.regex_parse("74.5 kg")["intent"] == "weight")
check("meal parser: price != rice, banda != anda", ai.meal_from_text("price list") is None and ai.meal_from_text("banda aaya") is None)
rm = ai.simple_reminder("kal shaam 6 baje gym bag yaad dila", datetime.datetime(2026, 12, 10, 5, 0))
check("reminder fallback: shaam => 18:00, kal => tomorrow", rm["at"] == "2026-12-11 18:00", rm)
check("reminder fallback: 12 am => 00:00", ai.simple_reminder("12 am alarm yaad dila")["hhmm"] == "00:00")

clear(); msg("2 din khana band kar dungi"); check("eating-disorder guard replies caringly (no roast)", "tele-manas" in last().lower() or "14416" in last(), last())
clear(); msg("mujhe diabetes hai kya khaun"); check("medical note appended once", "doctor" in last().lower())
msg("🧠 Memory"); 

# undo
cb("w:500"); w0 = store.day(user())["water"]; cb("un:water"); check("undo last water", store.day(user())["water"] == w0 - 500)
cb("meal:ask"); msg("2 roti dal"); k0 = store.day(user())["kcal"]; n0 = len(store.day(user())["meals"]); cb("un:meal:%d" % (n0 - 1))
check("undo meal removes it and its kcal", len(store.day(user())["meals"]) == n0 - 1 and store.day(user())["kcal"] < k0)
_u = user(); _y = (datetime.date.today() - datetime.timedelta(days=1)).isoformat(); _t = store.today_key(_u)
_u["weights"] = [[_y, 74.0]] + [w for w in _u["weights"] if w[0] not in (_y, _t)]; store.save_user(_u)
w_before = 74.0; LLM_ON[0] = False; msg("weight 70 kg hai"); LLM_ON[0] = True; check("weight logged (fallback parser)", user()["profile"]["w"] == 70, user()["profile"]["w"])
clear(); msg("/undo"); check("/undo lists entries", "undo" in last().lower())
cb("un:w"); check("undo last weight restores previous weight + plan", user()["profile"]["w"] == w_before, user()["profile"]["w"])

# timezone
clear(); msg("/tz"); check("/tz shows choices", "timezone" in last().lower()); cb("tz:-300"); check("tz button sets timezone", user()["tz"] == -300); cb("tz:330")
check("new commands are discoverable in /help", all(c in bot.help_text() for c in ("/undo", "/tz", "/deletedata", "/privacy")))

# welcome-back is personal
clear(); msg("/start"); check("welcome back uses name", "rahu" in last().lower() and "streak" in last().lower(), last())

# html fallback: Telegram refuses the markup -> resend as plain text
CALLS = []
def parse_fail_call(method, **p):
    CALLS.append((method, dict(p)))
    if p.get("parse_mode") == "HTML":
        tg._TL.err = "Bad Request: can't parse entities"; return None
    tg._TL.err = ""; return {"ok": True}
_old = tg.call; tg.call = parse_fail_call
tg.send(7, "bad <b>markup & <oops"); tg.call = _old
check("HTML parse error -> plain-text retry", len(CALLS) == 2 and "parse_mode" not in CALLS[1][1] and "<b>" not in CALLS[1][1]["text"], CALLS)

# 18+ gate + data deletion (separate user)
MU = 99
upd({"text": "/start"}, MU); cb("ob:name:ok", MU); cb("ob:sex:f", MU); upd({"text": "16"}, MU)
mu = store.load_user(MU); check("under-18 is stopped at the age question", mu.get("minor") is True and not mu["profile"].get("age"))
clear(); upd({"text": "diet batao"}, MU); check("minor gets no coaching, only the 18+ notice", "18+" in last())
upd({"text": "/deletedata"}, MU); cb("dd:yes", MU)
check("/deletedata wipes the user completely", store.get("u:%d" % MU) is None and str(MU) not in [str(x) for x in store.all_user_ids()] and store.llen("chat:%d" % MU) == 0)
check("wipe is not undone by the end-of-request save", store.get("u:%d" % MU) is None)

# flood guard
os.environ["MSG_PER_MIN"] = "3"; bot._FLOOD.clear(); clear()
for i in range(6): upd({"text": "hello %d" % i}, 55)
sent = [t for t in texts() if "slow down" in t.lower()]
check("flood guard warns once and drops the rest", len(sent) == 1, texts()); os.environ["MSG_PER_MIN"] = "1000"

# mini-app fixes
u = user(); st = webapi.act(u, {"action": "weight", "kg": 71}); check("mini-app weight recomputes plan like the bot", u["profile"]["plan"]["goal"] and u["profile"]["w"] == 71)
n_wo = len(store.day(u)["workouts"]); webapi.act(u, {"action": "ex_done", "name": "Squat"}); webapi.act(u, {"action": "ex_done", "name": "Bench"}); webapi.act(u, {"action": "workout", "name": "Push"})
check("mini-app: many exercises = ONE workout entry", len(store.day(u)["workouts"]) == n_wo + 1)
st = webapi.act(u, {"action": "water", "ml": "abc"}); check("mini-app bad input does not crash", st["ok"] is False)
check("initData valid for 24h only", webapi.verify_init_data.__defaults__[0] == 86400)

# safety of secrets
os.environ["WEBHOOK_SECRET"] = "ab+c/d=e_f-g"; check("webhook secret sanitised for Telegram", config.webhook_secret() == "abcde_f-g"); os.environ.pop("WEBHOOK_SECRET")

print("\nFAILED:", bad[0]); sys.exit(1 if bad[0] else 0)
