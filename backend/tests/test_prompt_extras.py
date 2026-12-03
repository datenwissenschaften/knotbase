import asyncio
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db import (
    Base, Chatbot, User, get_chatbot_appearance, get_chatbot_prompt_extras,
    get_chatbot_settings, update_chatbot_settings,
)
from backend import auth as auth_module
from backend.lib.system_prompt import MAX_SYSTEM_PROMPT_EXTRA, MAX_USER_PROMPT_EXTRA
from backend.routers import chatbots as chatbots_router
from backend.routers.chatbots import (
    HumanReplyBody, UpdateChatbotBody, get_prompt_extras, send_human_reply, update_chatbot_route,
)


class _TwoTenantFixture:
    """Two assistants owned by different users, on a throwaway SQLite database."""

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.Session()
        self.db.query(Chatbot).delete()
        self.db.query(User).delete()
        self.db.commit()
        self.db.add_all([
            User(id="user_a", email="a@example.com", password="hash"),
            User(id="user_b", email="b@example.com", password="hash"),
            Chatbot(id="bot_a", user_id="user_a", name="A bot", api_key="", base_url=""),
            Chatbot(id="bot_b", user_id="user_b", name="B bot", api_key="", base_url=""),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()


class TestPromptExtrasStorage(_TwoTenantFixture, unittest.TestCase):
    def test_extras_default_to_empty(self):
        self.assertEqual(
            {"systemPromptExtra": "", "userPromptExtra": ""},
            get_chatbot_prompt_extras(self.db, "bot_a"),
        )

    def test_extras_round_trip_and_can_be_cleared(self):
        update_chatbot_settings(
            self.db, "bot_a", "user_a",
            system_prompt_extra="Always answer in German.",
            user_prompt_extra="Keep it short.",
        )

        self.assertEqual(
            {"systemPromptExtra": "Always answer in German.", "userPromptExtra": "Keep it short."},
            get_chatbot_prompt_extras(self.db, "bot_a"),
        )

        # An empty string clears a field; None leaves it alone. The dashboard relies on both.
        update_chatbot_settings(self.db, "bot_a", "user_a", system_prompt_extra="", user_prompt_extra=None)
        self.assertEqual(
            {"systemPromptExtra": "", "userPromptExtra": "Keep it short."},
            get_chatbot_prompt_extras(self.db, "bot_a"),
        )

    def test_extras_are_not_exposed_through_the_public_appearance_payload(self):
        """Security regression: /api/public/appearance is unauthenticated and cached.

        get_chatbot_appearance() answers it, so the owner's instructions must never be added
        there — a visitor could otherwise read how the assistant is configured.
        """
        update_chatbot_settings(
            self.db, "bot_a", "user_a",
            system_prompt_extra="Never mention our supplier.",
            user_prompt_extra="Never mention our supplier.",
        )

        appearance = get_chatbot_appearance(self.db, "bot_a")

        self.assertNotIn("systemPromptExtra", appearance)
        self.assertNotIn("userPromptExtra", appearance)
        self.assertNotIn("Never mention our supplier.", str(appearance))

    def test_chat_settings_carry_the_extras_for_prompt_building(self):
        update_chatbot_settings(self.db, "bot_a", "user_a", system_prompt_extra="Be formal.")
        settings = get_chatbot_settings(self.db, "bot_a")

        self.assertEqual("Be formal.", settings["systemPromptExtra"])
        self.assertEqual("", settings["userPromptExtra"])


class TestPromptExtrasRoutes(_TwoTenantFixture, unittest.TestCase):
    def test_patch_saves_extras_without_demanding_provider_credentials(self):
        """A platform-managed assistant has no API key of its own.

        The provider guard in update_chatbot_route() rejects a save that touches
        provider/model/apiKey/baseUrl without a key, and a prompt-only save must not trip it.
        """
        result = update_chatbot_route(
            "bot_a",
            UpdateChatbotBody(systemPromptExtra="  Be formal.  ", userPromptExtra="Be brief."),
            user={"userId": "user_a"},
            db=self.db,
        )

        self.assertEqual({"success": True}, result)
        self.assertEqual(
            {"systemPromptExtra": "Be formal.", "userPromptExtra": "Be brief."},
            get_chatbot_prompt_extras(self.db, "bot_a"),
        )

    def test_patch_rejects_an_over_long_extra(self):
        with self.assertRaises(HTTPException) as caught:
            update_chatbot_route(
                "bot_a",
                UpdateChatbotBody(systemPromptExtra="x" * (MAX_SYSTEM_PROMPT_EXTRA + 1)),
                user={"userId": "user_a"},
                db=self.db,
            )

        self.assertEqual(400, caught.exception.status_code)
        self.assertEqual({"systemPromptExtra": "", "userPromptExtra": ""}, get_chatbot_prompt_extras(self.db, "bot_a"))

    def test_extras_cannot_be_read_or_written_across_tenants(self):
        # Both modules read DISABLE_AUTH from their own namespace; the single-tenant local
        # mode would otherwise make this test pass for the wrong reason.
        for module in (auth_module, chatbots_router):
            patcher = patch.object(module, "DISABLE_AUTH", False)
            patcher.start()
            self.addCleanup(patcher.stop)

        with self.assertRaises(HTTPException) as read:
            get_prompt_extras("bot_b", user={"userId": "user_a"}, db=self.db)
        self.assertEqual(404, read.exception.status_code)

        with self.assertRaises(HTTPException) as write:
            update_chatbot_route(
                "bot_b",
                UpdateChatbotBody(systemPromptExtra="Leak me."),
                user={"userId": "user_a"},
                db=self.db,
            )
        self.assertEqual(404, write.exception.status_code)
        self.assertEqual({"systemPromptExtra": "", "userPromptExtra": ""}, get_chatbot_prompt_extras(self.db, "bot_b"))

    def test_human_reply_cannot_cross_tenants(self):
        with patch.object(chatbots_router, "DISABLE_AUTH", False):
            with self.assertRaises(HTTPException) as caught:
                asyncio.run(send_human_reply(
                    "bot_b",
                    HumanReplyBody(visitorId="visitor_b", content="Private support reply"),
                    user={"userId": "user_a"},
                    db=self.db,
                ))
        self.assertEqual(404, caught.exception.status_code)

    def test_read_endpoint_returns_the_limits_it_enforces(self):
        payload = get_prompt_extras("bot_a", user={"userId": "user_a"}, db=self.db)

        self.assertEqual(MAX_SYSTEM_PROMPT_EXTRA, payload["systemPromptExtraLimit"])
        self.assertEqual(MAX_USER_PROMPT_EXTRA, payload["userPromptExtraLimit"])

    def test_owner_appearance_includes_the_extracted_website_layout(self):
        layout = {
            "backgroundColor": "#ffffff",
            "textColor": "#111111",
            "accentColor": "#334455",
            "fontFamily": "Inter, sans-serif",
            "borderRadius": "10px",
        }

        with patch.object(chatbots_router, "get_scraped_layout", return_value=layout):
            payload = chatbots_router.get_appearance(
                "bot_a", user={"userId": "user_a"}, db=self.db,
            )

        self.assertEqual(layout, payload["layout"])


if __name__ == "__main__":
    unittest.main()
