import tempfile
import unittest
from pathlib import Path

from backend.ingestion import _replace_source_directory, _safe_markdown_name
from backend.lib.validation import is_allowed_knowledge_upload


class TestIngestion(unittest.TestCase):
    def test_uploaded_files_get_safe_markdown_names(self):
        self.assertEqual("pricing.md", _safe_markdown_name("../../pricing.csv"))
        self.assertEqual("knowledge.md", _safe_markdown_name("?.txt"))

    def test_only_markdown_uploads_are_allowed(self):
        self.assertTrue(is_allowed_knowledge_upload("knowledge.md"))
        self.assertTrue(is_allowed_knowledge_upload("KNOWLEDGE.MD"))
        for filename in ("knowledge.txt", "knowledge.pdf", "knowledge.csv", "knowledge.md.txt", "knowledge"):
            self.assertFalse(is_allowed_knowledge_upload(filename), filename)

    def test_recrawl_replaces_a_source_without_leaving_stale_pages(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            target = root / "source_a"
            staging = root / "staging"
            uploaded = root / "uploaded_source"
            target.mkdir()
            staging.mkdir()
            uploaded.mkdir()
            (target / "old.md").write_text("old", encoding="utf-8")
            (staging / "new.md").write_text("new", encoding="utf-8")
            (uploaded / "manual.md").write_text("keep me", encoding="utf-8")

            _replace_source_directory(staging, target)

            self.assertFalse((target / "old.md").exists())
            self.assertEqual("new", (target / "new.md").read_text(encoding="utf-8"))
            self.assertEqual("keep me", (uploaded / "manual.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
