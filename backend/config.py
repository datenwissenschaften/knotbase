import os
from dotenv import load_dotenv

load_dotenv()

JWT_SECRET = os.getenv("JWT_SECRET", "development-secret-change-me")
DISABLE_AUTH = os.getenv("DISABLE_AUTH", os.getenv("VITE_DISABLE_AUTH", "false")).lower() == "true"
ENABLE_REGISTRATIONS = os.getenv("ENABLE_REGISTRATIONS", "false").lower() == "true"
DEFAULT_USER_ID = "user_local"
# The account that may administer users; empty means the instance has no administrator.
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()

ACCESS_TOKEN_EXPIRY_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRY_MINUTES", "15"))
REFRESH_TOKEN_EXPIRY_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRY_DAYS", "30"))
MAGIC_LINK_EXPIRY_MINUTES = int(os.getenv("MAGIC_LINK_EXPIRY_MINUTES", "15"))
# Used to build the magic-link URL emailed to the user.
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")

# Transactional email (magic links). When SMTP_HOST is unset, emails are logged instead of
# sent — convenient for local dev, see backend/lib/email.py.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

PLATFORM_OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
PLATFORM_OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
# A pinned free model rather than the `openrouter/free` router: the router picks a different model
# per request, and some of those write their reasoning into the reply itself.
PLATFORM_DEFAULT_MODEL = os.getenv("DEFAULT_CHAT_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
# A second model OpenRouter tries when the default one is rate-limited or down; empty means none.
PLATFORM_FALLBACK_MODEL = os.getenv("FALLBACK_CHAT_MODEL", "")
DAILY_MESSAGE_LIMIT_PER_BOT = int(os.getenv("DAILY_MESSAGE_LIMIT_PER_BOT", "300"))
WHATSAPP_GRAPH_API_VERSION = os.getenv("WHATSAPP_GRAPH_API_VERSION", "v26.0")
# Hours after which a website source is crawled again on its own; 0 turns scheduled recrawls off.
RECRAWL_INTERVAL_HOURS = int(os.getenv("RECRAWL_INTERVAL_HOURS", "24"))

DATA_DIR = os.getenv("DATA_DIR", os.path.join(os.getcwd(), "data"))
AVATAR_DIR = os.path.join(DATA_DIR, "avatars")
WIDGET_ICON_DIR = os.path.join(DATA_DIR, "widget-icons")
os.makedirs(DATA_DIR, exist_ok=True)

def _normalize_database_url(value: str) -> str:
    """Make Dokku's PostgreSQL URL explicit about the psycopg driver."""
    if value.startswith("postgres://"):
        return "postgresql+psycopg://" + value[len("postgres://"):]
    if value.startswith("postgresql://"):
        return "postgresql+psycopg://" + value[len("postgresql://"):]
    if value.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + value[len("postgresql+psycopg2://"):]
    return value


DATABASE_URL = _normalize_database_url(
    os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/knotbase")
)

PROVIDER_REGISTRY = {
    "openrouter": {
        "label": "OpenRouter",
        "baseUrl": "https://openrouter.ai/api/v1",
        "models": [
            "openrouter/free",
            "inclusionai/ling-3.0-flash-fin:free", "liquid/lfm-2.5-2.6b:free", "qwen/qwen-2.5-7b-instruct:free",
            "mistralai/mistral-7b-instruct:free",
            "openai/gpt-4o-mini", "openai/gpt-4o", "anthropic/claude-3.5-sonnet", "google/gemini-2.0-flash-001",
            "nvidia/nemotron-3.5-lightning:free", "thinkingmachines/inkling-small:free", "poolside/laguna-s-2.1:free", "z-ai/glm-5.2:free"
        ]
    },
    "openai": { "label": "OpenAI", "baseUrl": "https://api.openai.com/v1", "models": ["gpt-4o-mini", "gpt-4o", "gpt-4-turbo", "gpt-3.5-turbo"] },
    "anthropic": { "label": "Anthropic", "baseUrl": "https://api.anthropic.com/v1", "models": ["claude-3-5-sonnet-20241022", "claude-3-haiku-20240307"] },
    "groq": { "label": "Groq", "baseUrl": "https://api.groq.com/openai/v1", "models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "mixtral-8x7b-32768"] },
    "together": { "label": "Together AI", "baseUrl": "https://api.together.xyz/v1", "models": ["meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo", "mistralai/Mixtral-8x7B-Instruct-v0.1"] },
    "ollama": { "label": "Ollama (local)", "baseUrl": "http://localhost:11434/v1", "models": ["llama3.2", "llama3.1", "mistral", "qwen2.5"] },
    "vllm": { "label": "vLLM", "baseUrl": "http://localhost:8000/v1", "models": ["meta-llama/Meta-Llama-3-8B-Instruct"] },
    "lmstudio": { "label": "LM Studio", "baseUrl": "http://localhost:1234/v1", "models": ["local-model"] },
    "openai-compatible": { "label": "OpenAI-compatible", "baseUrl": "https://api.openai.com/v1", "models": ["gpt-4o-mini"] },
    "custom": { "label": "Custom", "baseUrl": "", "models": [] },
}

def validate_env():
    if RECRAWL_INTERVAL_HOURS < 0:
        raise ValueError("RECRAWL_INTERVAL_HOURS must be 0 (off) or a positive number of hours")
    if SMTP_HOST and not SMTP_FROM:
        raise ValueError("SMTP_FROM must be configured when SMTP_HOST is set")
    if os.getenv("NODE_ENV") == "production" and not os.getenv("JWT_SECRET"):
        raise ValueError("JWT_SECRET must be configured in production")
    if JWT_SECRET and len(JWT_SECRET) < 16:
        print("[env] JWT_SECRET is short; use a long random secret in production")
    if os.getenv("NODE_ENV") == "production" and DISABLE_AUTH:
        print("[security] DISABLE_AUTH=true in production — all /api/* endpoints are anonymous.")
