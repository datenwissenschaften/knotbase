"""Migrations must run in the deployed image, not only from the repository root.

The Dokku deploy crash-looped because the image shipped ``backend/`` without the repo-root
``alembic.ini``, and ``env.py`` passes ``config.config_file_name`` straight to ``fileConfig``.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from sqlalchemy import create_engine, inspect

from backend import db

_REPO_ROOT = Path(__file__).resolve().parents[2]


class TestAlembicConfig(unittest.TestCase):
    def test_upgrades_a_tree_without_alembic_ini(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # An installation that carries only the backend package, as the image used to.
            (root / "backend").symlink_to(_REPO_ROOT / "backend")
            self.assertFalse((root / "alembic.ini").exists())

            engine = create_engine(f"sqlite:///{root / 'test.db'}")
            with patch.object(db, "_REPO_ROOT", str(root)):
                config = db.alembic_config()
                with engine.connect() as connection:
                    config.attributes["connection"] = connection
                    command.upgrade(config, "head")
                    connection.commit()

            with engine.connect() as connection:
                tables = set(inspect(connection).get_table_names())
            engine.dispose()

        self.assertIn("chatbots", tables)
        self.assertIn("alembic_version", tables)

    def test_uses_the_repository_alembic_ini_when_present(self):
        config = db.alembic_config()
        self.assertEqual(config.config_file_name, str(_REPO_ROOT / "alembic.ini"))
        self.assertEqual(
            config.get_main_option("script_location"),
            os.path.join(str(_REPO_ROOT), "backend", "migrations"),
        )


class TestImagePackaging(unittest.TestCase):
    def test_dockerfile_copies_alembic_ini_into_the_app_root(self):
        dockerfile = (_REPO_ROOT / "Dockerfile").read_text()
        self.assertIn("COPY alembic.ini ./alembic.ini", dockerfile)


if __name__ == "__main__":
    unittest.main()
