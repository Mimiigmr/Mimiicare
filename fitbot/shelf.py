"""Product shelf: whatever hair / face / body products the user owns. Mimii remembers them, explains how to use
them, builds a routine ONLY from them and reminds usage."""
import re

from . import ai, llm, store, tg
from .ui import ik, say

CATS = {"face": "🧴 Face", "hair": "💇 Hair", "body": "🦶 Body", "other": "📦 Other"}
WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

KINDS = [  # (keywords, cat, kind)
    (("sunscreen", "spf", "sun screen"), "face", "sunscreen"),
    (("face wash", "facewash", "cleanser", "face cleanser"), "face", "cleanser"),
    (("toner", "mist"), "face", "toner"),
    (("serum", "niacinamide", "vitamin c", "retinol", "salicylic", "ahah", "aha", "bha", "hyaluronic", "minoxidil"), "face", "serum"),
    (("moistur", "face cream", "gel cream", "night cream"), "face", "moisturizer"),
    (("face mask", "clay", "sheet mask"), "face", "mask"),
    (("lip",), "face", "other"),
    (("shampoo",), "hair", "shampoo"), (("conditioner",), "hair", "conditioner"),
    (("hair oil", "oil", "tel", "amla", "coconut", "onion"), "hair", "oil"),
    (("hair mask", "hair serum", "hair gel", "hair wax", "hair"), "hair", "mask"),
    (("body lotion", "lotion", "body butter", "cream"), "body", "lotion"),
    (("soap", "body wash", "bodywash", "shower"), "body", "soap"),
    (("scrub", "exfol"), "body", "scrub"),
    (("deo", "perfume", "talc", "powder"), "body", "other"),
    (("protein", "whey", "creatine", "multivit", "omega", "supplement", "biotin"), "other", "supplement"),
]
DEFAULT_USE = {
    "cleanser": ("both", "daily", "Geele chehre pe lagao, 30 sec halka massage, thande paani se dho do."),
    "toner": ("both", "daily", "Cleanse ke baad cotton ya haath se halka lagao."),
    "serum": ("pm", "daily", "2-3 boond, saaf chehre pe, phir moisturizer. Naya active ho to hafte mein 2 baar se shuru."),
    "moisturizer": ("both", "daily", "Cleanse ke baad patli layer, chehra + gardan."),
    "sunscreen": ("am", "daily", "Subah ka last step, 2 ungli jitna; bahar ho to 2-3 ghante mein dobara."),
    "mask": ("weekly", "1-2x week", "Saaf skin pe 10-15 min, phir dho do."),
    "shampoo": ("wash", "2-3x week", "Geele baal, scalp pe massage, achhe se dho do."),
    "conditioner": ("wash", "2-3x week", "Sirf lambai pe, 2 min baad dho do (scalp pe nahi)."),
    "oil": ("weekly", "1-2x week", "Halka garam, 5 min scalp massage, 30-60 min baad shampoo."),
    "lotion": ("any", "daily", "Nahane ke baad, halki geeli skin pe."),
    "soap": ("wash", "daily", "Nahate waqt; chehre pe body soap mat lagao."),
    "scrub": ("weekly", "1 x week", "Geeli skin pe halka gol-gol, zyada ragdo mat."),
    "supplement": ("any", "daily", "Packet pe likhi dose; doctor/dietitian se confirm karo."),
}


def guess(name):
    n = name.lower()
    for words, cat, kind in KINDS:
        if any(w in n for w in words):
            return cat, kind
    return "other", "other"


def _norm_tokens(s):
    return {w for w in re.findall(r"[a-z0-9]{3,}", s.lower())}


def normalize(u, d):
    name = str(d.get("name") or "").strip()[:60]
    if not name:
        return None
    cat, kind = guess(name + " " + str(d.get("kind") or ""))
    cat = d.get("cat") if d.get("cat") in CATS else cat
    kind = (d.get("kind") or kind or "other").lower()[:20]
    dw, df, du = DEFAULT_USE.get(kind, ("any", "", ""))
    return {"name": name, "brand": str(d.get("brand") or "")[:30], "cat": cat, "kind": kind,
            "when": d.get("when") if d.get("when") in ("am", "pm", "both", "wash", "weekly", "any") else dw,
            "freq": str(d.get("freq") or df)[:30], "how_to_use": str(d.get("how_to_use") or du)[:260],
            "cautions": str(d.get("cautions") or "")[:200]}


def add(u, items, photo=None):
    """items: list of dicts (name required). Returns list of (product, is_new)."""
    out = []
    for d in items or []:
        n = normalize(u, d)
        if not n:
            continue
        have = None
        for p in u["products"]:
            if p["status"] == "active" and (p["name"].lower() == n["name"].lower() or (_norm_tokens(p["name"]) and _norm_tokens(p["name"]) == _norm_tokens(n["name"]))):
                have = p
                break
        if have:
            for k, v in n.items():
                if v and k != "name":
                    have[k] = v
            if photo:
                have["photo"] = photo
            out.append((have, False))
        else:
            n.update({"id": store.next_id(u), "added": store.today_key(u), "used": [], "status": "active"})
            if photo:
                n["photo"] = photo
            if len([p for p in u["products"]]) >= 120:
                u["products"] = [p for p in u["products"] if p["status"] == "active"][-100:]
            u["products"].append(n)
            out.append((n, True))
    return out


def active(u):
    return [p for p in u["products"] if p["status"] == "active"]


def get(u, pid):
    for p in u["products"]:
        if p["id"] == int(pid):
            return p
    return None


def find(u, q):
    qt = _norm_tokens(q)
    best, score = None, 0
    for p in active(u):
        s = len(qt & _norm_tokens(p["name"] + " " + p.get("brand", "") + " " + p.get("kind", "")))
        if p["name"].lower() in q.lower():
            s += 3
        if s > score:
            best, score = p, s
    return best if score else None


def mark_used(u, p):
    t = store.today_key(u)
    if t not in p["used"]:
        p["used"].append(t)
    p["used"] = p["used"][-60:]
    store.day(u)["care"]["prod.%s" % p["id"]] = True


def used_today(u, p):
    return store.today_key(u) in p.get("used", [])


# ---------------------------------------------------------------- screens
def card(p):
    lines = ["%s %s" % (ai.esc(p["name"]), ("(%s)" % ai.esc(p["brand"])) if p.get("brand") and p["brand"].lower() not in p["name"].lower() else ""),
             "%s · %s · %s%s" % (CATS.get(p["cat"], "📦"), p["kind"], p["when"], (" · " + p["freq"]) if p.get("freq") else "")]
    if p.get("how_to_use"):
        lines.append("📋 " + p["how_to_use"])
    if p.get("cautions"):
        lines.append("⚠ " + p["cautions"])
    lines.append("Last use: %s | %d baar" % (p["used"][-1] if p.get("used") else "—", len(p.get("used", []))))
    return "\n".join(ai.esc(x) for x in lines)


def show_products(u, edit=None):
    items = active(u)
    if not items:
        txt = "🧪 Shelf khali hai.\nJo bhi product tere paas hai (face / hair / body / kuch bhi) uska naam likh, ya product ki photo bhej. Main yaad rakhungi aur batati rahungi kab/kaise lagana hai."
        kb = ik([[("➕ Product add", "pr:add")]])
    else:
        lines = ["🧪 Tera shelf (%d):" % len(items)]
        rows = []
        for cat, lab in CATS.items():
            grp = [p for p in items if p["cat"] == cat]
            if grp:
                lines.append(lab)
                lines += ["• %s%s" % (ai.esc(p["name"]), " ✅" if used_today(u, p) else "") for p in grp]
                rows += [[("%s" % p["name"][:34], "pr:v:%d" % p["id"])] for p in grp]
        rows.append([("➕ Add", "pr:add"), ("🧠 Routine banao", "pr:rgen")])
        rows.append([("📅 Aaj kya lagau?", "pr:today"), ("📋 Mera routine", "pr:routine")])
        txt, kb = "\n".join(lines), ik(rows)
    return tg.edit(u["id"], edit, txt, kb) if edit else say(u, txt, kb)


def show_product(u, pid, edit=None):
    p = get(u, pid)
    if not p:
        return show_products(u, edit)
    kb = ik([[("✅ Aaj use kiya", "pr:use:%d" % p["id"]), ("🏁 Khatam", "pr:fin:%d" % p["id"])],
             [("🗑 Remove", "pr:del:%d" % p["id"]), ("⬅ Back", "pr:list")]])
    txt = card(p)
    return tg.edit(u["id"], edit, txt, kb) if edit else say(u, txt, kb)


def ask_add(u):
    u["state"] = {"step": "prod_add"}
    say(u, "🧪 Product ka naam likh (ek ya kai, comma laga ke) ya uski photo bhej. Face, hair, body, supplement, kuch bhi, I got you.")


def add_from_text(u, text, hist=None):
    j = ai.understand(u, text, hist) if llm.enabled() else ai.regex_parse(text)
    prods = j.get("products") if isinstance(j, dict) else None
    if not prods:
        names = [x.strip() for x in re.split(r",|\baur\b|\band\b|\n", re.sub(r"(?i)^(mere pa(?:a)?s|product:?)\s*", "", text)) if x.strip()]
        prods = [{"name": n[:60]} for n in names][:8]
    res = add(u, prods)
    if not res:
        say(u, "Hmm samajh nahi aaya 😅 Product ka naam likh, jaise: Cetaphil face wash.")
        return
    u["state"] = {}
    announce(u, res, j.get("reply") if isinstance(j, dict) else None)


def announce(u, res, comment=None):
    lines = []
    for p, new in res:
        lines.append("%s %s (%s, %s)" % ("✅ Add:" if new else "🔄 Update:", ai.esc(p["name"]), p["cat"], p["kind"]))
    if len(res) == 1:
        lines.append(card(res[0][0]))
    if comment:
        lines.append(ai.esc(comment))
    kb = ik([[("🧪 Shelf", "pr:list"), ("🧠 Routine banao", "pr:rgen")]])
    say(u, "\n".join(lines), kb)


# ---------------------------------------------------------------- routine
def routine_rule(u):
    ps = active(u)
    def pick(kinds, whens):
        out = []
        for k in kinds:
            for p in ps:
                if p["kind"] == k and p["when"] in whens:
                    out.append({"step": k, "product": p["name"], "note": p.get("freq", "")})
        return out
    j = {"am": pick(["cleanser", "toner", "serum", "moisturizer", "sunscreen"], ("am", "both", "any")),
         "pm": pick(["cleanser", "toner", "serum", "moisturizer"], ("pm", "both", "any")),
         "hair": pick(["shampoo", "conditioner"], ("wash", "any")), "body": pick(["soap", "lotion"], ("wash", "any")),
         "weekly": [], "warnings": [], "missing": []}
    for i, p in enumerate([p for p in ps if p["when"] == "weekly"]):
        j["weekly"].append({"day": ["Sun", "Wed", "Sat"][i % 3], "what": p["kind"], "product": p["name"]})
    kinds = {p["kind"] for p in ps}
    if "sunscreen" not in kinds and any(p["cat"] == "face" for p in ps):
        j["missing"].append("Sunscreen (subah ke liye)")
    return j


def make_routine(u):
    j = ai.routine_json(u) if llm.enabled() else None
    if not j or not isinstance(j, dict):
        j = routine_rule(u)
    u["routine"] = {"json": j, "date": store.today_key(u)}
    return u["routine"]


def routine_text(r):
    j = r.get("json") or {}
    lines = []

    def block(title, key):
        xs = j.get(key) or []
        if xs:
            lines.append(title)
            for i, x in enumerate(xs):
                nm = x.get("product") or x.get("step") or ""
                lines.append("%d. %s%s" % (i + 1, ai.esc(nm), (" - " + ai.esc(x["note"])) if x.get("note") else ""))
    block("🌅 Subah", "am")
    block("🌙 Raat", "pm")
    block("💇 Hair", "hair")
    block("🦶 Body", "body")
    wk = j.get("weekly") or []
    if wk:
        lines.append("📅 Weekly")
        lines += ["• %s: %s" % (ai.esc(x.get("day", "")), ai.esc((x.get("what") or "") + (" - " + x["product"] if x.get("product") else ""))) for x in wk]
    for w in (j.get("warnings") or [])[:3]:
        lines.append("⚠ " + ai.esc(w))
    for m in (j.get("missing") or [])[:2]:
        lines.append("➕ Chahiye (optional): " + ai.esc(m))
    return "\n".join(lines) or "Routine khali hai - pehle products add kar."


def show_routine(u, edit=None, regenerate=False):
    if not active(u):
        return show_products(u, edit)
    if regenerate or not u.get("routine"):
        tg.typing(u["id"])
        make_routine(u)
    txt = "🧠 Tere products se routine\n" + routine_text(u["routine"])
    kb = ik([[("🔄 Dobara banao", "pr:rgen"), ("🧪 Shelf", "pr:list")]])
    return tg.edit(u["id"], edit, txt, kb) if edit else say(u, txt, kb)


def slot_steps(u, slot):
    """'Cetaphil > Moisturizer > Sunscreen' for am / pm from the saved routine (or rules)."""
    r = u.get("routine")
    j = (r or {}).get("json") or (routine_rule(u) if active(u) else {})
    xs = j.get(slot) or []
    return " > ".join((x.get("product") or x.get("step", "")) for x in xs)


def weekly_today(u, wd):
    r = u.get("routine")
    j = (r or {}).get("json") or {}
    return [x for x in (j.get("weekly") or []) if str(x.get("day", ""))[:3].title() == WD[wd]]


def today_text(u):
    wd = store.now_local(u).weekday()
    am, pm = slot_steps(u, "am"), slot_steps(u, "pm")
    lines = ["📅 Aaj (%s)" % WD[wd]]
    if am:
        lines.append("🌅 " + ai.esc(am))
    if pm:
        lines.append("🌙 " + ai.esc(pm))
    for x in weekly_today(u, wd):
        lines.append("⭐ Aaj special: %s %s" % (ai.esc(x.get("what", "")), ai.esc(x.get("product", ""))))
    if len(lines) == 1:
        return "Pehle shelf mein products add kar, phir routine bana dungi."
    return "\n".join(lines)


# ---------------------------------------------------------------- callbacks
def handle_cb(u, a, mid):
    act = a[1]
    if act == "list":
        show_products(u, edit=mid)
    elif act == "add":
        ask_add(u)
    elif act == "v":
        show_product(u, a[2], edit=mid)
    elif act == "use":
        p = get(u, a[2])
        if p:
            mark_used(u, p)
            show_product(u, p["id"], edit=mid)
            return "Noted ✅"
    elif act == "fin":
        p = get(u, a[2])
        if p:
            p["status"] = "finished"
            say(u, "🏁 %s khatam. Naya laana ho to bata, shelf se hata diya." % ai.esc(p["name"]))
            show_products(u)
    elif act == "del":
        tg.edit(u["id"], mid, "Pakka remove karna hai?", ik([[("🗑 Haan", "pr:delok:%s" % a[2]), ("⬅ Nahi", "pr:v:%s" % a[2])]]))
    elif act == "delok":
        u["products"] = [p for p in u["products"] if p["id"] != int(a[2])]
        show_products(u, edit=mid)
        return "Removed"
    elif act == "rgen":
        show_routine(u, regenerate=True)
    elif act == "routine":
        show_routine(u)
    elif act == "today":
        say(u, today_text(u))
    return ""
