"""Offline test of the Gemini key x model circle. Run: python3 tests/llm_test.py"""
import os, sys, json, io, urllib.error
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update({"LLM_API_KEYS": "K1,K2,K3", "LLM_REASONING": "low"})
os.environ.pop("LLM_MODELS", None); os.environ.pop("LLM_MODEL", None)
from fitbot import llm, config

bad = [0]
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, ("" if cond else extra))
    if not cond: bad[0] += 1

calls, plan = [], {}
def err(code, body=""): return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(body.encode()))
def fake_http(url, headers, body, timeout):
    key = headers["Authorization"].split()[-1]; model = body["model"]
    calls.append((key, model, "reasoning_effort" in body, "response_format" in body, [m["role"] for m in body["messages"]]))
    b = plan.get((key, model), "ok")
    if b == "429": raise err(429, '{"error":{"details":[{"retryDelay":"20s"}]}}')
    if b == "429day": raise err(429, "Quota exceeded: requests per day")
    if b == "404": raise err(404, "model not found")
    if b == "403": raise err(403, "API key not valid")
    if b == "empty": return {"choices": [{"message": {"content": ""}}]}
    if b == "badjson": return {"choices": [{"message": {"content": '{"intent":"me'}}]}
    if b == "400r" and "reasoning_effort" in body: raise err(400, "unknown field reasoning_effort")
    return {"choices": [{"message": {"content": json.dumps({"intent": "chat", "reply": "ok %s %s" % (key, model)})}}]}
llm._http = fake_http
def fresh(): llm.reset_state(); calls.clear(); plan.clear()
def first_combo():
    llm.reset_state(); o = llm._order(config.llm_models(), 3); llm.reset_state(); return config.llm_keys()[o[0][0]], o[0][1]

check("3 keys parsed", config.llm_keys() == ["K1", "K2", "K3"])
check("default circle = latest free Gemini models", config.llm_models()[:4] == ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], config.llm_models())

fresh(); seen = set()
for _ in range(15): llm.chat("s", "u"); seen.add(calls[-1][:2])
check("calls rotate over many different key/model combos", len(seen) >= 10, len(seen))
check("consecutive calls differ", len({c[:2] for c in calls[:4]}) == 4)

for bad_kind in ("429", "429day", "404", "403", "empty"):
    fresh(); k, m = first_combo(); plan[(k, m)] = bad_kind
    out = llm.chat("s", "u")
    check("%s on first combo -> next combo answers" % bad_kind, out is not None and calls[0][:2] == (k, m) and calls[1][:2] != (k, m) and len(calls) == 2, calls)
fresh(); k, m = first_combo(); plan[(k, m)] = "429"; llm.chat("s", "u"); n = len(calls)
for _ in range(20): llm.chat("s", "u")
check("a rate-limited combo is left alone (cooldown)", sum(1 for c in calls[n:] if c[:2] == (k, m)) == 0)
check("cooldown from retryDelay is short, daily quota is long", llm._cooldown_for(429, '"retryDelay":"20s"', 0) < 30 and llm._cooldown_for(429, "per day", 0) >= 3 * 3600)

fresh(); k, m = first_combo(); plan[(k, m)] = "badjson"; out = llm.chat("s", "u", json_mode=True)
check("truncated JSON never reaches the user (next combo used)", out is not None and llm.parse_json(out) is not None and len(calls) == 2)

fresh()
for kk in config.llm_keys():
    for mm in config.llm_models(): plan[(kk, mm)] = "400r"
llm.chat("s", "u")
check("HTTP 400 on reasoning_effort -> retried without it", calls[0][2] is True and calls[1][2] is False, calls[:2])

fresh()
for kk in config.llm_keys():
    for mm in config.llm_models(): plan[(kk, mm)] = "429"
check("everything failing -> None, bounded by LLM_MAX_TRIES", llm.chat("s", "u") is None and len(calls) == config.llm_max_tries())

fresh()
for _ in range(20): llm.chat("s", "u", images=[(b"x", "image/jpeg")])
check("images are never sent to Gemma", not any(c[1].startswith("gemma") for c in calls))
fresh()
for _ in range(20): llm.chat("s", "u")
check("text calls do use the Gemma fallback in the circle", any(c[1].startswith("gemma") for c in calls))
g = [c for c in calls if c[1].startswith("gemma")][0]
check("Gemma request: no system role, no reasoning/json extras", "system" not in g[4] and g[2] is False and g[3] is False, g)

st = llm.status(); check("status never contains keys", "K1" not in json.dumps(st) and st["keys"] == 3 and st["combos"] == 15)
os.environ["LLM_API_KEYS"] = ""; os.environ.pop("LLM_API_KEY", None)
check("no key -> disabled, chat returns None", llm.enabled() is False and llm.chat("s", "u") is None)
print("\nFAILED:", bad[0]); sys.exit(1 if bad[0] else 0)
