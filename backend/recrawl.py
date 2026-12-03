"""Recrawl website sources on a schedule, one assistant at a time, through the same ingestion as a manual recrawl."""
import asyncio
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from functools import partial
import logging

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.db import SessionLocal, Source, claim_source_crawl, engine, list_url_sources_crawled_before
from backend.ingestion import run_ingest_url


logger = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 15 * 60
PAUSE_BETWEEN_CRAWLS_SECONDS = 60
# Any fixed number; PostgreSQL grants this advisory lock to one connection at a time.
SCHEDULER_LOCK_KEY = 5_626_337

Crawl = Callable[[str, str, str], Awaitable[None]]


async def recrawl_due_sources(
    session_factory: Callable[[], Session], interval: timedelta, crawl: Crawl, pause_seconds: float,
) -> None:
    cutoff = datetime.utcnow() - interval
    with session_factory() as db:
        due = [(s.id, s.chatbot_id, s.locator) for s in list_url_sources_crawled_before(db, cutoff)]
    for source_id, chatbot_id, url in due:
        claimed = False
        try:
            with session_factory() as db:
                source = db.get(Source, source_id)
                claimed = source is not None and claim_source_crawl(db, source, crawled_before=cutoff)
            if claimed:
                logger.info("Scheduled recrawl: chatbot=%s source=%s url=%s", chatbot_id, source_id, url)
                await crawl(source_id, chatbot_id, url)
                _log_failed_crawl(session_factory, source_id, chatbot_id, url)
        except Exception:
            logger.exception("Scheduled recrawl failed: chatbot=%s source=%s url=%s", chatbot_id, source_id, url)
        if claimed:
            await asyncio.sleep(pause_seconds)


def _log_failed_crawl(session_factory: Callable[[], Session], source_id: str, chatbot_id: str, url: str) -> None:
    """Ingestion records a crawl's failure on its source instead of raising; report it per assistant."""
    with session_factory() as db:
        source = db.get(Source, source_id)
        if source is not None and source.status == "failed":
            logger.error("Scheduled recrawl failed: chatbot=%s source=%s url=%s error=%s",
                         chatbot_id, source_id, url, source.error)


@contextmanager
def _scheduler_lock() -> Iterator[bool]:
    """Yield whether this process schedules recrawls now: one process per PostgreSQL database, for example
    while a Dokku deploy briefly runs the old and the new container side by side. SQLite runs in one process."""
    if engine.dialect.name != "postgresql":
        yield True
        return
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        acquired = connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": SCHEDULER_LOCK_KEY}).scalar()
        try:
            yield bool(acquired)
        finally:
            if acquired:
                connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": SCHEDULER_LOCK_KEY})


async def run_recrawl_scheduler(interval: timedelta) -> None:
    crawl = partial(asyncio.to_thread, run_ingest_url)
    while True:
        await asyncio.sleep(CHECK_EVERY_SECONDS)
        try:
            with _scheduler_lock() as acquired:
                if acquired:
                    await recrawl_due_sources(SessionLocal, interval, crawl, PAUSE_BETWEEN_CRAWLS_SECONDS)
        except Exception:
            logger.exception("Scheduled recrawl round failed")
