import asyncio
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import BackgroundTasks, HTTPException, UploadFile
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from backend.db import Base, Chatbot, Source, User
from backend.knowledge import create_document, get_document, list_documents
from backend.routers.knowledge import (
    create_knowledge_file_route,
    create_source_route,
    delete_knowledge_file_route,
    list_knowledge_files_route,
    update_knowledge_file_route,
)


class TestKnowledgeFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.temporary_dir = tempfile.TemporaryDirectory()
        self.knowledge_patch = patch("backend.knowledge.KNOWLEDGE_DIR", Path(self.temporary_dir.name))
        self.knowledge_patch.start()
        self.db = self.Session()
        self.db.query(Source).delete()
        self.db.query(Chatbot).delete()
        self.db.query(User).delete()
        self.db.commit()
        self.db.add_all([
            User(id="user_a", email="a@example.com", password="hash"),
            User(id="user_b", email="b@example.com", password="hash"),
            Chatbot(id="bot_a", user_id="user_a", name="A bot"),
            Chatbot(id="bot_b", user_id="user_b", name="B bot"),
            Source(id="source_a", chatbot_id="bot_a", type="file", locator="facts.md", status="indexed"),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.knowledge_patch.stop()
        self.temporary_dir.cleanup()

    def test_fresh_database_has_no_knowledge_or_chunk_tables(self):
        tables = set(inspect(self.engine).get_table_names())
        self.assertTrue({"users", "chatbots", "sources", "messages"}.issubset(tables))
        self.assertTrue({"knowledge", "knowledge_files", "chunks"}.isdisjoint(tables))

    def test_markdown_on_disk_is_returned_without_a_database_copy(self):
        created = create_document("bot_a", "source_a", "facts.md", "# Facts\n\nThe exact answer.")

        documents = list_documents("bot_a", {"source_a"})

        self.assertEqual([created.id], [document.id for document in documents])
        self.assertEqual("# Facts\n\nThe exact answer.", documents[0].content)

    def test_slash_terminated_crawl_files_are_listed(self):
        # An older crawler wrote "<page>/.md" for a slash-terminated URL, and
        # Path(".md").suffix is empty, so a suffix check used to reject it and
        # take the whole corpus down with it.
        source_root = Path(self.temporary_dir.name) / "bot_a" / "source_a"
        (source_root / "contact").mkdir(parents=True)
        (source_root / "contact" / ".md").write_text("Call 021 555 0000.", encoding="utf-8")
        created = create_document("bot_a", "source_a", "facts.md", "The exact answer.")

        documents = list_documents("bot_a", {"source_a"})

        self.assertEqual({"contact/.md", "facts.md"}, {document.name for document in documents})
        self.assertIsNotNone(get_document("bot_a", created.id, {"source_a"}))

    def test_one_unreadable_file_does_not_hide_the_rest_of_the_corpus(self):
        created = create_document("bot_a", "source_a", "facts.md", "The exact answer.")
        broken = Path(self.temporary_dir.name) / "bot_a" / "source_a" / "broken.md"
        broken.write_bytes(b"\xff\xfe not valid utf-8 \xff")

        documents = list_documents("bot_a", {"source_a"})

        self.assertEqual([created.id], [document.id for document in documents])

    def test_markdown_paths_cannot_escape_the_source_directory(self):
        with self.assertRaises(HTTPException) as error:
            create_knowledge_file_route(
                {"chatbotId": "bot_a", "name": "../outside.md", "content": "Private facts"},
                {"userId": "user_a"},
                self.db,
            )

        self.assertEqual(400, error.exception.status_code)
        self.assertFalse((Path(self.temporary_dir.name) / "bot_a" / "outside.md").exists())
        self.assertEqual(1, self.db.query(Source).count())

    def test_upload_route_rejects_files_and_points_to_custom_markdown(self):
        upload = UploadFile(filename="notes.md", file=io.BytesIO(b"# Notes"))

        with self.assertRaises(HTTPException) as error:
            asyncio.run(create_source_route(
                "bot_a",
                BackgroundTasks(),
                file=upload,
                user={"userId": "user_a"},
                db=self.db,
            ))

        self.assertEqual(400, error.exception.status_code)
        self.assertIn("Create a custom Markdown file", error.exception.detail)
        self.assertEqual(1, self.db.query(Source).count())

    def test_crawled_website_files_are_not_exposed_through_the_editor_routes(self):
        website_source = Source(
            id="website_source", chatbot_id="bot_a", type="url",
            locator="https://example.com", status="indexed",
        )
        self.db.add(website_source)
        self.db.commit()
        learned = create_document("bot_a", "website_source", "home.md", "Learned from the website.")

        listed = list_knowledge_files_route("bot_a", {"userId": "user_a"}, self.db)
        with self.assertRaises(HTTPException) as error:
            update_knowledge_file_route(
                learned.id,
                {"chatbotId": "bot_a", "name": "home.md", "content": "Changed"},
                {"userId": "user_a"},
                self.db,
            )

        self.assertNotIn(learned.id, {item["id"] for item in listed})
        self.assertEqual(404, error.exception.status_code)
        self.assertEqual("Learned from the website.", get_document("bot_a", learned.id, {"website_source"}).content)

    def test_new_custom_markdown_uses_a_manual_source(self):
        response = create_knowledge_file_route(
            {"chatbotId": "bot_a", "name": "custom.md", "content": "Custom facts"},
            {"userId": "user_a"},
            self.db,
        )

        source = self.db.query(Source).filter(Source.id == response["sourceId"]).one()
        self.assertEqual("manual", source.type)

    def test_update_route_writes_the_markdown_file_directly(self):
        created = create_document("bot_a", "source_a", "facts.md", "The old answer.")

        response = update_knowledge_file_route(
            created.id,
            {"chatbotId": "bot_a", "name": "facts.md", "content": "The new answer."},
            {"userId": "user_a"},
            self.db,
        )

        self.assertEqual("The new answer.", response["content"])
        self.assertEqual("The new answer.", get_document("bot_a", created.id, {"source_a"}).content)

    def test_update_route_rejects_another_users_assistant(self):
        created = create_document("bot_a", "source_a", "facts.md", "Private facts")

        with self.assertRaises(HTTPException) as error:
            update_knowledge_file_route(
                created.id,
                {"chatbotId": "bot_a", "name": "changed.md", "content": "Changed"},
                {"userId": "user_b"},
                self.db,
            )

        self.assertEqual(404, error.exception.status_code)
        self.assertEqual("Private facts", get_document("bot_a", created.id, {"source_a"}).content)

    def test_deleting_the_only_file_removes_its_file_source(self):
        created = create_document("bot_a", "source_a", "facts.md", "Temporary facts")

        delete_knowledge_file_route(created.id, "bot_a", {"userId": "user_a"}, self.db)

        self.assertEqual([], list_documents("bot_a", {"source_a"}))
        self.assertIsNone(self.db.query(Source).filter(Source.id == "source_a").first())


if __name__ == "__main__":
    unittest.main()
