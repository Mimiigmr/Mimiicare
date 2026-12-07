"""OpenAI-compatible chat client (works with Gemini, OpenAI, OpenRouter, Groq...). Vision supported."""
import base64
import json
import re
import urllib.request
import urllib.error

from . import config


def enabled():
    return bool(config.llm_key())


def chat(system, user, images=None, history=None, json_mode=False, max_tokens=900, temperature=0.8):
    """Return the model text, or None on any failure."""
    if not enabled():
        return None
    msgs = [{"role": "system", "content": system}]
    for role, text in history or []:
        msgs.append({"role": role, "content": text})
    if images:
        content = [{"type": "text", "text": user}]
        for data, mime in images:
            b64 = base64.b64encode(data).decode()
            content.append({"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (mime, b64)}})
    else:
        content = user
    msgs.append({"role": "user", "content": content})
    body = {"model": config.llm_model(), "messages": msgs, "max_tokens": max_tokens, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    body.update(config.llm_extra())
    req = urllib.request.Request(
        config.llm_base() + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + config.llm_key(), "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=55) as r:
            d = json.loads(r.read().decode())
        return (d["choices"][0]["message"]["content"] or "").strip()
    except urllib.error.HTTPError as e:
        print("LLM HTTP error", e.code, e.read().decode()[:300])
    except Exception as e:  # noqa
        print("LLM error", e)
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


def can_hear():
    """Voice notes work with the native Gemini endpoint only (OpenAI-compatible APIs don't take ogg)."""
    return enabled() and "generativelanguage.googleapis.com" in config.llm_base()


def hear(data, mime, prompt):
    """Transcribe/understand an audio clip (Telegram voice = audio/ogg). Returns text or None."""
    if not can_hear():
        return None
    body = {"contents": [{"parts": [{"text": prompt},
                                    {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}]}]}
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % config.llm_model(),
        data=json.dumps(body).encode(),
        headers={"x-goog-api-key": config.llm_key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=55) as r:
            d = json.loads(r.read().decode())
        return d["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:  # noqa
        print("LLM hear error", e)
        return None
