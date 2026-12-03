from datetime import datetime
import unittest
from unittest.mock import patch

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db import Base, Chatbot, Source, User
from backend.routers.chatbots import CreateChatbotBody, create_chatbot_route, recrawl_chatbot


class TestAssistantCreation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.Session()
        self.db.query(Source).delete()
        self.db.query(Chatbot).delete()
        self.db.query(User).delete()
        self.db.add(User(id="owner", email="owner@retrospeedlab.com", password=None))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_an_account_can_create_several_assistants(self):
        # Given an account that already has an assistant
        self.db.add(Chatbot(id="bot_1", user_id="owner", name="RetroSpeedLab website"))
        self.db.commit()

        # When it creates another one
        result = create_chatbot_route(
            CreateChatbotBody(name="RetroSpeedLab docs"), user={"userId": "owner"}, db=self.db,
        )

        # Then both exist
        self.assertEqual("RetroSpeedLab docs", result["name"])
        self.assertEqual(2, self.db.query(Chatbot).filter(Chatbot.user_id == "owner").count())

    @patch("backend.routers.chatbots.validate_url_for_ssrf", return_value=None)
    def test_a_recrawl_is_refused_while_the_assistant_is_crawling(self, _ssrf):
        # Given an assistant whose website is being crawled
        now = datetime.utcnow()
        self.db.add(Chatbot(id="bot_1", user_id="owner", name="RetroSpeedLab", website="https://www.retrospeedlab.com"))
        self.db.add(Source(id="src_1", chatbot_id="bot_1", type="url", locator="https://www.retrospeedlab.com",
                           status="crawling", created_at=now, updated_at=now))
        self.db.commit()

        # When the owner asks for a recrawl
        with self.assertRaises(HTTPException) as refused:
            recrawl_chatbot("bot_1", BackgroundTasks(), user={"userId": "owner"}, db=self.db)

        # Then it is refused rather than started a second time
        self.assertEqual(409, refused.exception.status_code)


if __name__ == "__main__":
    unittest.main()
