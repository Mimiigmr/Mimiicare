"""Render server + Mongo-backend test (offline). Mongo is a hand-written fake of the few pymongo calls store.py uses.
Run: python3 tests/server_test.py"""
import os, sys, json, threading, time, urllib.request, urllib.error, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update({"BOT_TOKEN": "123:TEST", "BASE_URL": "https://demo.example.app", "CRON_SECRET": "cs",
                   "WEBHOOK_SECRET": "ws", "MONGO_URI": "mongodb://fake", "PORT": "0", "SCHEDULER": "0", "AUTO_SETUP": "0"})
from fitbot import store, tg, config, llm
import server

# ---------- fake pymongo
class Cur(list):
    def sort(self, f, d): return Cur(sorted(self, key=lambda r: r[f], reverse=d < 0))
    def skip(self, n): return Cur(self[n:])
    def limit(self, n): return Cur(self[:n])
def match(r, q):
    for k, v in q.items():
        if isinstance(v, dict):
            for op, x in v.items():
                if op == "$lt" and not r.get(k, 0) < x: return False
        elif r.get(k) != v: return False
    return True
class Coll:
    def __init__(s): s.d = []
    def find(s, q=None): return Cur([r for r in s.d if match(r, q or {})])
    def find_one(s, q):
        r = s.find(q); return r[0] if r else None
    def replace_one(s, q, doc, upsert=False):
        s.d = [r for r in s.d if not match(r, q)] + [doc]
    def insert_one(s, doc): s.d.append(doc)
    def update_one(s, q, u, upsert=False):
        r = s.find_one(q)
        if not r:
            r = dict(q); s.d.append(r)
        for k, v in u.get("$addToSet", {}).items():
            r.setdefault(k, [])
            if v not in r[k]: r[k].append(v)
    def count_documents(s, q): return len(s.find(q))
    def delete_many(s, q): s.d = [r for r in s.d if not match(r, q)]
    def create_index(s, *a, **k): pass
class DB:
    def __init__(s): s.kv, s.sets, s.lists = Coll(), Coll(), Coll()
store._MONGO_DB = DB()

FAIL = []
def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: FAIL.append(name)

# ---------- mongo backend
check("backend is mongo", store.backend() == "mongo")
store.put("a", {"x": 1}); check("kv roundtrip", store.get("a") == {"x": 1})
store.put("a", {"x": 2}); check("kv overwrite", store.get("a") == {"x": 2})
store.sadd("s", 5); store.sadd("s", 5); store.sadd("s", 6); check("set dedupe", sorted(store.smembers("s")) == ["5", "6"])
for i in range(10): store.rpush("l", {"i": i}); time.sleep(0.0001)
check("llen", store.llen("l") == 10)
check("lrange tail", [x["i"] for x in store.lrange("l", -3, -1)] == [7, 8, 9])
check("lrange head", [x["i"] for x in store.lrange("l", 0, 2)] == [0, 1, 2])
store.ltrim("l", -4, -1); check("ltrim keeps newest 4", [x["i"] for x in store.lrange("l", 0, -1)] == [6, 7, 8, 9])

# ---------- server on a real socket
SENT = []
tg.call = lambda m, **p: SENT.append((m, p)) or {"ok": True, "message_id": 1}
llm.enabled = lambda: False
srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler); srv.daemon_threads = True
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def req(path, method="GET", data=None, headers=None):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=10) as x: return x.status, x.read(), dict(x.headers)
    except urllib.error.HTTPError as e: return e.code, e.read(), dict(e.headers)

c, b, _ = req("/health"); check("/health 200 + mongo", c == 200 and json.loads(b)["storage"] == "mongo" and json.loads(b)["bot"] == "Mimii")
c, b, h = req("/health", "HEAD"); check("HEAD /health 200 (UptimeRobot)", c == 200 and b == b"")
c, b, _ = req("/app/"); check("/app/ serves index.html", c == 200 and b"<html" in b.lower())
c, b, h = req("/app/app.js"); check("/app/app.js js type", c == 200 and "javascript" in h.get("Content-Type", ""))
c, b, _ = req("/app/exercises.json"); check("exercises.json valid", c == 200 and len(json.loads(b)) > 0)
c, _, _ = req("/app/../fitbot/config.py"); check("path traversal blocked", c in (403, 404))
c, _, _ = req("/app/%2e%2e/server.py"); check("encoded traversal blocked", c in (403, 404))
c, _, _ = req("/nope"); check("404", c == 404)

upd = json.dumps({"update_id": 1, "message": {"message_id": 1, "date": int(time.time()), "chat": {"id": 42, "type": "private"},
      "from": {"id": 42, "first_name": "Tester"}, "text": "/start"}}).encode()
c, _, _ = req("/api/webhook", "POST", upd); check("webhook wrong secret -> 403", c == 403)
c, _, _ = req("/api/webhook", "POST", upd, {"X-Telegram-Bot-Api-Secret-Token": "ws"}); check("webhook ok -> 200", c == 200)
for _ in range(50):
    if any(m == "sendMessage" for m, _ in SENT): break
    time.sleep(0.1)
check("webhook processed in background, reply sent", any(m == "sendMessage" and p.get("chat_id") == 42 for m, p in SENT))
check("user saved in mongo", store.get("u:42") is not None)

c, _, _ = req("/api/cron"); check("cron without key -> 403", c == 403)
c, b, _ = req("/api/cron?key=cs"); check("cron with key -> 200", c == 200 and json.loads(b)["ok"])
c, b, _ = req("/api/cron", headers={"Authorization": "Bearer cs"}); check("cron bearer -> 200", c == 200)
c, _, _ = req("/api/setup?key=bad"); check("setup bad key -> 403", c == 403)
c, b, _ = req("/api/setup?key=cs"); check("setup ok", c == 200 and "webhook" in json.loads(b))
check("setWebhook sent with secret", any(m == "setWebhook" and p.get("secret_token") == "ws" for m, p in SENT))
c, _, _ = req("/api/app", "POST", json.dumps({"initData": "x"}).encode()); check("app bad initData -> 401", c == 401)

# bootstrap idempotent at boot
from fitbot import bootstrap
tg.call = lambda m, **p: SENT.append((m, p)) or ({"url": "https://demo.example.app/api/webhook"} if m == "getWebhookInfo" else {"ok": True})
n = len(SENT); r = bootstrap.run("https://demo.example.app", force=False)
check("boot setup skipped when webhook already set", r.get("webhook") == "already set" and not any(m == "setWebhook" for m, _ in SENT[n:]))

print("\nFAILED: %d" % len(FAIL))
sys.exit(1 if FAIL else 0)
