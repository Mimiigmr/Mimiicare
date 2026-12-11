"""AI brain: persona, full-context builder, intent parsing, image/sticker understanding, reminders, routine.
Every function degrades gracefully when there is no LLM key."""
import datetime
import html
import re

from . import calc, config, content, llm, memory, store, voice

BASE = ("Tu %s hai, user ki apni gym + skin + hair + self-care coach bestie. "
        "STYLE: Gen-Z Hinglish. Hindi base ke saath English slang/words naturally mila (lowkey, ngl, fr, no cap, bet, slay, vibe, locked in, "
        "W/L, glow up, grind, cooked, mid, we move, hydrate, main character energy), emojis, chhoti lines. "
        "Har 3-4 reply mein ek baar ya jab baat serious ho (dard, chot, health, sad mood, safety) to slang band karke simple normal Hinglish mein bol. "
        "User ka naam kabhi kabhi use kar, har line mein nahi. Kabhi 'bhai'/'behen' mat bol, user ka gender maan ke mat chal (bestie/bro/fam chalta hai). " % config.bot_name())

PERSONA = {
    "roast": "{b}Thodi savage, playful roast wali; bahane pakadti/pakadta hai par dil se supportive, khushamad nahi karti/karta. {g}",
    "sweet": "{b}Soft, caring aur supportive lekin honest. {g}",
    "strict": "{b}Strict coach: short, no-nonsense. {g}",
}

RULES = """RULES:
- Reply MAX 2-3 short lines. Bade paragraph nahi. Markdown/lists nahi (jab tak user maange).
- Genuine + honest: jhooti tareef ya sirf 'haan haan' kabhi nahi. Galat ho to bol. Sahi ho to bas 'sahi hai'.
- Roast sirf bahane, aalas aur choices ka. Body, shakal, jaati/dharm ka kabhi nahi.
- Safety: user ke plan ke kcal floor se neeche kabhi nahi, loss 0.8 kg/week se tez nahi, underweight (BMI<18.5) ko weight-loss advice nahi, bhookha rehna/ulti/laxative/shortcut dawai ka kabhi support nahi. Aisa maange to roast band karke caring normal Hinglish mein mana kar aur safe raasta bata. 18 se chhote users ke liye diet/weight-loss advice nahi.
- Medical problem, dard, skin infection, baal ke patches: doctor/dermatologist ko dikhane bol. Diagnose mat kar.
- Neeche user ka poora data + memory hai (facts, summary, purani baatein, products). Usi se match karke jawab de. Jo pehle bataya ho wo dobara mat pooch.
- User ke products ke baare mein advice do to sirf unhi products se (jo shelf mein hain). Naya lene ko tabhi bol jab zaroori ho.
- Plain text (emoji theek). Roast mode mein bhi body/weight/shakal pe mazaak nahi, sirf bahane aur habits pe."""


def persona(mode):
    tpl = PERSONA.get(mode, PERSONA["roast"])
    return tpl.format(b=BASE, g=voice.persona_gender())


def esc(s):
    return html.escape(str(s), quote=False)


# ---------------------------------------------------------------- context
def shelf_line(u, n=40):
    items = [p for p in u.get("products", []) if p.get("status", "active") == "active"][:n]
    if not items:
        return ""
    return "; ".join("%s [%s/%s, %s]" % (p["name"], p.get("cat", "?"), p.get("kind", "?"), p.get("when", "any")) for p in items)


def context(u, query=""):
    p = u["profile"]
    d = store.day(u)
    n = store.now_local(u)
    lines = ["Abhi: %s %s (user ka local time)." % (n.strftime("%A %d %b %Y"), n.strftime("%H:%M"))]
    if p.get("w"):
        lines.append("Profile: %s, %s saal, %s cm, abhi %s kg, goal %s kg, diet %s, gym %s din/week, skin %s, hair %s, allergy/avoid: %s." % (
            u["name"], p.get("age", "?"), p.get("h", "?"), p.get("w"), p.get("goal", "?"), p.get("diet", "?"), p.get("days", "?"),
            p.get("skin", "?"), p.get("hair", "?"), p.get("allergy") or "none"))
    else:
        lines.append("Profile abhi bhara nahi hai (user: %s)." % u["name"])
    plan = p.get("plan")
    if plan:
        lines.append("Targets (%s mode): %s kcal, %sg protein, %sml water, ETA %s." % (plan.get("mode", "lose"), plan["kcal"], plan["protein"], plan["water"], plan.get("eta")))
    lines.append("Aaj: water %sml, kcal %s, protein %sg, meals %s, workouts %s, care ticks %s, sleep %s." % (
        d["water"], d["kcal"], d["protein"], len(d["meals"]), ",".join(w["name"] for w in d["workouts"]) or "none", len(d["care"]), d["sleep"]))
    if u["weights"]:
        tail = u["weights"][-6:]
        tr = calc.trend(u["weights"])
        lines.append("Weights: " + ", ".join("%s=%s" % (a[5:], b) for a, b in tail) + ("; trend %s kg/week" % tr if tr is not None else ""))
    if u.get("measures"):
        last = {}
        for dt, part, cm in u["measures"]:
            last[part] = (dt, cm)
        lines.append("Measurements (cm): " + ", ".join("%s=%s(%s)" % (k, v[1], v[0][5:]) for k, v in last.items()))
    shelf = shelf_line(u)
    if shelf:
        lines.append("PRODUCT SHELF: " + shelf)
    if u.get("routine"):
        lines.append("ROUTINE (saved): " + routine_short(u["routine"]))
    if u["photos"]:
        last = u["photos"][-1]
        lines.append("Last body photo %s: %s" % (last["date"], last.get("note", "")[:200]))
    lines.append("Streak: %s din. Mode: %s." % (streak(u), u.get("mode")))
    mem = memory.context(u, query)
    if mem:
        lines.append(mem)
    return "\n".join(lines)


def routine_short(r):
    j = r.get("json") or {}
    def seq(k):
        return " > ".join((x.get("product") or x.get("step", "")) for x in j.get(k, []))
    return "AM: %s | PM: %s | Weekly: %s" % (seq("am"), seq("pm"), "; ".join("%s %s" % (x.get("day"), x.get("what")) for x in j.get("weekly", [])))


def day_score(d):
    s = 0
    s += 1 if d["water"] >= 1500 else 0
    s += 1 if len(d["meals"]) >= 2 else 0
    s += 1 if d["workouts"] else 0
    s += 1 if d["care"] else 0
    return s


def streak(u):
    t = datetime.date.fromisoformat(store.today_key(u))
    n = 0
    for i in range(0, 60):
        k = (t - datetime.timedelta(days=i)).isoformat()
        d = u["days"].get(k)
        if d and day_score(d) >= 2:
            n += 1
        elif i == 0:
            continue
        else:
            break
    return n


# ---------------------------------------------------------------- understanding a text message
SYS_PARSE = """{persona}

{rules}

User ka message padh. SIRF ek JSON object return kar:
{{"intent":"chat|meal|water|weight|workout|sleep|note|product_add|product_use|product_remove|profile|reminder|measure|forget",
 "reply":"2-3 line Hinglish reply (zaroori)",
 "remember":["naye durable facts jo yaad rakhne layak hain: allergy, pasand/napasand, plan, chot, routine, product pasand, ghar/kaam ki baat. Sirf jo user ne bataya."],
 "meal":{{"items":"","kcal":0,"protein":0}},
 "water_ml":0,"weight":0,"workout":{{"name":"","mins":0}},"sleep_h":0,
 "products":[{{"name":"","brand":"","cat":"face|hair|body|other","kind":"cleanser|moisturizer|sunscreen|serum|shampoo|conditioner|oil|mask|lotion|soap|scrub|toner|supplement|other","when":"am|pm|both|wash|weekly|any","freq":"","how_to_use":"","cautions":""}}],
 "product_name":"",
 "profile":{{"name":"","age":0,"h_cm":0,"goal":0,"diet":"","days":0,"skin":"","hair":"","allergy":""}},
 "reminder":{{"text":"","at":"YYYY-MM-DD HH:MM","daily":"HH:MM"}},
 "measure":{{"part":"","cm":0}},
 "forget":""}}
- Sirf wahi fields rakh jo kaam aayein, baaki hata de.
- meal: Indian food ke andaaze se kcal/protein (roti~100/3g, dal katori~130/8g, egg~75/6.5g, paneer 100g~265/18g).
- "mere paas X hai / X le liya" jaisa product ka zikr -> intent=product_add, products bhar (how_to_use apni jaankari se, chhota aur safe; jo pata nahi mat banao).
- "aaj X lagaya/use kiya" -> intent=product_use, product_name bhar. "X khatam / hata do" -> product_remove.
- "yaad rakh ..." -> remember. "bhool ja ..." -> intent=forget, forget mein topic.
- "kal 6 baje yaad dila" -> intent=reminder; at = user ka local time (abhi upar diya hai), roz wale ke liye daily=HH:MM.
- height/age/diet/skin/hair/allergy badalna -> intent=profile. Weight alag: intent=weight.
- Sawaal ya baatchit -> intent=chat aur reply mein seedha jawab (memory + data se).

USER DATA + MEMORY:
{ctx}"""


def understand(u, text, history=None):
    if llm.enabled():
        out = llm.chat(SYS_PARSE.format(persona=persona(u.get("mode", "roast")), rules=RULES, ctx=context(u, text)),
                       text, history=history, json_mode=True, max_tokens=700)
        j = llm.parse_json(out)
        if j and j.get("intent"):
            return j
        if out and not j and not out.lstrip().startswith(("{", "[", "```")):
            return {"intent": "chat", "reply": out[:600]}      # plain-text answer is fine; broken JSON never is
    return regex_parse(text, store.now_local(u))


PROD_WORDS = ("shampoo", "conditioner", "face wash", "facewash", "cleanser", "serum", "sunscreen", "moisturi", "lotion",
              "cream", "gel", "oil", "tel", "mask", "scrub", "toner", "soap", "deo", "perfume", "lip balm", "minoxidil",
              "niacinamide", "vitamin", "retinol", "powder", "clay")
PART = {"waist": "waist", "kamar": "waist", "chest": "chest", "seena": "chest", "arm": "arm", "bicep": "arm", "hip": "hip",
        "thigh": "thigh", "neck": "neck", "shoulder": "shoulder"}


GYM_WORDS = ("deadlift", "squat", "bench", "dumbbell", "dumbell", "barbell", "plate", "curl", "press", "row", "lift", "uthaya", "uthaye",
             "lagaya", "protein", "powder", "whey", "creatine", "gainer", "rice", "atta", "chawal", "dal", "sugar", "cheeni", "bag", "kettlebell")


def regex_parse(text, now=None):
    t = text.lower().strip()
    m = re.match(r"^(?:yaad rakh(?:na)?|remember)\s*[:,-]?\s*(.+)$", t)
    if m:
        return {"intent": "chat", "remember": [text[m.start(1):][:160]], "reply": "Yaad rakh liya ✅"}
    m = re.match(r"^(?:bhool ja|bhul ja|forget)\s*[:,-]?\s*(.+)$", t)
    if m:
        return {"intent": "forget", "forget": m.group(1)}
    m = re.search(r"(\d{2,3}(?:\.\d)?)\s*(?:kg|kilo)\b", t)
    if m and 35 <= float(m.group(1)) <= 250 and not any(w in t for w in GYM_WORDS) \
            and (len(t) <= 14 or any(w in t for w in ("weight", "wazan", "wajan", "tola", "tol", "weigh", "ho gaya", "hai", "hu", "hoon"))):
        return {"intent": "weight", "weight": float(m.group(1))}
    for k, part in PART.items():
        m = re.search(r"\b" + k + r"\b\D{0,12}(\d{2,3}(?:\.\d)?)\s*(cm|inch|in)?", t)
        if m and 15 <= float(m.group(1)) <= 200:
            cm = float(m.group(1)) * (2.54 if m.group(2) in ("inch", "in") else 1)
            return {"intent": "measure", "measure": {"part": part, "cm": round(cm, 1)}}
    if any(w in t for w in PROD_WORDS):
        m = re.search(r"(?:mere (?:paas|pass)|i have|le liya|kharida|khareeda)\s+(.+?)(?:\s+(?:hai|he|h|liya|li|hain))?$", t)
        if m:
            names = [x.strip() for x in re.split(r",|\baur\b|\band\b|\+", m.group(1)) if x.strip()]
            return {"intent": "product_add", "products": [{"name": n[:60]} for n in names], "reply": None}
        m = re.search(r"(.+?)\s+(?:laga(?:ya|yi|ye)|use kiya|lagaya)", t)
        if m:
            return {"intent": "product_use", "product_name": m.group(1).strip()}
    m = re.search(r"(\d+(?:\.\d+)?)\s*(l|litre|liter|ml|glass|gilas)", t)
    if m and any(w in t for w in ("pani", "paani", "water", "piya", "pi liya", "glass", "gilas")):
        n, unit = float(m.group(1)), m.group(2)
        return {"intent": "water", "water_ml": int(n * (1000 if unit in ("l", "litre", "liter") else 250 if unit in ("glass", "gilas") else 1))}
    if any(w in t for w in ("pani piya", "paani piya", "water piya", "drank water")):
        return {"intent": "water", "water_ml": 250}
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours|ghante|ghanta)", t)
    if m and any(w in t for w in ("soya", "sleep", "neend", "so ")):
        return {"intent": "sleep", "sleep_h": float(m.group(1))}
    if any(w in t for w in ("gym kiya", "workout kiya", "workout done", "gym done", "exercise kiya", "pushup kiye", "run kiya")):
        return {"intent": "workout", "workout": {"name": text[:40], "mins": 45}}
    if "yaad dila" in t or "remind" in t:
        r = simple_reminder(text, now)
        if r:
            return {"intent": "reminder", "reminder": r}
    ml = meal_from_text(t)
    if ml:
        return {"intent": "meal", "meal": ml}
    return {"intent": "chat", "reply": None}


def simple_reminder(text, now=None):
    low = text.lower()
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje)", low)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        return None
    pm_words = any(w in low for w in ("shaam", "sham", "raat", "dopahar", "dophar", "evening", "night", "afternoon"))
    if m.group(3) == "pm" and h < 12:
        h += 12
    elif m.group(3) == "am" and h == 12:
        h = 0
    elif m.group(3) == "baje" and pm_words and h < 12:
        h += 12
    body = re.sub(r"\b(kal|aaj|roz|daily|har din|subah|shaam|sham|raat|dopahar|yaad dila(?:na)?(?: dena| do| de)?|remind me to|remind)\b", " ", low)
    body = re.sub(r"\d{1,2}(?::\d{2})?\s*(am|pm|baje)", " ", body)
    body = re.sub(r"\s+", " ", body).strip(" ,.-") or re.sub(r"\s+", " ", text)[:120]
    r = {"text": body[:120]}
    if any(w in low for w in ("roz", "daily", "every day", "har din")):
        r["daily"] = "%02d:%02d" % (h, mi)
    elif "kal" in low.split() and now is not None:
        r["at"] = (now.date() + datetime.timedelta(days=1)).strftime("%Y-%m-%d") + " %02d:%02d" % (h, mi)
    else:
        r["hhmm"] = "%02d:%02d" % (h, mi)
    return r


def meal_from_text(t):
    kcal = prot = 0.0
    found = []
    for word, (k, p) in content.FOOD.items():
        m = re.search(r"(?<![a-z])(?:(\d+(?:\.\d+)?)\s*)?" + re.escape(word) + r"s?\b", t)
        if m:
            n = float(m.group(1)) if m.group(1) else 1.0
            kcal += k * n
            prot += p * n
            found.append(word)
    if found:
        return {"items": ", ".join(found), "kcal": int(kcal), "protein": int(prot)}
    return None


# ---------------------------------------------------------------- images (photo / sticker thumbnail / video thumbnail)
SYS_MEDIA = """{persona}

{rules}

User ne ek image bheji hai. Caption: "{caption}". {prev_txt}
Pehle dekh ke decide kar image kis type ki hai, phir SIRF JSON:
{{"type":"body|face|food|product|screenshot|meme|other",
 "summary":"1 line: image mein kya hai (ye yaad rakha jayega)",
 "reply":"2-3 line natural Hinglish reply",
 "face":null,"change":null,"posture":null,"tip":null,"roast":null,
 "meal":{{"items":"","kcal":0,"protein":0}},
 "products":[{{"name":"","brand":"","cat":"face|hair|body|other","kind":"","when":"am|pm|both|wash|weekly|any","freq":"","how_to_use":"","cautions":""}}],
 "remember":[]}}
- type=body/face (progress photo): face (puffiness/freshness ka honest note), change (pichli photo se, agar di ho), posture, tip, roast (1 line bahane pe). Body fat % ya diagnosis mat de. Farak na ho to saaf bol 'abhi khaas farak nahi'.
- type=food: meal bhar (portion ke andaaze se kcal/protein), reply mein honest bol healthy hai ya nahi.
- type=product: label padh ke products bhar. Jo label pe na dikhe wo mat banao; how_to_use general aur safe rakh; cautions mein patch-test/active ingredient warning.
- baaki: dekh ke natural reply de. Agar insaan nahi dikh raha to body/face mat bol.

USER DATA + MEMORY:
{ctx}"""


def analyze_image(u, images, caption="", has_prev=False):
    if not llm.enabled():
        return None
    prev = "Pehli image purani photo hai, last wali nayi. Dono compare kar." if has_prev else ""
    out = llm.chat(SYS_MEDIA.format(persona=persona(u.get("mode", "roast")), rules=RULES, caption=caption[:200], prev_txt=prev,
                                    ctx=context(u, caption)),
                   "Image dekh.", images=images, json_mode=True, max_tokens=800, temperature=0.5)
    return llm.parse_json(out)


SYS_STICKER = """{persona}

{rules}

User ne sticker/GIF/video bheja hai. Emoji: {emoji}. Sticker pack/naam: {setname}. Caption: "{caption}".
{img_txt}
SIRF JSON: {{"summary":"sticker ka matlab/mood 1 line","reply":"1-2 line chhota natural reply (mood match kar, bahut lamba nahi)","mood":"happy|sad|tired|angry|funny|neutral"}}
- Agar sticker se lage user thaka/udaas/gussa hai to halka sa pooch. Yaad rakhne layak mood hi 'summary' mein daal.

USER DATA + MEMORY:
{ctx}"""


def sticker_reply(u, emoji, setname, caption="", images=None):
    if not llm.enabled():
        return None
    out = llm.chat(SYS_STICKER.format(persona=persona(u.get("mode", "roast")), rules=RULES, emoji=emoji or "?", setname=setname or "?",
                                      caption=caption[:100], img_txt="Image bhi di hai, dekh le." if images else "Sirf emoji se samajh.",
                                      ctx=context(u)),
                   "Sticker aaya.", images=images, json_mode=True, max_tokens=250, temperature=0.8)
    return llm.parse_json(out)


def hear_voice(u, data, mime="audio/ogg"):
    """Voice note -> transcript (Gemini only)."""
    return llm.hear(data, mime, "Is voice message ko ek-ek shabd transcribe kar (Hindi/Hinglish/English jaisa bola gaya waisa, Roman script mein). "
                                "Sirf transcript do, aur kuch nahi.")


# ---------------------------------------------------------------- reaction (emoji on a message)
def reaction_note(emojis):
    pos = {"👍", "❤", "🔥", "😍", "💯", "👏", "🥰", "😁", "🤩", "🎉", "💪", "😂", "🤣"}
    neg = {"👎", "😢", "😡", "🤬", "💩", "🤡", "😭", "🥱", "😴"}
    e = set(emojis)
    mood = "positive" if e & pos else ("negative" if e & neg else "neutral")
    return mood


# ---------------------------------------------------------------- reminders written by AI
SYS_REM = """{persona}

{rules}

User ko ek reminder bhejni hai. Type: {key}. Base idea: "{base}". Extra: {hint}
Reminder likh: max 2 chhoti lines, 1 emoji, user ke asli numbers/products/plan use kar (agar hain). Sirf reminder ka text do, kuch aur nahi.
Pehle likhe huye jaisa mat repeat kar, har baar naya andaaz.

USER DATA + MEMORY:
{ctx}"""


def reminder_text(u, key, base, hint=""):
    if not llm.enabled():
        return base
    out = llm.chat(SYS_REM.format(persona=persona(u.get("mode", "roast")), rules=RULES, key=key, base=base, hint=hint or "-", ctx=context(u)),
                   "Reminder likh.", max_tokens=120, temperature=0.95)
    if out and 5 < len(out) < 400:
        return esc(out.strip().strip('"'))
    return base


SYS_REPORT = """{persona}

{rules}

User ka daily report likh: sirf 3-4 chhoti lines. Pehle number match (paani/protein/kcal/workout vs target), phir ek honest verdict, phir kal ka ek kaam.
Agar kuch purani baat (memory) relevant ho to ek line mein yaad dila.

USER DATA + MEMORY:
{ctx}"""


def daily_report(u):
    d = store.day(u)
    plan = u["profile"].get("plan") or {}
    head = "📊 Aaj ka report\n💧 %s/%s ml | 🔥 %s/%s kcal | 🥚 %s/%s g | 🏋 %s | 🍽 %s meals" % (
        d["water"], plan.get("water", "?"), d["kcal"], plan.get("kcal", "?"), d["protein"], plan.get("protein", "?"),
        len(d["workouts"]), len(d["meals"]))
    body = None
    if llm.enabled():
        body = llm.chat(SYS_REPORT.format(persona=persona(u.get("mode", "roast")), rules=RULES, ctx=context(u)), "Aaj ka report", max_tokens=300)
    if not body:
        score = day_score(d)
        body = content.pick("no_logs") if score == 0 else (content.pick("done") if score >= 3 else content.pick("skip"))
    return head + "\n" + esc(body) + "\n🔥 Streak: %s din" % streak(u)


def reply_for(u, text, history=None):
    if not llm.enabled():
        return None
    return llm.chat(persona(u.get("mode", "roast")) + "\n\n" + RULES + "\n\nUSER DATA + MEMORY:\n" + context(u, text),
                    text, history=history, max_tokens=350)


# ---------------------------------------------------------------- routine from the user's own products
SYS_ROUTINE = """{persona}

User ke paas ye products hain (SHELF): {shelf}
Skin: {skin}. Hair: {hair}. Allergy/avoid: {allergy}. Diet/health context neeche hai.
SIRF inhi products se routine bana. SIRF JSON:
{{"am":[{{"step":"","product":"","note":""}}],"pm":[...],"hair":[...],"body":[...],
 "weekly":[{{"day":"Mon|Tue|Wed|Thu|Fri|Sat|Sun","what":"","product":""}}],
 "warnings":["products ke conflict ya patch-test chetavni, chhoti"],
 "missing":["agar koi zaroori cheez (jaise sunscreen) shelf mein nahi hai - max 2"]}}
Rules: sunscreen subah sabse last; retinol/AHA/BHA/vitamin C ka sahi time aur frequency (naye actives dheere shuru, retinol + AHA same raat nahi); jo product allergy list mein ho use mat daal; jis category ka product nahi hai wo list khali chhod; note mein 3-6 shabd.

USER DATA + MEMORY:
{ctx}"""


def routine_json(u):
    if not llm.enabled():
        return None
    p = u["profile"]
    out = llm.chat(SYS_ROUTINE.format(persona=persona("sweet"), shelf=shelf_line(u) or "-", skin=p.get("skin") or "?",
                                      hair=p.get("hair") or "?", allergy=p.get("allergy") or "none", ctx=context(u)),
                   "Mera routine bana.", json_mode=True, max_tokens=1200, temperature=0.3)
    return llm.parse_json(out)
