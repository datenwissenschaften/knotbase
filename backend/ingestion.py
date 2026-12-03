import asyncio
import hashlib
import logging
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlparse

from backend.crawler.config import MAX_CRAWL_DEPTH, MAX_CRAWL_PAGES
from backend.crawler.downloader import Downloader
from backend.crawler.ssrf import is_url_safe_to_fetch
from backend.db import SessionLocal
from backend.knowledge import create_document, delete_source_documents, source_directory
from backend.lib.validation import is_allowed_knowledge_upload


logger = logging.getLogger(__name__)

MAX_SOURCE_BYTES = 15 * 1024 * 1024


def validate_url_for_ssrf(raw: str) -> str | None:
    return None if is_url_safe_to_fetch(raw) else "URL targets a private, internal, or unavailable address"


def hash_content(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _update_source(db, source_id: str, status: str, error: str | None = None, page_count: int | None = None):
    from datetime import datetime
    from backend.db import Source

    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        return
    source.status = status
    source.error = error
    if page_count is not None:
        source.page_count = page_count
    source.updated_at = datetime.utcnow()
    db.commit()


def _safe_markdown_name(filename: str) -> str:
    basename = Path(filename).name.strip() or "knowledge"
    stem = Path(basename).stem if Path(basename).suffix else basename
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "_", stem).strip(" ._") or "knowledge"
    return f"{stem[:180]}.md"


async def ingest_file(source_id: str, chatbot_id: str, data: bytes, filename: str):
    db = SessionLocal()
    try:
        _update_source(db, source_id, "parsing")
        if len(data) > MAX_SOURCE_BYTES:
            raise ValueError("File is larger than 15 MB")
        if not is_allowed_knowledge_upload(filename):
            raise ValueError("Only Markdown (.md) files are allowed")

        content = data.decode("utf-8", errors="strict").strip()
        if not content:
            _update_source(db, source_id, "empty", "File contains no extractable text")
            return

        delete_source_documents(chatbot_id, source_id)
        create_document(chatbot_id, source_id, _safe_markdown_name(filename), content)
        _update_source(db, source_id, "indexed")
    except (UnicodeDecodeError, ValueError, OSError) as error:
        delete_source_documents(chatbot_id, source_id)
        _update_source(db, source_id, "failed", str(error) or "File ingestion failed")
    except Exception as error:
        delete_source_documents(chatbot_id, source_id)
        logger.exception("File ingestion failed: source=%s chatbot=%s", source_id, chatbot_id)
        _update_source(db, source_id, "failed", str(error) or "File ingestion failed")
    finally:
        db.close()


def _replace_source_directory(staging: Path, target: Path) -> None:
    backup = target.with_name(f".{target.name}.previous")
    if backup.exists():
        shutil.rmtree(backup)
    if target.exists():
        target.rename(backup)
    try:
        staging.rename(target)
    except Exception:
        if backup.exists() and not target.exists():
            backup.rename(target)
        raise
    if backup.exists():
        shutil.rmtree(backup)


async def ingest_url(source_id: str, chatbot_id: str, url: str):
    db = SessionLocal()
    host = urlparse(url).netloc or "unknown host"
    target = source_directory(chatbot_id, source_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{source_id}-", dir=target.parent))
    logger.info("Starting URL ingestion: source=%s chatbot=%s host=%s", source_id, chatbot_id, host)
    try:
        _update_source(db, source_id, "crawling")
        downloader = Downloader(
            url,
            str(staging),
            max_pages=MAX_CRAWL_PAGES,
            max_depth=MAX_CRAWL_DEPTH,
        )
        page_count = await downloader.run()
        if page_count == 0:
            _update_source(db, source_id, "empty", "No indexable content found")
            return

        _replace_source_directory(staging, target)
        _update_source(db, source_id, "indexed", page_count=page_count)
        logger.info("URL ingestion saved Markdown: source=%s pages=%d", source_id, page_count)
    except Exception as error:
        logger.exception("URL ingestion failed: source=%s chatbot=%s host=%s", source_id, chatbot_id, host)
        _update_source(db, source_id, "failed", str(error) or "Source ingestion failed")
    finally:
        if staging.exists():
            shutil.rmtree(staging)
        db.close()


def run_ingest_url(source_id: str, chatbot_id: str, url: str):
    """Crawl on an event loop of its own, so a worker thread can run it without blocking the server's loop."""
    asyncio.run(ingest_url(source_id, chatbot_id, url))
