import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db import Base, Chatbot, User
from backend.routers.chatbots import CreateChatbotBody, create_chatbot_route


class TestAssistantCreation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.Session()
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


if __name__ == "__main__":
    unittest.main()
