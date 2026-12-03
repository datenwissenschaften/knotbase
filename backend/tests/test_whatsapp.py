import asyncio
import hashlib
import hmac
import json
import unittest
from unittest.mock import patch

from fastapi import BackgroundTasks, HTTPException, Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import auth as auth_module
from backend.db import (
    Base, Chatbot, User, WhatsAppMessageReceipt, get_chatbot_appearance,
    get_chatbot_whatsapp_settings, update_chatbot_settings,
)
from backend.routers import whatsapp
from backend.routers.chatbots import get_whatsapp_settings


class _FakeGraphResponse:
    status_code = 200

    def raise_for_status(self):
        return None


class _FakeGraphClient:
    requests = []

    def __init__(self, **_kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def post(self, url, **kwargs):
        self.requests.append((url, kwargs))
        return _FakeGraphResponse()


class _RejectedCtaResponse:
    status_code = 400


class _RejectingCtaClient(_FakeGraphClient):
    requests = []

    async def post(self, url, **kwargs):
        self.requests.append((url, kwargs))
        return _RejectedCtaResponse() if len(self.requests) == 1 else _FakeGraphResponse()


class TestWhatsAppIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.Session()
        self.db.add_all([
            User(id="owner_a", email="a@example.com", password=None),
            User(id="owner_b", email="b@example.com", password=None),
            Chatbot(id="bot_a", user_id="owner_a", name="A bot"),
            Chatbot(id="bot_b", user_id="owner_b", name="B bot"),
        ])
        self.db.commit()
        update_chatbot_settings(
            self.db,
            "bot_a",
            "owner_a",
            whatsapp_phone_number_id="123456789",
            whatsapp_access_token="access-secret",
            whatsapp_app_secret="app-secret",
            whatsapp_verify_token="verify-secret",
        )

    def tearDown(self):
        self.db.close()
        cleanup = self.Session()
        cleanup.query(WhatsAppMessageReceipt).delete()
        cleanup.query(Chatbot).delete()
        cleanup.query(User).delete()
        cleanup.commit()
        cleanup.close()

    def test_credentials_are_encrypted_and_not_returned_by_owner_or_public_endpoints(self):
        stored = self.db.query(Chatbot).filter(Chatbot.id == "bot_a").one()
        self.assertNotEqual("access-secret", stored.whatsapp_access_token)
        self.assertNotEqual("app-secret", stored.whatsapp_app_secret)
        self.assertNotEqual("verify-secret", stored.whatsapp_verify_token)
        self.assertEqual("access-secret", get_chatbot_whatsapp_settings(self.db, "bot_a")["accessToken"])

        with patch.object(auth_module, "DISABLE_AUTH", False):
            owner_payload = get_whatsapp_settings("bot_a", user={"userId": "owner_a"}, db=self.db)
        self.assertEqual({
            "phoneNumberId": "123456789",
            "hasAccessToken": True,
            "hasAppSecret": True,
            "hasVerifyToken": True,
            "configured": True,
        }, owner_payload)
        self.assertNotIn("access-secret", str(owner_payload))
        self.assertNotIn("whatsapp", str(get_chatbot_appearance(self.db, "bot_a")).lower())

    def test_whatsapp_settings_are_ownership_scoped(self):
        with patch.object(auth_module, "DISABLE_AUTH", False):
            with self.assertRaises(HTTPException) as caught:
                get_whatsapp_settings("bot_a", user={"userId": "owner_b"}, db=self.db)
        self.assertEqual(404, caught.exception.status_code)

    def test_meta_verification_requires_the_saved_verify_token(self):
        response = whatsapp.verify_webhook(
            "bot_a", "subscribe", "verify-secret", "challenge-value", db=self.db,
        )
        self.assertEqual(b"challenge-value", response.body)

        with self.assertRaises(HTTPException) as caught:
            whatsapp.verify_webhook("bot_a", "subscribe", "wrong", "challenge-value", db=self.db)
        self.assertEqual(403, caught.exception.status_code)

    def test_signed_text_message_is_queued_once_and_routed_by_phone_number_id(self):
        payload = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"value": {
                "metadata": {"phone_number_id": "123456789"},
                "messages": [{
                    "from": "15551234567", "id": "wamid.1", "type": "text", "text": {"body": "Hello"},
                }],
            }}]}],
        }
        raw = json.dumps(payload).encode()
        signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()

        first_tasks = BackgroundTasks()
        result = asyncio.run(whatsapp.receive_webhook(
            "bot_a", self._request(raw, signature), first_tasks, db=self.db,
        ))
        self.assertEqual({"received": True}, result)
        self.assertEqual(1, len(first_tasks.tasks))
        self.assertEqual(
            ("bot_a", "15551234567", "Hello", "wamid.1", "123456789", "access-secret"),
            first_tasks.tasks[0].args,
        )

        retry_tasks = BackgroundTasks()
        asyncio.run(whatsapp.receive_webhook(
            "bot_a", self._request(raw, signature), retry_tasks, db=self.db,
        ))
        self.assertEqual(0, len(retry_tasks.tasks))

        payload["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"] = "999"
        wrong_number_raw = json.dumps(payload).encode()
        wrong_number_signature = "sha256=" + hmac.new(b"app-secret", wrong_number_raw, hashlib.sha256).hexdigest()
        wrong_number_tasks = BackgroundTasks()
        asyncio.run(whatsapp.receive_webhook(
            "bot_a", self._request(wrong_number_raw, wrong_number_signature), wrong_number_tasks, db=self.db,
        ))
        self.assertEqual(0, len(wrong_number_tasks.tasks))

    def test_invalid_signature_is_rejected_before_processing(self):
        raw = json.dumps({"object": "whatsapp_business_account", "entry": []}).encode()
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(whatsapp.receive_webhook(
                "bot_a", self._request(raw, "sha256=wrong"), BackgroundTasks(), db=self.db,
            ))
        self.assertEqual(401, caught.exception.status_code)
        self.assertEqual(0, self.db.query(WhatsAppMessageReceipt).count())

    def test_reply_is_sent_through_the_configured_graph_api_and_split_at_whatsapp_limit(self):
        _FakeGraphClient.requests = []
        with patch.object(whatsapp.httpx, "AsyncClient", _FakeGraphClient), \
             patch.object(whatsapp, "WHATSAPP_GRAPH_API_VERSION", "v99.0"):
            asyncio.run(whatsapp._send_reply("123456789", "access-secret", "15551234567", "x" * 4100))

        self.assertEqual(2, len(_FakeGraphClient.requests))
        url, first = _FakeGraphClient.requests[0]
        self.assertEqual("https://graph.facebook.com/v99.0/123456789/messages", url)
        self.assertEqual("Bearer access-secret", first["headers"]["Authorization"])
        self.assertEqual("15551234567", first["json"]["to"])
        self.assertEqual(4096, len(first["json"]["text"]["body"]))
        self.assertEqual(4, len(_FakeGraphClient.requests[1][1]["json"]["text"]["body"]))

    def test_markdown_contact_link_becomes_native_whatsapp_cta(self):
        _FakeGraphClient.requests = []
        reply = "FlowWorks can help with this.\n\n[Open Chat](https://wa.me/27799208191)\n\nContact them now."
        with patch.object(whatsapp.httpx, "AsyncClient", _FakeGraphClient), \
             patch.object(whatsapp, "WHATSAPP_GRAPH_API_VERSION", "v99.0"):
            asyncio.run(whatsapp._send_reply("123456789", "access-secret", "15551234567", reply))

        self.assertEqual(1, len(_FakeGraphClient.requests))
        payload = _FakeGraphClient.requests[0][1]["json"]
        self.assertEqual("interactive", payload["type"])
        self.assertEqual("cta_url", payload["interactive"]["type"])
        self.assertEqual("Open Chat", payload["interactive"]["action"]["parameters"]["display_text"])
        self.assertEqual(
            "https://wa.me/27799208191?utm_source=knotbase&utm_medium=whatsapp&utm_campaign=assistant_referral",
            payload["interactive"]["action"]["parameters"]["url"],
        )
        self.assertNotIn("[Open Chat]", payload["interactive"]["body"]["text"])

    def test_long_link_text_is_truncated_into_a_native_cta_instead_of_falling_back(self):
        """WhatsApp's cta_url button caps display text at 20 characters. A business-name label
        like this one used to blow that limit and silently degrade to a plain-text link."""
        _FakeGraphClient.requests = []
        reply = "Contact Trees South Africa: [Contact Trees South Africa](https://wa.me/27799208191)"
        with patch.object(whatsapp.httpx, "AsyncClient", _FakeGraphClient):
            asyncio.run(whatsapp._send_reply("123456789", "access-secret", "15551234567", reply))

        self.assertEqual(1, len(_FakeGraphClient.requests))
        payload = _FakeGraphClient.requests[0][1]["json"]
        self.assertEqual("interactive", payload["type"])
        display_text = payload["interactive"]["action"]["parameters"]["display_text"]
        self.assertLessEqual(len(display_text), 20)
        self.assertEqual("Contact Trees…", display_text)

    def test_two_cta_links_each_become_their_own_native_button(self):
        """WhatsApp's cta_url message carries only one button, so two links cannot share a
        message. Promoting the first and stranding the second as inert text inside that same
        interactive message's body used to leave it non-clickable. Both should instead arrive as
        their own directly tappable button message, in order."""
        _FakeGraphClient.requests = []
        reply = (
            "Contact Jancu's: [Jancu's](https://wa.me/1)\n\n"
            "Or contact Doggie Dates: [Doggie Dates](https://wa.me/2)"
        )
        with patch.object(whatsapp.httpx, "AsyncClient", _FakeGraphClient):
            asyncio.run(whatsapp._send_reply("123456789", "access-secret", "15551234567", reply))

        self.assertEqual(2, len(_FakeGraphClient.requests))
        first = _FakeGraphClient.requests[0][1]["json"]
        second = _FakeGraphClient.requests[1][1]["json"]
        self.assertEqual("interactive", first["type"])
        self.assertEqual("cta_url", first["interactive"]["type"])
        self.assertEqual("Jancu's", first["interactive"]["action"]["parameters"]["display_text"])
        self.assertTrue(first["interactive"]["action"]["parameters"]["url"].startswith("https://wa.me/1?"))
        self.assertIn("Contact Jancu's", first["interactive"]["body"]["text"])
        self.assertNotIn("Doggie Dates", first["interactive"]["body"]["text"])

        self.assertEqual("interactive", second["type"])
        self.assertEqual("cta_url", second["interactive"]["type"])
        self.assertEqual("Doggie Dates", second["interactive"]["action"]["parameters"]["display_text"])
        self.assertTrue(second["interactive"]["action"]["parameters"]["url"].startswith("https://wa.me/2?"))
        self.assertIn("Or contact Doggie Dates", second["interactive"]["body"]["text"])
        self.assertNotIn("Jancu's", second["interactive"]["body"]["text"])

    def test_a_rejected_multi_cta_send_falls_back_to_clickable_plain_urls_for_all_links(self):
        _RejectingCtaClient.requests = []
        reply = "[First](https://wa.me/1)\n\n[Second](https://wa.me/2)"
        with patch.object(whatsapp.httpx, "AsyncClient", _RejectingCtaClient):
            asyncio.run(whatsapp._send_reply("123456789", "access-secret", "15551234567", reply))

        self.assertEqual(2, len(_RejectingCtaClient.requests))
        fallback = _RejectingCtaClient.requests[1][1]["json"]
        self.assertEqual("text", fallback["type"])
        self.assertIn("First: https://wa.me/1", fallback["text"]["body"])
        self.assertIn("Second: https://wa.me/2", fallback["text"]["body"])

    def test_non_cta_markdown_links_are_visible_in_plain_whatsapp_text(self):
        self.assertEqual(
            "Profile: https://example.com/profile",
            whatsapp._visible_whatsapp_links("[Profile](https://example.com/profile)"),
        )

    def test_rejected_cta_falls_back_to_clickable_plain_url(self):
        _RejectingCtaClient.requests = []
        reply = "Contact FlowWorks.\n\n[Open Chat](https://wa.me/27799208191)"
        with patch.object(whatsapp.httpx, "AsyncClient", _RejectingCtaClient):
            asyncio.run(whatsapp._send_reply("123456789", "access-secret", "15551234567", reply))

        self.assertEqual(2, len(_RejectingCtaClient.requests))
        fallback = _RejectingCtaClient.requests[1][1]["json"]
        self.assertEqual("text", fallback["type"])
        self.assertTrue(fallback["text"]["preview_url"])
        self.assertIn(
            "Open Chat: https://wa.me/27799208191?utm_source=knotbase&utm_medium=whatsapp&utm_campaign=assistant_referral",
            fallback["text"]["body"],
        )

    def test_typing_indicator_marks_the_inbound_message_read(self):
        _FakeGraphClient.requests = []
        with patch.object(whatsapp.httpx, "AsyncClient", _FakeGraphClient), \
             patch.object(whatsapp, "WHATSAPP_GRAPH_API_VERSION", "v99.0"):
            asyncio.run(whatsapp._send_typing_indicator("123456789", "access-secret", "wamid.inbound"))

        self.assertEqual(1, len(_FakeGraphClient.requests))
        url, request = _FakeGraphClient.requests[0]
        self.assertEqual("https://graph.facebook.com/v99.0/123456789/messages", url)
        self.assertEqual({
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": "wamid.inbound",
            "typing_indicator": {"type": "text"},
        }, request["json"])

    @staticmethod
    def _request(body: bytes, signature: str) -> Request:
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.disconnect"}
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        return Request({
            "type": "http",
            "method": "POST",
            "path": "/api/whatsapp/webhook/bot_a",
            "headers": [(b"x-hub-signature-256", signature.encode())],
            "query_string": b"",
            "client": ("127.0.0.1", 1234),
            "server": ("test", 443),
            "scheme": "https",
        }, receive)


if __name__ == "__main__":
    unittest.main()
