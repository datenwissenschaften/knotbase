import asyncio
from datetime import datetime, timedelta
import unittest
from unittest.mock import patch

from fastapi import BackgroundTasks
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db import Base, Chatbot, Source, User
from backend.recrawl import recrawl_due_sources
from backend.routers.chatbots import recrawl_chatbot

DAY = timedelta(hours=24)


class TestScheduledRecrawl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.Session()
        for model in (Source, Chatbot, User):
            self.db.query(model).delete()
        self.db.add(User(id="owner", email="owner@retrospeedlab.com", password=None))
        for bot_id in ("bot_a", "bot_b"):
            self.db.add(Chatbot(id=bot_id, user_id="owner", name=bot_id, website=f"https://{bot_id}.example"))
        self.db.commit()
        self.crawled = []

    def tearDown(self):
        self.db.close()

    def add_source(self, id, chatbot_id, hours_ago, status="indexed", type="url"):
        when = datetime.utcnow() - timedelta(hours=hours_ago)
        self.db.add(Source(id=id, chatbot_id=chatbot_id, type=type, locator=f"https://{chatbot_id}.example",
                           status=status, created_at=when, updated_at=when))
        self.db.commit()

    async def crawl(self, source_id, chatbot_id, url):
        self.crawled.append(source_id)

    def run_round(self, crawl=None):
        asyncio.run(recrawl_due_sources(self.Session, DAY, crawl or self.crawl, pause_seconds=0))

    def status_of(self, source_id):
        self.db.expire_all()
        return self.db.get(Source, source_id).status

    def test_only_website_sources_older_than_the_interval_are_recrawled_oldest_first(self):
        # Given website sources crawled 30 and 48 hours ago, one crawled an hour ago and an old custom source
        self.add_source("src_recent", "bot_a", hours_ago=1)
        self.add_source("src_day_old", "bot_a", hours_ago=30)
        self.add_source("src_two_days_old", "bot_b", hours_ago=48)
        self.add_source("src_custom", "bot_b", hours_ago=72, type="manual")

        # When the scheduler runs
        self.run_round()

        # Then only the two stale website sources are recrawled, the oldest first
        self.assertEqual(["src_two_days_old", "src_day_old"], self.crawled)
        self.assertEqual("queued", self.status_of("src_day_old"))

    def test_an_assistant_that_is_already_crawling_is_skipped(self):
        # Given assistant A is crawling one website source while another is due, and B is due
        self.add_source("src_a_running", "bot_a", hours_ago=0.2, status="crawling")
        self.add_source("src_a_due", "bot_a", hours_ago=30)
        self.add_source("src_b_due", "bot_b", hours_ago=30)

        # When the scheduler runs
        self.run_round()

        # Then A is left alone and only B is recrawled
        self.assertEqual(["src_b_due"], self.crawled)
        self.assertEqual("indexed", self.status_of("src_a_due"))

    def test_a_crawl_that_died_with_its_process_does_not_block_the_next_one(self):
        # Given a crawl that has said "crawling" for longer than any crawl takes
        self.add_source("src_abandoned", "bot_a", hours_ago=30, status="crawling")

        # When the scheduler runs
        self.run_round()

        # Then it is crawled again
        self.assertEqual(["src_abandoned"], self.crawled)

    def test_a_failing_assistant_does_not_stop_the_others(self):
        # Given two due assistants whose first crawl raises
        self.add_source("src_a", "bot_a", hours_ago=48)
        self.add_source("src_b", "bot_b", hours_ago=30)

        async def crawl(source_id, chatbot_id, url):
            if source_id == "src_a":
                raise RuntimeError("browser crashed")
            self.crawled.append(source_id)

        # When the scheduler runs
        with self.assertLogs("backend.recrawl", level="ERROR") as logs:
            self.run_round(crawl)

        # Then the failure is logged and the other assistant is still recrawled
        self.assertIn("chatbot=bot_a source=src_a", logs.output[0])
        self.assertEqual(["src_b"], self.crawled)

    def test_a_crawl_that_ingestion_marks_failed_is_logged_with_its_assistant_and_error(self):
        # Given a due assistant whose crawl ends with the source marked failed, as ingestion records it
        self.add_source("src_a", "bot_a", hours_ago=30)

        async def crawl(source_id, chatbot_id, url):
            with self.Session() as db:
                source = db.get(Source, source_id)
                source.status, source.error = "failed", "Connection closed while reading from the driver"
                db.commit()

        # When the scheduler runs
        with self.assertLogs("backend.recrawl", level="ERROR") as logs:
            self.run_round(crawl)

        # Then the log names the assistant and the crawl's error
        self.assertIn("chatbot=bot_a source=src_a", logs.output[0])
        self.assertIn("Connection closed while reading from the driver", logs.output[0])

    @patch("backend.routers.chatbots.derive_website_title", return_value="")
    @patch("backend.routers.chatbots.validate_url_for_ssrf", return_value=None)
    def test_a_manual_recrawl_keeps_the_scheduler_away_from_the_assistant(self, _ssrf, _title):
        # Given a due website source the owner recrawls by hand
        self.add_source("src_a", "bot_a", hours_ago=30)
        tasks = BackgroundTasks()
        recrawl_chatbot("bot_a", tasks, user={"userId": "owner"}, db=self.db)

        # When the scheduler runs before that crawl has finished
        self.run_round()

        # Then it does not start a second crawl
        self.assertEqual(1, len(tasks.tasks))
        self.assertEqual([], self.crawled)


if __name__ == "__main__":
    unittest.main()
