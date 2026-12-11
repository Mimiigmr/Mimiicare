"""All settings come from environment variables (read lazily so tests can change them)."""
import os


def g(name, default=""):
    return os.environ.get(name, default).strip()


def bot_token():
    return g("BOT_TOKEN")


def webhook_secret():
    """Telegram only accepts A-Z a-z 0-9 _ - (max 256). Anything else (e.g. base64 + / =) is stripped so setWebhook never fails."""
    import re
    return re.sub(r"[^A-Za-z0-9_-]", "", g("WEBHOOK_SECRET"))[:256]


def cron_secret():
    return g("CRON_SECRET")


def base_url():
    """Public https URL of the app. Auto-detected on Render / Vercel; BASE_URL overrides."""
    u = g("BASE_URL") or g("RENDER_EXTERNAL_URL")
    if not u and g("VERCEL_PROJECT_PRODUCTION_URL"):
        u = "https://" + g("VERCEL_PROJECT_PRODUCTION_URL")
    return u.rstrip("/")


DEFAULT_GEMINI_MODELS = "gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemma-4-31b-it"


def llm_keys():
    """All API keys, de-duplicated, in order. Sources: LLM_API_KEYS (comma/space/newline separated), LLM_API_KEY,
    GEMINI_API_KEY(S), LLM_API_KEY_1 ... LLM_API_KEY_10."""
    import re
    raw = [g("LLM_API_KEYS"), g("LLM_API_KEY"), g("GEMINI_API_KEYS"), g("GEMINI_API_KEY")] + [g("LLM_API_KEY_%d" % i) for i in range(1, 11)]
    out = []
    for chunk in raw:
        for k in re.split(r"[,;\s]+", chunk):
            if k and k not in out:
                out.append(k)
    return out


def llm_key():
    """First key (kept for old code)."""
    ks = llm_keys()
    return ks[0] if ks else ""


def llm_base():
    return g("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/")


def is_gemini_base():
    return "generativelanguage.googleapis.com" in llm_base()


def llm_model():
    return g("LLM_MODEL", "gemini-3.8-flash")


def llm_models():
    """Models used in a circle. LLM_MODELS=a,b,c wins. On the Gemini endpoint the default is the latest free-tier list.
    On any other provider only LLM_MODEL is used."""
    import re
    raw = g("LLM_MODELS")
    if not raw and is_gemini_base():
        raw = DEFAULT_GEMINI_MODELS
    ms = [m for m in re.split(r"[,;\s]+", raw) if m] if raw else [llm_model()]
    out = []
    for m in ms:
        if m not in out:
            out.append(m)
    return out


def llm_reasoning():
    """reasoning_effort sent to Gemini models (thinking tokens eat max_tokens). 'low' default; set LLM_REASONING= (empty) to disable."""
    return os.environ.get("LLM_REASONING", "low").strip()


def llm_max_tries():
    return max(1, _int("LLM_MAX_TRIES", 4))


def llm_deadline():
    return max(10, _int("LLM_DEADLINE", 50))


def llm_extra():
    """Optional JSON merged into every LLM request body, e.g. {"reasoning_effort":"low"}."""
    import json
    raw = g("LLM_EXTRA")
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}


def redis_url():
    return g("UPSTASH_REDIS_REST_URL") or g("KV_REST_API_URL")


def redis_token():
    return g("UPSTASH_REDIS_REST_TOKEN") or g("KV_REST_API_TOKEN")


def font():
    return g("FONT", "smallcaps")


def prefix():
    return g("KEY_PREFIX", "fitbot:")


def gender():
    """Mimii's voice: f (default) or m. Controls Hindi verb forms (karungi / karunga)."""
    return g("BOT_GENDER", "f").lower()[:1] or "f"


def bot_name():
    return g("BOT_NAME", "Mimii")


# ---------------------------------------------------------------- more settings (all optional env variables)
def _int(name, default):
    try:
        return int(g(name, str(default)))
    except ValueError:
        return default


def _ids(name):
    return {int(x) for x in g(name).replace(" ", "").split(",") if x.lstrip("-").isdigit()}


def mongo_uri():
    return g("MONGO_URI") or g("MONGODB_URI")


def mongo_db():
    return g("MONGO_DB", "mimii")


def default_tz():
    """Default timezone in minutes from UTC for new users (330 = India)."""
    return _int("DEFAULT_TZ", 330)


def allowed_ids():
    """ALLOWED_USER_IDS=123,456 -> only these Telegram ids can use the bot (empty = everyone)."""
    return _ids("ALLOWED_USER_IDS")


def admin_ids():
    return _ids("ADMIN_IDS")


def late_min():
    """A reminder slot older than this many minutes is skipped (so a late cron never spams)."""
    return _int("REMINDER_LATE_MIN", 75)


def memory_max_log():
    return _int("MEMORY_MAX_LOG", 8000)


def scheduler_on():
    return g("SCHEDULER", "1") != "0"


def scheduler_interval():
    return max(20, _int("SCHEDULER_INTERVAL", 60))


def self_ping():
    return g("SELF_PING", "0") == "1"


def auto_setup():
    return g("AUTO_SETUP", "1") != "0"


def port():
    return _int("PORT", 8000)


def target_date():
    """Optional TARGET_DATE=YYYY-MM-DD used by the 'auto goal' button. Empty -> 16 weeks from today."""
    return g("TARGET_DATE")


def msg_per_min():
    """Flood guard: max messages per user per minute (protects the free LLM quota on a public bot)."""
    return max(3, _int("MSG_PER_MIN", 15))
