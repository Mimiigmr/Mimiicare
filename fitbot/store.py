"""Storage: Upstash Redis REST (works great on Vercel, no pip package needed).
If no Redis env vars are set, falls back to in-memory (good for tests, NOT for production
because serverless memory is wiped between requests)."""
import copy
import datetime
import json
import threading
import time
import urllib.request

from . import config

REM_KEYS = ["water", "meals", "workout", "care", "sleep", "weigh", "report", "products"]
_MEM = {}
_SETS = {}
_LISTS = {}

DEFAULTS = {
    "profile": {}, "state": {}, "weights": [], "days": {}, "photos": [], "chat": [], "last_upd": 0,
    "products": [], "routine": None, "custom": [], "measures": [], "facts": [], "summary": "", "mem_upto": 0, "fid": 0,
    "media": [],
}


def utcnow():
    """Naive UTC 'now' (datetime.utcnow is deprecated in 3.12)."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def utc_from_ts(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).replace(tzinfo=None)


def using_redis():
    return bool(config.redis_url() and config.redis_token() and not config.mongo_uri())


def backend():
    """mongo (MONGO_URI) > redis (Upstash) > memory (lost on restart - tests only)."""
    return "mongo" if config.mongo_uri() else ("redis" if using_redis() else "memory")


# ---- per-user lock: scheduler thread and incoming messages must never overwrite each other
_LOCKS = {}
_LOCKS_GUARD = threading.Lock()


def user_lock(uid):
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(int(uid), threading.RLock())


# ---- MongoDB backend (pip install pymongo). Three collections: kv, sets, lists.
_MONGO_DB = None


def _db():
    global _MONGO_DB
    if _MONGO_DB is None:
        from pymongo import MongoClient
        _MONGO_DB = MongoClient(config.mongo_uri(), serverSelectionTimeoutMS=8000)[config.mongo_db()]
        try:
            _MONGO_DB.lists.create_index([("k", 1), ("s", 1)])
        except Exception as e:  # noqa
            print("mongo index failed", e)
    return _MONGO_DB


def _m_lrange(k, start, stop):
    c = _db().lists
    if stop == -1 and start < 0:
        rows = list(c.find({"k": k}).sort("s", -1).limit(-start))[::-1]
    elif stop == -1:
        rows = list(c.find({"k": k}).sort("s", 1).skip(start))
    else:
        rows = list(c.find({"k": k}).sort("s", 1))
        n = len(rows)
        a = start + n if start < 0 else start
        b = stop + n if stop < 0 else stop
        rows = rows[max(0, a):b + 1]
    return [r["v"] for r in rows]


def _cmd(*args):
    req = urllib.request.Request(
        config.redis_url(),
        data=json.dumps(list(args)).encode(),
        headers={"Authorization": "Bearer " + config.redis_token(), "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode()).get("result")


def get(key):
    k = config.prefix() + key
    if backend() == "mongo":
        d = _db().kv.find_one({"_id": k})
        raw = d["v"] if d else None
    else:
        raw = _cmd("GET", k) if using_redis() else _MEM.get(k)
    return json.loads(raw) if raw else None


def put(key, obj):
    k = config.prefix() + key
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if backend() == "mongo":
        _db().kv.replace_one({"_id": k}, {"_id": k, "v": raw}, upsert=True)
    elif using_redis():
        _cmd("SET", k, raw)
    else:
        _MEM[k] = raw


def sadd(name, member):
    k = config.prefix() + name
    if backend() == "mongo":
        _db().sets.update_one({"_id": k}, {"$addToSet": {"m": str(member)}}, upsert=True)
    elif using_redis():
        _cmd("SADD", k, str(member))
    else:
        _SETS.setdefault(k, set()).add(str(member))


def smembers(name):
    k = config.prefix() + name
    if backend() == "mongo":
        d = _db().sets.find_one({"_id": k})
        return d["m"] if d else []
    if using_redis():
        return _cmd("SMEMBERS", k) or []
    return sorted(_SETS.get(k, set()))


# ---- lists (full chat log lives here so nothing is ever forgotten)
def rpush(name, obj):
    k = config.prefix() + name
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if backend() == "mongo":
        _db().lists.insert_one({"k": k, "s": time.time_ns(), "v": raw})
        return _db().lists.count_documents({"k": k})
    if using_redis():
        return _cmd("RPUSH", k, raw)
    _LISTS.setdefault(k, []).append(raw)
    return len(_LISTS[k])


def lrange(name, start, stop):
    k = config.prefix() + name
    if backend() == "mongo":
        rows = _m_lrange(k, start, stop)
    else:
        rows = (_cmd("LRANGE", k, start, stop) or []) if using_redis() else _py_range(_LISTS.get(k, []), start, stop)
    out = []
    for r in rows:
        try:
            out.append(json.loads(r))
        except Exception:
            pass
    return out


def _py_range(lst, start, stop):
    n = len(lst)
    s = start + n if start < 0 else start
    e = stop + n if stop < 0 else stop
    return lst[max(0, s):e + 1]


def llen(name):
    k = config.prefix() + name
    if backend() == "mongo":
        return _db().lists.count_documents({"k": k})
    return int(_cmd("LLEN", k) or 0) if using_redis() else len(_LISTS.get(k, []))


def ltrim(name, start, stop):
    k = config.prefix() + name
    if backend() == "mongo":
        if stop == -1 and start < 0:      # keep only the newest N
            edge = list(_db().lists.find({"k": k}).sort("s", -1).skip(-start - 1).limit(1))
            if edge:
                _db().lists.delete_many({"k": k, "s": {"$lt": edge[0]["s"]}})
    elif using_redis():
        _cmd("LTRIM", k, start, stop)
    else:
        _LISTS[k] = _py_range(_LISTS.get(k, []), start, stop)


# ---------------------------------------------------------------- users
def new_user(uid, name=""):
    u = {"id": uid, "name": name or "bro", "created": time.time(), "tz": config.default_tz(), "mode": "roast",
         "rem": {"on": {k: True for k in REM_KEYS}, "sent": {}, "snooze": [], "times": {}}}
    return _upgrade(u)


def _upgrade(u):
    for k, v in DEFAULTS.items():
        if k not in u:
            u[k] = copy.deepcopy(v)
    rem = u.setdefault("rem", {})
    rem.setdefault("on", {})
    for k in REM_KEYS:
        rem["on"].setdefault(k, True)
    rem.setdefault("sent", {})
    rem.setdefault("snooze", [])
    rem.setdefault("times", {})
    return u


def load_user(uid, name=""):
    u = get("u:%s" % uid)
    if not u:
        u = new_user(uid, name)
        sadd("users", uid)
        return u
    return _upgrade(u)


def archive_days(u, keep=45):
    """Old days move to monthly archive keys - nothing is ever deleted."""
    old = sorted(u["days"])[:-keep]
    by = {}
    for d in old:
        by.setdefault(d[:7], {})[d] = u["days"][d]
    for month, items in by.items():
        k = "arch:%s:%s" % (u["id"], month)
        cur = get(k) or {}
        cur.update(items)
        put(k, cur)
    for d in old:
        u["days"].pop(d, None)


def save_user(u):
    if u.get("_deleted"):          # /deletedata was run in this request: never write the document back
        return
    try:
        archive_days(u)
    except Exception as e:  # noqa
        print("archive failed", e)
    u["weights"] = u["weights"][-2000:]
    u["photos"] = u["photos"][-300:]
    u["media"] = u["media"][-200:]
    u["chat"] = []          # legacy field, the real log is in the Redis list
    sent = u["rem"].get("sent", {})
    if len(sent) > 160:
        for k in sorted(sent)[:-100]:
            sent.pop(k, None)
    put("u:%s" % u["id"], u)


def all_user_ids():
    return [int(x) for x in smembers("users")]


def next_id(u):
    u["fid"] = u.get("fid", 0) + 1
    return u["fid"]


# ---------------------------------------------------------------- time helpers
def now_local(u, now_utc=None):
    n = now_utc or utcnow()
    return n + datetime.timedelta(minutes=u.get("tz", 330))


def today_key(u, now_utc=None):
    return now_local(u, now_utc).strftime("%Y-%m-%d")


def day(u, key=None):
    """Get (and create) the log for a day."""
    key = key or today_key(u)
    d = u["days"].get(key)
    if d is None:
        d = {"water": 0, "meals": [], "kcal": 0, "protein": 0, "workouts": [], "care": {}, "sleep": None, "notes": []}
        u["days"][key] = d
    return d


# ---------------------------------------------------------------- deletion (/deletedata)
def _delete(key):
    k = config.prefix() + key
    if backend() == "mongo":
        _db().kv.delete_one({"_id": k})
    elif using_redis():
        _cmd("DEL", k)
    else:
        _MEM.pop(k, None)


def _ldel(name):
    k = config.prefix() + name
    if backend() == "mongo":
        _db().lists.delete_many({"k": k})
    elif using_redis():
        _cmd("DEL", k)
    else:
        _LISTS.pop(k, None)


def _srem(name, member):
    k = config.prefix() + name
    if backend() == "mongo":
        _db().sets.update_one({"_id": k}, {"$pull": {"m": str(member)}})
    elif using_redis():
        _cmd("SREM", k, str(member))
    else:
        _SETS.get(k, set()).discard(str(member))


def wipe_user(u):
    """Remove EVERYTHING we hold about this user: profile doc, chat log, archived months, user-index entry."""
    uid = u["id"]
    try:
        c = utc_from_ts(u.get("created", time.time())).date().replace(day=1)
        end = utcnow().date().replace(day=1)
        while c <= end:
            _delete("arch:%s:%s" % (uid, c.strftime("%Y-%m")))
            c = (c.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
    except Exception as e:  # noqa
        print("wipe archive failed", e)
    _ldel("chat:%s" % uid)
    _delete("u:%s" % uid)
    _srem("users", uid)
    u["_deleted"] = True
