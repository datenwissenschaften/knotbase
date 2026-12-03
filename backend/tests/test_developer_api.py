import asyncio
import unittest
from unittest.mock import patch

from fastapi import HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db import AnalyticsEvent, Base, Chatbot, User
from backend.routers import developer_api, public


class TestDeveloperApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.Session()
        self.db.add_all([
            User(id="owner_a", email="owner-a@example.com", password=None),
            User(id="owner_b", email="owner-b@example.com", password=None),
            Chatbot(id="bot_a", user_id="owner_a", name="Assistant A"),
            Chatbot(id="bot_b", user_id="owner_b", name="Assistant B"),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        cleanup = self.Session()
        cleanup.query(AnalyticsEvent).delete()
        cleanup.query(Chatbot).delete()
        cleanup.query(User).delete()
        cleanup.commit()
        cleanup.close()

    def _generate_key(self) -> str:
        result = developer_api.rotate_developer_api_key(
            "bot_a", Response(), user={"userId": "owner_a"}, db=self.db,
        )
        return result["apiKey"]

    def test_key_is_shown_once_hashed_and_ownership_scoped(self):
        api_key = self._generate_key()
        stored = self.db.query(Chatbot).filter(Chatbot.id == "bot_a").one()

        self.assertTrue(api_key.startswith("kb_live_"))
        self.assertNotEqual(api_key, stored.developer_api_key_hash)
        self.assertNotIn(api_key, developer_api._api_key_status(stored).values())
        self.assertIs(stored, developer_api._chatbot_for_api_key(self.db, "bot_a", f"Bearer {api_key}"))

        with self.assertRaises(HTTPException) as wrong_assistant:
            developer_api._chatbot_for_api_key(self.db, "bot_b", f"Bearer {api_key}")
        self.assertEqual(401, wrong_assistant.exception.status_code)

        with self.assertRaises(HTTPException) as wrong_owner:
            developer_api.get_developer_api_key_status(
                "bot_a", Response(), user={"userId": "owner_b"}, db=self.db,
            )
        self.assertEqual(404, wrong_owner.exception.status_code)

    def test_rotating_and_revoking_immediately_invalidates_old_keys(self):
        first_key = self._generate_key()
        second_key = self._generate_key()

        with self.assertRaises(HTTPException):
            developer_api._chatbot_for_api_key(self.db, "bot_a", f"Bearer {first_key}")
        developer_api._chatbot_for_api_key(self.db, "bot_a", f"Bearer {second_key}")

        developer_api.revoke_developer_api_key("bot_a", user={"userId": "owner_a"}, db=self.db)
        with self.assertRaises(HTTPException):
            developer_api._chatbot_for_api_key(self.db, "bot_a", f"Bearer {second_key}")

    def test_message_endpoint_uses_the_api_source_and_stable_external_user(self):
        api_key = self._generate_key()
        captured = {}

        async def fake_chat(chatbot_id, body, request, db, source):
            captured.update(chatbot_id=chatbot_id, body=body, source=source)

            async def chunks():
                yield 'data: {"token": "A useful answer."}\n\n'
                yield "data: [DONE]\n\n"

            return StreamingResponse(chunks(), media_type="text/event-stream")

        request = Request({
            "type": "http", "method": "POST", "path": "/api/v1/assistants/bot_a/messages",
            "headers": [], "client": ("127.0.0.1", 1234), "query_string": b"",
        })
        with patch.object(developer_api.public_router, "_handle_chat", side_effect=fake_chat):
            result = asyncio.run(developer_api.create_developer_message(
                "bot_a",
                developer_api.DeveloperMessageBody(message="Can you help?", user_id="customer_123"),
                request,
                Response(),
                authorization=f"Bearer {api_key}",
                db=self.db,
            ))

        self.assertEqual("api", captured["source"])
        self.assertEqual("api:customer_123", captured["body"].visitorId)
        self.assertEqual("A useful answer.", result["answer"])
        self.assertEqual("customer_123", result["user_id"])

    def test_api_cta_is_attributed_counted_and_redirected(self):
        with patch.object(developer_api, "FRONTEND_URL", "https://knotbase.test"):
            answer = developer_api._track_api_ctas(
                self.db,
                "bot_a",
                "api:customer_123",
                "Try [Book now](https://example.com/book?slot=1)",
            )

        impression = self.db.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "cta_displayed").one()
        self.assertIn(f"https://knotbase.test/api/public/cta/{impression.id}", answer)
        self.assertEqual("api", impression.channel)
        self.assertIn("utm_medium=api", impression.target_url)

        redirect = public.follow_tracked_cta(impression.id, db=self.db)
        self.assertEqual(impression.target_url, redirect.headers["location"])
        click = self.db.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "cta_clicked").one()
        self.assertEqual(("api", "api:customer_123"), (click.channel, click.visitor_id))


if __name__ == "__main__":
    unittest.main()
