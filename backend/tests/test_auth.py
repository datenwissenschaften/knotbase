import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from backend import auth as backend_auth
from backend.routers import auth as auth_router


class TestMagicLinkRequest(unittest.TestCase):
    def setUp(self):
        auth_router._rate_limit.clear()
        self.body = auth_router.MagicLinkRequestBody(email="jamie@example.com")

    def test_rejects_invalid_email(self):
        body = auth_router.MagicLinkRequestBody(email="not-an-email")
        with self.assertRaises(HTTPException) as context:
            auth_router.request_magic_link(body, object())
        self.assertEqual(context.exception.status_code, 400)

    def test_new_email_blocked_when_registrations_disabled(self):
        with patch.object(auth_router, "ENABLE_REGISTRATIONS", False), \
                patch.object(auth_router, "find_user_by_email", return_value=None):
            with self.assertRaises(HTTPException) as context:
                auth_router.request_magic_link(self.body, object())
        self.assertEqual(context.exception.status_code, 403)

    def test_existing_email_allowed_when_registrations_disabled(self):
        user = SimpleNamespace(id="user_1234", email="jamie@example.com")
        with patch.object(auth_router, "ENABLE_REGISTRATIONS", False), \
                patch.object(auth_router, "find_user_by_email", return_value=user), \
                patch.object(auth_router, "insert_magic_link") as mock_insert, \
                patch.object(auth_router, "send_magic_link_email") as mock_send:
            result = auth_router.request_magic_link(self.body, object())
        self.assertEqual(result, {"sent": True})
        mock_insert.assert_called_once()
        mock_send.assert_called_once()

    def test_the_configured_admin_can_sign_up_when_registrations_are_closed(self):
        # Given a fresh instance with closed registrations and ADMIN_EMAIL set
        body = auth_router.MagicLinkRequestBody(email="Admin@RetroSpeedLab.com")
        with patch.object(auth_router, "ENABLE_REGISTRATIONS", False), \
                patch.object(backend_auth, "ADMIN_EMAIL", "admin@retrospeedlab.com"), \
                patch.object(auth_router, "find_user_by_email", return_value=None), \
                patch.object(auth_router, "insert_magic_link"), \
                patch.object(auth_router, "send_magic_link_email") as mock_send:
            # When the admin asks for a sign-in link
            result = auth_router.request_magic_link(body, object())
        # Then the link is sent, so the instance can be set up without opening registrations
        self.assertEqual(result, {"sent": True})
        mock_send.assert_called_once()

    def test_rate_limited_after_three_requests(self):
        user = SimpleNamespace(id="user_1234", email="jamie@example.com")
        with patch.object(auth_router, "ENABLE_REGISTRATIONS", True), \
                patch.object(auth_router, "find_user_by_email", return_value=user), \
                patch.object(auth_router, "insert_magic_link"), \
                patch.object(auth_router, "send_magic_link_email"):
            for _ in range(3):
                auth_router.request_magic_link(self.body, object())
            with self.assertRaises(HTTPException) as context:
                auth_router.request_magic_link(self.body, object())
        self.assertEqual(context.exception.status_code, 429)


class TestMagicLinkVerify(unittest.TestCase):
    def test_rejects_invalid_or_expired_token(self):
        body = auth_router.MagicLinkVerifyBody(token="bogus")
        with patch.object(auth_router, "find_valid_magic_link", return_value=None):
            with self.assertRaises(HTTPException) as context:
                auth_router.verify_magic_link(body, object())
        self.assertEqual(context.exception.status_code, 400)

    def test_valid_token_issues_tokens_and_creates_user(self):
        body = auth_router.MagicLinkVerifyBody(token="raw-token")
        link = SimpleNamespace(email="jamie@example.com")
        user = SimpleNamespace(id="user_1234", email="jamie@example.com")
        with patch.object(auth_router, "find_valid_magic_link", return_value=link), \
                patch.object(auth_router, "mark_magic_link_used") as mock_mark, \
                patch.object(auth_router, "get_or_create_user", return_value=user), \
                patch.object(auth_router, "create_access_token", return_value="access-token"), \
                patch.object(auth_router, "create_refresh_token", return_value=("refresh-token", "jti-1", datetime.utcnow())), \
                patch.object(auth_router, "insert_refresh_token") as mock_insert_refresh:
            result = auth_router.verify_magic_link(body, object())

        mock_mark.assert_called_once()
        self.assertEqual(result, {
            "accessToken": "access-token",
            "refreshToken": "refresh-token",
            "user": {"id": "user_1234", "email": "jamie@example.com", "isAdmin": False},
        })
        mock_insert_refresh.assert_called_once()

    def test_the_configured_admin_signs_in_as_administrator(self):
        # Given ADMIN_EMAIL names the account behind the magic link
        body = auth_router.MagicLinkVerifyBody(token="raw-token")
        user = SimpleNamespace(id="user_admin", email="admin@retrospeedlab.com")
        with patch.object(backend_auth, "ADMIN_EMAIL", "admin@retrospeedlab.com"), \
                patch.object(auth_router, "find_valid_magic_link", return_value=SimpleNamespace(email=user.email)), \
                patch.object(auth_router, "mark_magic_link_used"), \
                patch.object(auth_router, "get_or_create_user", return_value=user), \
                patch.object(auth_router, "insert_refresh_token"):
            # When the link is verified
            result = auth_router.verify_magic_link(body, object())
        # Then the session says so, so the dashboard can show user administration
        self.assertTrue(result["user"]["isAdmin"])


class TestRefresh(unittest.TestCase):
    def test_rejects_missing_token(self):
        body = auth_router.RefreshBody(refreshToken=None)
        with self.assertRaises(HTTPException) as context:
            auth_router.refresh(body, object())
        self.assertEqual(context.exception.status_code, 401)

    def test_rejects_revoked_or_unknown_token(self):
        body = auth_router.RefreshBody(refreshToken="some-jwt")
        with patch.object(auth_router, "verify_token", return_value={"jti": "jti-1"}), \
                patch.object(auth_router, "find_active_refresh_token", return_value=None):
            with self.assertRaises(HTTPException) as context:
                auth_router.refresh(body, object())
        self.assertEqual(context.exception.status_code, 401)

    def test_valid_refresh_rotates_token(self):
        body = auth_router.RefreshBody(refreshToken="some-jwt")
        stored = SimpleNamespace(id="jti-1", user_id="user_1234")
        user = SimpleNamespace(id="user_1234", email="jamie@example.com")
        with patch.object(auth_router, "verify_token", return_value={"jti": "jti-1"}), \
                patch.object(auth_router, "find_active_refresh_token", return_value=stored), \
                patch.object(auth_router, "find_user_by_id", return_value=user), \
                patch.object(auth_router, "revoke_refresh_token") as mock_revoke, \
                patch.object(auth_router, "create_access_token", return_value="access-token-2"), \
                patch.object(auth_router, "create_refresh_token", return_value=("refresh-token-2", "jti-2", datetime.utcnow())), \
                patch.object(auth_router, "insert_refresh_token"):
            result = auth_router.refresh(body, object())

        mock_revoke.assert_called_once()
        self.assertEqual(result["accessToken"], "access-token-2")
        self.assertEqual(result["refreshToken"], "refresh-token-2")


if __name__ == "__main__":
    unittest.main()
