import unittest
from unittest.mock import patch

from backend import config
from backend.config import _normalize_database_url


class TestDatabaseConfig(unittest.TestCase):
    def test_normalizes_dokku_postgres_url(self):
        self.assertEqual(
            _normalize_database_url("postgres://user:pass@postgres:5432/knotbase"),
            "postgresql+psycopg://user:pass@postgres:5432/knotbase",
        )

    def test_keeps_non_postgres_urls_unchanged(self):
        self.assertEqual(_normalize_database_url("sqlite:///:memory:"), "sqlite:///:memory:")


class TestEmailConfig(unittest.TestCase):
    def test_an_smtp_server_without_a_sender_address_fails_at_startup(self):
        # Given SMTP is configured but SMTP_FROM is not
        with patch.object(config, "SMTP_HOST", "smtp.retrospeedlab.com"), patch.object(config, "SMTP_FROM", ""):
            # When the app validates its environment, Then it refuses to start
            with self.assertRaises(ValueError):
                config.validate_env()


if __name__ == "__main__":
    unittest.main()
