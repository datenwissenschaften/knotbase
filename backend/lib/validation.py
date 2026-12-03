import re
from typing import Optional
from pydantic import EmailStr, HttpUrl, parse_obj_as
from backend.config import PROVIDER_REGISTRY
from backend.lib.system_prompt import MAX_SYSTEM_PROMPT_EXTRA, MAX_USER_PROMPT_EXTRA

def is_allowed_knowledge_upload(filename: str) -> bool:
    return isinstance(filename, str) and filename.lower().endswith(".md")

def is_valid_email(email: str) -> bool:
    if not isinstance(email, str): return False
    # Simple RFC-ish check as pydantic EmailStr is strict
    if not 1 <= len(email) <= 254: return False
    return bool(re.match(r"[^@]+@[^@]+\.[^@]+", email))

def is_valid_chatbot_name(name: str) -> bool:
    if not isinstance(name, str): return False
    trimmed = name.strip()
    return 1 <= len(trimmed) <= 80

def is_valid_url(url: str) -> bool:
    if not isinstance(url, str): return False
    try:
        return url.startswith(("http://", "https://"))
    except Exception:
        return False

def is_valid_model(model: str) -> bool:
    if not isinstance(model, str): return False
    trimmed = model.strip()
    return 1 <= len(trimmed) <= 120

# Characters that would corrupt the prompt they are embedded in. Newlines and tabs are fine.
_PROMPT_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

def _is_valid_prompt_extra(value: str, limit: int) -> bool:
    """An owner-authored prompt addition. Empty is valid — that is how a field is cleared."""
    if not isinstance(value, str): return False
    if len(value.strip()) > limit: return False
    return not _PROMPT_CONTROL_CHARS.search(value)

def is_valid_system_prompt_extra(value: str) -> bool:
    return _is_valid_prompt_extra(value, MAX_SYSTEM_PROMPT_EXTRA)

def is_valid_user_prompt_extra(value: str) -> bool:
    return _is_valid_prompt_extra(value, MAX_USER_PROMPT_EXTRA)

def is_safe_base_url(url: str) -> bool:
    if not url: return True
    return is_valid_url(url)

def isValidProvider(provider: str) -> bool:
    # Instructions said is_valid_provider but Node had isValidProvider. 
    # I will provide both or just the one requested in issue description "is_valid_provider".
    return provider in PROVIDER_REGISTRY or provider in ["openai-compatible", "other"]

def is_valid_provider(provider: str) -> bool:
    return isValidProvider(provider)

def get_provider_base_url(provider: str) -> str:
    return PROVIDER_REGISTRY.get(provider, {}).get("baseUrl", "")
