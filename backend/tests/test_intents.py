import asyncio
import unittest
from unittest.mock import patch

from backend.lib import intents


class _ClassifierResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"choices": [{"message": {"content": "Topic: Tree planting services."}}]}


class _ClassifierClient:
    requests = []

    def __init__(self, **_kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def post(self, url, **kwargs):
        self.requests.append((url, kwargs))
        return _ClassifierResponse()


class TestIntentClassification(unittest.TestCase):
    def test_fallback_topics_never_repeat_the_raw_message(self):
        self.assertEqual("Emergency plumbing", intents.fallback_intent_label("My pipe burst!"))
        self.assertEqual("Lost pet assistance", intents.fallback_intent_label("My cat ran away!"))
        self.assertEqual(
            "Tree and landscaping services",
            intents.fallback_intent_label("I want to plant a mature tree. Who can help me with that?"),
        )
        self.assertEqual(
            "General enquiry",
            intents.fallback_intent_label("Could Sarah arrange an unusual blue widget for Thursday?"),
        )

    def test_classifier_returns_a_clean_generic_topic(self):
        _ClassifierClient.requests = []
        with patch.object(intents.httpx, "AsyncClient", _ClassifierClient):
            label = asyncio.run(intents.classify_intent(
                "I want to plant a mature tree. Who can help me with that?",
                model_url="https://provider.test/v1",
                model="test-model",
                api_key="secret",
            ))

        self.assertEqual("Tree planting services", label)
        self.assertEqual("Bearer secret", _ClassifierClient.requests[0][1]["headers"]["Authorization"])


if __name__ == "__main__":
    unittest.main()
