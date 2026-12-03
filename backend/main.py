import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from backend.config import RECRAWL_INTERVAL_HOURS, validate_env
from backend.db import init_db
from backend.recrawl import run_recrawl_scheduler
from backend.routers import admin, auth, chatbots, developer_api, knowledge, providers, public, whatsapp

validate_env()
init_db()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler = None
    if RECRAWL_INTERVAL_HOURS:
        scheduler = asyncio.create_task(run_recrawl_scheduler(timedelta(hours=RECRAWL_INTERVAL_HOURS)))
    yield
    if scheduler:
        scheduler.cancel()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(chatbots.router)
app.include_router(knowledge.router)
app.include_router(providers.router)
app.include_router(public.router)
app.include_router(whatsapp.router)
app.include_router(developer_api.router)


@app.get("/healthz", include_in_schema=False)
def healthcheck():
    return {"status": "ok"}


_FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


@app.get("/{path:path}", include_in_schema=False)
def serve_frontend(path: str):
    """Serve Vite output and fall back to index.html for BrowserRouter routes."""
    if path == "api" or path.startswith("api/") or path == "healthz":
        return Response(status_code=404)

    index = _FRONTEND_DIST / "index.html"
    if not index.is_file():
        return Response(status_code=404)

    requested = (_FRONTEND_DIST / path).resolve()
    try:
        requested.relative_to(_FRONTEND_DIST.resolve())
    except ValueError:
        return Response(status_code=404)

    if requested.is_file():
        return FileResponse(requested)
    return FileResponse(index)
