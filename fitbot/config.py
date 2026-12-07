"""All settings come from environment variables (read lazily so tests can change them)."""
import os


def g(name, default=""):
    return os.environ.get(name, default).strip()


def bot_token():
    return g("BOT_TOKEN")


def webhook_secret():
    return g("WEBHOOK_SECRET")


def cron_secret():
    return g("CRON_SECRET")


def base_url():
    """Public https URL of the app. Auto-detected on Render / Vercel; BASE_URL overrides."""
    u = g("BASE_URL") or g("RENDER_EXTERNAL_URL")
    if not u and g("VERCEL_PROJECT_PRODUCTION_URL"):
        u = "https://" + g("VERCEL_PROJECT_PRODUCTION_URL")
    return u.rstrip("/")


def llm_key():
    return g("LLM_API_KEY")


def llm_base():
    return g("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/")


def llm_model():
    return g("LLM_MODEL", "gemini-2.5-flash")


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
    return g("FONT", "bold")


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
