"""Long-term memory. Three layers so Mimii never forgets:
1. FULL chat log (every user message, bot reply, photo/sticker/voice description) in a Redis list.
2. FACTS: short durable facts the AI extracts (allergies, likes, plans, injuries, products...). User can view/delete.
3. SUMMARY: rolling AI summary of the whole journey. Old messages are found again by keyword recall."""
import re
import time

from . import config, llm, store

STOP = set("hai hain tha thi the kya mera meri mere mujhe main mai aur bhi nahi nhi karo kar ko ki ka ke se me mein par pe "
           "ho hu hoon raha rahi yeh ye woh wo toh to the and for you that this with have not are was but can".split())


def _key(uid):
    return "chat:%s" % uid


def log(uid, role, text):
    """role: 'u' (user) or 'a' (Mimii)."""
    text = (text or "").strip()
    if not text:
        return
    try:
        n = store.rpush(_key(uid), {"t": int(time.time()), "r": role, "x": text[:900]})
        mx = config.memory_max_log()
        if n and n > mx + 200:
            store.ltrim(_key(uid), -mx, -1)
    except Exception as e:  # noqa
        print("memory.log failed", e)


def recent(uid, n=12):
    try:
        rows = store.lrange(_key(uid), -n, -1)
    except Exception:
        rows = []
    return [("user" if r["r"] == "u" else "assistant", r["x"][:500]) for r in rows]


def total(uid):
    try:
        return store.llen(_key(uid))
    except Exception:
        return 0


def _tokens(t):
    return {w for w in re.findall(r"[a-z0-9ऀ-ॿ]{3,}", t.lower()) if w not in STOP}


def search(uid, query, k=8, skip_last=12, forgot=()):
    """Keyword recall over the whole log (most relevant old messages, chronological)."""
    q = _tokens(query)
    if not q:
        return []
    try:
        rows = store.lrange(_key(uid), -2000, -1)
    except Exception:
        return []
    rows = rows[:-skip_last] if skip_last else rows
    scored = []
    banned = [set(f) for f in forgot if f]
    for i, r in enumerate(rows):
        tk = _tokens(r["x"])
        if any(len(tk & b) >= max(1, min(2, len(b))) for b in banned):   # "forgotten" topics never resurface
            continue
        s = len(q & tk)
        if s:
            scored.append((s, i, r))
    scored.sort(key=lambda a: (-a[0], -a[1]))
    top = sorted(scored[:k], key=lambda a: a[1])
    return [(time.strftime("%d %b", time.gmtime(r["t"] + 19800)), r["r"], r["x"][:200]) for _, _, r in top]


# ---------------------------------------------------------------- facts
def add_facts(u, facts):
    added = []
    have = [f["x"].lower() for f in u["facts"]]
    for f in facts or []:
        f = str(f).strip()[:180]
        if len(f) < 4:
            continue
        fl = f.lower()
        if any(fl == h or fl in h or h in fl for h in have):
            continue
        u["facts"].append({"id": store.next_id(u), "x": f, "d": store.today_key(u)})
        have.append(fl)
        added.append(f)
    if len(u["facts"]) > 400:
        u["facts"] = u["facts"][-400:]
    return added


def _remember_forgotten(u, tokens):
    if tokens:
        fg = u.setdefault("forgot", [])
        t = sorted(tokens)
        if t not in fg:
            fg.append(t)
        del fg[:-50]


def forget_id(u, fid):
    for f in u["facts"]:
        if f["id"] == fid:
            _remember_forgotten(u, _tokens(f["x"]))
    n = len(u["facts"])
    u["facts"] = [f for f in u["facts"] if f["id"] != fid]
    return n != len(u["facts"])


def forget_text(u, text):
    q = _tokens(text)
    if not q:
        return 0
    keep, gone = [], 0
    for f in u["facts"]:
        if len(q & _tokens(f["x"])) >= max(1, min(2, len(q))):
            gone += 1
            _remember_forgotten(u, _tokens(f["x"]))
        else:
            keep.append(f)
    u["facts"] = keep
    return gone


def context(u, query=""):
    """Text block that goes into every AI call."""
    parts = []
    if u.get("summary"):
        parts.append("MEMORY SUMMARY: " + u["summary"])
    if u["facts"]:
        parts.append("THINGS I KNOW ABOUT USER:\n" + "\n".join("- %s" % f["x"] for f in u["facts"][-120:]))
    rec = search(u["id"], query, forgot=u.get("forgot", [])) if query else []
    if rec:
        parts.append("OLD MESSAGES RELATED TO THIS (date, who, text):\n" + "\n".join(
            "- %s %s: %s" % (d, "user" if r == "u" else "me", x) for d, r, x in rec))
    return "\n".join(parts)


# ---------------------------------------------------------------- consolidation (cheap, runs in cron or when backlog is big)
SYS = """Tu ek memory manager hai. Neeche user ke saath Mimii (bot) ki naayi baatein hain.
Purani summary aur known facts bhi diye hain. SIRF JSON return kar:
{"summary":"poori journey ki updated summary, Hinglish, max 1200 characters (purani summary + naya, purana important mat gira)",
 "facts":["naye durable facts jo pehle known facts mein nahi hain, max 12, har ek 1 chhoti line"]}
Facts mein rakh: pasand-napasand, allergy/health baat jo user ne khud batayi, products, routine, schedule, goals, chot, log/rishte jo user ne mention kiye, photo/sticker se jo pata chala. Mood ya ek-din ka data nahi."""


def pending(u):
    t = total(u["id"])
    if u.get("mem_upto", 0) > t:          # the hot log was trimmed below our marker: resume near the tail instead of stalling
        u["mem_upto"] = max(0, t - 30)
    return max(0, t - u.get("mem_upto", 0))


def consolidate(u, min_pending=20):
    if not llm.enabled() or pending(u) < min_pending:
        return False
    n = min(pending(u), 150)
    try:
        rows = store.lrange(_key(u["id"]), -n, -1)
    except Exception:
        return False
    msgs = "\n".join("%s: %s" % ("USER" if r["r"] == "u" else "MIMII", r["x"][:220]) for r in rows)
    known = "\n".join("- " + f["x"] for f in u["facts"][-80:])
    out = llm.chat(SYS, "PURANI SUMMARY:\n%s\n\nKNOWN FACTS:\n%s\n\nNAYI BAATEIN:\n%s" % (u.get("summary", ""), known, msgs),
                   json_mode=True, max_tokens=900, temperature=0.2)
    j = llm.parse_json(out)
    if not j:
        return False
    if j.get("summary"):
        u["summary"] = str(j["summary"])[:1500]
    add_facts(u, j.get("facts") or [])
    u["mem_upto"] = total(u["id"])
    return True


def export_all(u):
    """Everything we hold about the user (for /export)."""
    import datetime
    chat = []
    try:
        chat = store.lrange(_key(u["id"]), 0, -1)
    except Exception:
        pass
    arch = {}
    try:
        c = store.utc_from_ts(u.get("created", time.time())).date().replace(day=1)
        end = datetime.date.today().replace(day=1)
        while c <= end:
            a = store.get("arch:%s:%s" % (u["id"], c.strftime("%Y-%m")))
            if a:
                arch.update(a)
            c = (c.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
    except Exception:
        pass
    return {"user": u, "chat_log": chat, "archived_days": arch}
