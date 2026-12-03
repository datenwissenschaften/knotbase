import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.auth import authenticate
from backend.config import PLATFORM_OPENROUTER_BASE_URL, PROVIDER_REGISTRY
from backend.lib.validation import get_provider_base_url, is_safe_base_url

router = APIRouter(prefix="/api/providers")


class ModelsBody(BaseModel):
    provider: str | None = None
    baseUrl: str | None = None
    apiKey: str | None = None


@router.get("/registry")
def get_registry(user=Depends(authenticate)):
    return PROVIDER_REGISTRY


@router.post("/models")
async def list_models(body: ModelsBody, user=Depends(authenticate)):
    provider = (body.provider or "openrouter").lower()
    base_url = (body.baseUrl or "").strip() or get_provider_base_url(provider) or PLATFORM_OPENROUTER_BASE_URL
    api_key = (body.apiKey or "").strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="API key is required to list models")
    if not is_safe_base_url(base_url):
        raise HTTPException(status_code=400, detail="Invalid baseUrl")

    models_url = f"{base_url.rstrip('/')}/models"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://github.com/datenwissenschaften/knotbase"
        headers["X-Title"] = "Knotbase"

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(models_url, headers=headers)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e) or "Failed to fetch models")

    if resp.status_code >= 400:
        text = resp.text[:300] if resp.text else ""
        raise HTTPException(status_code=resp.status_code, detail=f"Provider returned {resp.status_code}: {text}")

    data = resp.json()
    models: list[str] = []
    if isinstance(data.get("data"), list):
        models = [m.get("id") for m in data["data"] if m.get("id")]
    elif isinstance(data.get("models"), list):
        models = data["models"]

    if not models and provider in PROVIDER_REGISTRY:
        models = PROVIDER_REGISTRY[provider]["models"]

    if provider == "openrouter":
        models = sorted(models, key=lambda m: (0 if m.endswith(":free") else 1, m))

    return {"provider": provider, "baseUrl": base_url, "models": models[:100]}
