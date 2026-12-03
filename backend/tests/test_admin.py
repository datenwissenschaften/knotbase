import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import auth
from backend.auth import verify_token
from backend.db import Base, Chatbot, Message, User
from backend.routers import admin as admin_router
from backend.routers.admin import CreateUserBody


ADMIN = "admin@retrospeedlab.com"


class TestUserAdministration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        admin_email = patch.object(auth, "ADMIN_EMAIL", ADMIN)
        admin_email.start()
        self.addCleanup(admin_email.stop)
        self.db = self.Session()
        self.db.query(Message).delete()
        self.db.query(Chatbot).delete()
        self.db.query(User).delete()
        self.db.add_all([
            User(id="admin", email=ADMIN, password=None),
            User(id="customer", email="customer@example.com", password=None),
            Chatbot(id="bot_a", user_id="customer", name="A", website="https://a.example"),
            Chatbot(id="bot_b", user_id="customer", name="B", website="https://b.example"),
            Message(id="m1", chatbot_id="bot_a", role="user", content="Hi"),
            Message(id="m2", chatbot_id="bot_a", role="assistant", content="Hello"),
            Message(id="m3", chatbot_id="bot_b", role="user", content="Help"),
        ])
        self.db.commit()
        self.admin = self.db.get(User, "admin")

    def tearDown(self):
        self.db.close()

    def test_admin_check_uses_the_stored_user_not_a_spoofed_email_claim(self):
        with self.assertRaises(HTTPException) as caught:
            admin_router.require_admin(
                user={"userId": "customer", "email": ADMIN}, db=self.db,
            )
        self.assertEqual(403, caught.exception.status_code)

    def test_without_a_configured_admin_email_nobody_is_administrator(self):
        # Given an instance without ADMIN_EMAIL
        with patch.object(auth, "ADMIN_EMAIL", ""), self.assertRaises(HTTPException) as caught:
            # When the stored admin account asks for admin access
            admin_router.require_admin(user={"userId": "admin"}, db=self.db)
        # Then it is refused
        self.assertEqual(403, caught.exception.status_code)

    def test_the_admin_email_matches_regardless_of_case(self):
        self.assertTrue(auth.is_admin_email(" Admin@RetroSpeedLab.com "))
        self.assertFalse(auth.is_admin_email("customer@example.com"))

    def test_user_list_marks_the_administrator(self):
        users = admin_router.list_users(admin=self.admin, db=self.db)
        self.assertEqual({"admin": True, "customer": False}, {item["id"]: item["isAdmin"] for item in users})

    def test_user_list_contains_assistant_and_message_counts(self):
        users = admin_router.list_users(admin=self.admin, db=self.db)
        customer = next(item for item in users if item["id"] == "customer")

        self.assertEqual(2, customer["assistantCount"])
        self.assertEqual(3, customer["totalMessages"])
        self.assertEqual({"A": 2, "B": 1}, {
            assistant["name"]: assistant["messageCount"] for assistant in customer["assistants"]
        })

    def test_admin_can_create_a_user_and_issue_a_short_impersonation_token(self):
        created = admin_router.create_user(
            CreateUserBody(email=" New.User@Example.com "), admin=self.admin, db=self.db,
        )
        result = admin_router.impersonate_user(created["id"], admin=self.admin, db=self.db)
        payload = verify_token(result["accessToken"])

        self.assertEqual("new.user@example.com", created["email"])
        self.assertEqual(created["id"], payload["userId"])
        self.assertEqual("admin", payload["impersonatedBy"])
        self.assertNotIn("refreshToken", result)

    def test_admin_cannot_delete_the_platform_administrator(self):
        with self.assertRaises(HTTPException) as caught:
            admin_router.delete_user("admin", admin=self.admin, db=self.db)
        self.assertEqual(400, caught.exception.status_code)

    def test_deleting_a_user_removes_their_database_records(self):
        with patch.object(admin_router, "delete_chatbot_documents"):
            result = admin_router.delete_user("customer", admin=self.admin, db=self.db)

        self.assertEqual({"success": True}, result)
        self.assertIsNone(self.db.get(User, "customer"))
        self.assertEqual(0, self.db.query(Chatbot).filter(Chatbot.user_id == "customer").count())
        self.assertEqual(0, self.db.query(Message).count())


if __name__ == "__main__":
    unittest.main()
