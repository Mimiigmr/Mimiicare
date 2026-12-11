"""LLM client (OpenAI-compatible, tuned for the Gemini free tier).

Every call goes round-robin over ALL (api key x model) combinations, so the free quota is spread out:
  LLM_API_KEYS = key1,key2,key3,key4,key5          (any number)
  LLM_MODELS   = gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemma-4-31b-it

If a combo fails (429 / 5xx / timeout / empty answer / broken JSON) the next combo answers instead. A failing combo
is put on a cooldown (429 -> retry-after or 60s..15min, daily quota -> 3h, dead key -> 24h, unknown model -> 12h)
so we do not keep burning requests on it.

IMPORTANT: Google applies Gemini free-tier limits per Google Cloud PROJECT (not per key) and per model.
Keys created inside the same project share one quota. Rotating models is always fine; rotating keys of several
projects is a grey area in Google's API terms - read them before relying on it.
"""
import base64
import json
import re
import threading
import time
import urllib.error
import urllib.request

from . import config

_LOCK = threading.Lock()
_COOL = {}                       # (key_index, model) -> {"until": ts, "fails": n}
_NO_REASON = set()               # models that rejected reasoning_effort (learned at runtime)
_NO_JSONMODE = set()             # models that rejected response_format (learned at runtime)
_RR = [0]
_STATS = {"ok": 0, "fail": 0, "by_model": {}, "last_error": ""}


# ---------------------------------------------------------------- helpers
def enabled():
    return bool(config.llm_keys())


def is_gemma(model):
    return str(model).lower().startswith("gemma")


def _now():
    return time.time()


def _order(models, nkeys):
    """All (key_idx, model) pairs, interleaved so that neighbours differ in BOTH key and model, rotated every call."""
    m = len(models)
    if not m or not nkeys:
        return []
    pairs, seen = [], set()
    for n in range(m * nkeys):
        mi = n % m
        ki = (n // m + mi) % nkeys
        if (ki, mi) not in seen:
            seen.add((ki, mi))
            pairs.append((ki, models[mi]))
    with _LOCK:
        start = _RR[0] % len(pairs)
        _RR[0] += 1
    return pairs[start:] + pairs[:start]


def _available(pairs):
    t = _now()
    with _LOCK:
        return [p for p in pairs if _COOL.get(p, {}).get("until", 0) <= t]


def _penalise(combo, seconds, hard=False):
    with _LOCK:
        c = _COOL.setdefault(combo, {"until": 0, "fails": 0})
        c["fails"] = c["fails"] + 1 if not hard else max(1, c["fails"])
        c["until"] = _now() + seconds


def _ok(combo, model):
    with _LOCK:
        _COOL.pop(combo, None)
        _STATS["ok"] += 1
        _STATS["by_model"][model] = _STATS["by_model"].get(model, 0) + 1


def _fail(combo, why):
    with _LOCK:
        _STATS["fail"] += 1
        _STATS["last_error"] = str(why)[:140]
    print("LLM fail key#%d %s -> %s" % (combo[0] + 1, combo[1], str(why)[:160]))


def _cooldown_for(code, body, fails):
    """Seconds to leave a combo alone after an HTTP error."""
    b = (body or "").lower()
    if code == 429:
        m = re.search(r'retry(?:delay)?["\s:in]*?(\d+(?:\.\d+)?)\s*s', b)
        if m:
            return min(3600, max(5, float(m.group(1)) + 1))
        if any(w in b for w in ("perday", "per day", "daily", "per_day")):
            return 3 * 3600
        return min(900, 60 * (2 ** min(fails, 4)))
    if code in (401, 403) or "api key not valid" in b or "api_key_invalid" in b:
        return 24 * 3600 if ("api key" in b or code == 401) else 6 * 3600
    if code == 404:
        return 12 * 3600
    if code == 400:
        return 600
    return min(300, 30 * (fails + 1))          # 5xx, timeouts, network


def _http(url, headers, body, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


# ---------------------------------------------------------------- chat
def _build_body(model, system, user, images, history, json_mode, max_tokens, temperature, reason, jmode):
    gemma = is_gemma(model)
    turns = list(history or [])
    msgs = []
    if gemma:                                    # Gemma has no system role: fold it into the first user turn
        if turns and turns[0][0] == "user":
            turns[0] = ("user", "%s\n\n---\n%s" % (system, turns[0][1]))
        else:
            user = "%s\n\n---\n%s" % (system, user)
    else:
        msgs.append({"role": "system", "content": system})
    for role, text in turns:
        msgs.append({"role": role, "content": text})
    if images:
        content = [{"type": "text", "text": user}]
        for data, mime in images:
            content.append({"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (mime, base64.b64encode(data).decode())}})
    else:
        content = user
    msgs.append({"role": "user", "content": content})
    body = {"model": model, "messages": msgs, "max_tokens": max_tokens, "temperature": temperature}
    if reason and not gemma:
        body["reasoning_effort"] = reason
        body["max_tokens"] = max_tokens + 1024            # thinking tokens count against max_tokens
    if json_mode and jmode and not gemma:
        body["response_format"] = {"type": "json_object"}
    body.update(config.llm_extra())
    return body


def _try_combo(combo, system, user, images, history, json_mode, max_tokens, temperature, timeout):
    """One (key, model) attempt. Returns text. Raises urllib.error.HTTPError / other for the caller to classify."""
    ki, model = combo
    key = config.llm_keys()[ki]
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    reason = config.llm_reasoning() if (model not in _NO_REASON and not is_gemma(model)) else ""
    jmode = model not in _NO_JSONMODE
    dropped = []
    for _ in range(3):                                   # HTTP 400 -> retry once without each optional extra
        body = _build_body(model, system, user, images, history, json_mode, max_tokens, temperature, reason, jmode)
        try:
            d = _http(config.llm_base() + "/chat/completions", headers, body, timeout)
        except urllib.error.HTTPError as e:
            raw = e.read().decode(errors="ignore")
            if e.code == 400 and reason:
                reason = ""
                dropped.append("reason")
                continue
            if e.code == 400 and json_mode and jmode:
                jmode = False
                dropped.append("json")
                continue
            e.body_text = raw
            raise
        for what in dropped:                             # remember only once the retry actually worked
            (_NO_REASON if what == "reason" else _NO_JSONMODE).add(model)
        ch = (d.get("choices") or [{}])[0]
        return (ch.get("message", {}).get("content") or "").strip()
    return ""


def chat(system, user, images=None, history=None, json_mode=False, max_tokens=900, temperature=0.8):
    """Return the model text, or None when every combo failed. Signature kept for the rest of the bot."""
    keys = config.llm_keys()
    if not keys:
        return None
    models = config.llm_models()
    if images:
        models = [m for m in models if not is_gemma(m)] or models
    pairs = _available(_order(models, len(keys)))
    if not pairs:
        return None
    t0, tries = _now(), 0
    for combo in pairs:
        left = config.llm_deadline() - (_now() - t0)
        if tries >= config.llm_max_tries() or left < 4:
            break
        tries += 1
        try:
            text = _try_combo(combo, system, user, images, history, json_mode, max_tokens, temperature, min(25, left))
        except urllib.error.HTTPError as e:
            body = getattr(e, "body_text", "")
            with _LOCK:
                fails = _COOL.get(combo, {}).get("fails", 0)
            _penalise(combo, _cooldown_for(e.code, body, fails))
            _fail(combo, "HTTP %s %s" % (e.code, re.sub(r"\s+", " ", body)[:100]))
            continue
        except Exception as e:  # noqa  (timeout, DNS, reset...)
            with _LOCK:
                fails = _COOL.get(combo, {}).get("fails", 0)
            _penalise(combo, _cooldown_for(0, "", fails))
            _fail(combo, repr(e))
            continue
        if not text:
            _fail(combo, "empty answer")
            continue
        if json_mode and parse_json(text) is None:
            _fail(combo, "broken JSON")
            continue
        _ok(combo, combo[1])
        return text
    return None


def parse_json(text):
    """Best-effort JSON extraction from a model reply."""
    if not text:
        return None
    t = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(t[a:b + 1])
    except Exception:
        return None


# ---------------------------------------------------------------- voice (native Gemini endpoint)
def can_hear():
    """Voice notes work with the native Gemini endpoint only (OpenAI-compatible APIs don't take ogg)."""
    return enabled() and config.is_gemini_base() and any(not is_gemma(m) for m in config.llm_models())


def hear(data, mime, prompt):
    """Transcribe/understand an audio clip (Telegram voice = audio/ogg). Rotates keys x models too. Returns text or None."""
    if not can_hear():
        return None
    keys = config.llm_keys()
    models = [m for m in config.llm_models() if not is_gemma(m)]
    body = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}]}]}
    t0, tries = _now(), 0
    for combo in _available(_order(models, len(keys))):
        if tries >= config.llm_max_tries() or config.llm_deadline() - (_now() - t0) < 4:
            break
        tries += 1
        ki, model = combo
        try:
            d = _http("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model,
                      {"x-goog-api-key": keys[ki], "Content-Type": "application/json"}, body, 25)
            text = d["candidates"][0]["content"]["parts"][0]["text"].strip()
            if text:
                _ok(combo, model)
                return text
            _fail(combo, "empty transcript")
        except urllib.error.HTTPError as e:
            raw = e.read().decode(errors="ignore")
            _penalise(combo, _cooldown_for(e.code, raw, _COOL.get(combo, {}).get("fails", 0)))
            _fail(combo, "HTTP %s (voice)" % e.code)
        except Exception as e:  # noqa
            _penalise(combo, _cooldown_for(0, "", _COOL.get(combo, {}).get("fails", 0)))
            _fail(combo, repr(e))
    return None


# ---------------------------------------------------------------- status (for /health and /stats; never exposes keys)
def status():
    keys, models = config.llm_keys(), config.llm_models()
    t = _now()
    with _LOCK:
        cooling = sum(1 for v in _COOL.values() if v["until"] > t)
        return {"keys": len(keys), "models": models, "combos": len(keys) * len(models), "cooling": cooling,
                "ok": _STATS["ok"], "fail": _STATS["fail"], "by_model": dict(_STATS["by_model"]),
                "last_error": _STATS["last_error"]}


def reset_state():
    """Tests only."""
    with _LOCK:
        _COOL.clear()
        _NO_REASON.clear()
        _NO_JSONMODE.clear()
        _RR[0] = 0
        _STATS.update({"ok": 0, "fail": 0, "by_model": {}, "last_error": ""})
