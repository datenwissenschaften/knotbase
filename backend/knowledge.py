"""Filesystem-backed knowledge documents.

Markdown under ``data/crawls/<chatbot>/<source>/`` is the authoritative
knowledge corpus. Database rows describe sources and crawl status only.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import shutil

from backend.config import DATA_DIR


KNOWLEDGE_DIR = Path(DATA_DIR) / "crawls"
_ID = re.compile(r"^[A-Za-z0-9_-]+$")


@dataclass(frozen=True)
class KnowledgeDocument:
    id: str
    chatbot_id: str
    source_id: str
    name: str
    content: str
    created_at: datetime
    updated_at: datetime


def source_directory(chatbot_id: str, source_id: str) -> Path:
    if not _ID.fullmatch(chatbot_id) or not _ID.fullmatch(source_id):
        raise ValueError("Invalid knowledge directory identifier")
    return KNOWLEDGE_DIR / chatbot_id / source_id


def _is_markdown(path: Path) -> bool:
    """Recognise Markdown by file name, not by ``Path.suffix``.

    The crawler can write ``<directory>/.md`` for a slash-terminated URL, and
    ``Path(".md").suffix`` is empty, so a suffix check rejects those files.
    ``rglob("*.md")`` does match them, unlike a shell glob.
    """
    return path.name.lower().endswith(".md")


def _relative_markdown_name(name: str) -> Path:
    path = Path(name)
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("Invalid Markdown file name")
    if not _is_markdown(path):
        path = path.with_name(path.name + ".md")
    return path


def _document_id(source_id: str, name: str) -> str:
    digest = hashlib.sha256(f"{source_id}:{name}".encode()).hexdigest()[:24]
    return f"kfile_{digest}"


def _document_from_path(chatbot_id: str, source_id: str, path: Path) -> KnowledgeDocument:
    root = source_directory(chatbot_id, source_id).resolve()
    resolved = path.resolve()
    if root not in resolved.parents or not _is_markdown(resolved):
        raise ValueError("Invalid Markdown file path")
    name = resolved.relative_to(root).as_posix()
    stat = resolved.stat()
    return KnowledgeDocument(
        id=_document_id(source_id, name),
        chatbot_id=chatbot_id,
        source_id=source_id,
        name=name,
        content=resolved.read_text(encoding="utf-8"),
        created_at=datetime.fromtimestamp(stat.st_ctime, timezone.utc),
        updated_at=datetime.fromtimestamp(stat.st_mtime, timezone.utc),
    )


def _iter_markdown_paths(chatbot_id: str, source_ids: set[str] | None = None) -> Iterator[tuple[str, Path]]:
    if not _ID.fullmatch(chatbot_id):
        raise ValueError("Invalid chatbot ID")
    chatbot_root = KNOWLEDGE_DIR / chatbot_id
    if not chatbot_root.is_dir():
        return

    for source_root in sorted(path for path in chatbot_root.iterdir() if path.is_dir()):
        source_id = source_root.name
        if not _ID.fullmatch(source_id) or (source_ids is not None and source_id not in source_ids):
            continue
        for path in sorted(source_root.rglob("*.md")):
            if path.is_file():
                yield source_id, path


def list_documents(chatbot_id: str, source_ids: set[str] | None = None) -> list[KnowledgeDocument]:
    documents = []
    for source_id, path in _iter_markdown_paths(chatbot_id, source_ids):
        try:
            documents.append(_document_from_path(chatbot_id, source_id, path))
        except (ValueError, OSError, UnicodeDecodeError):
            # One unreadable or out-of-tree file must not hide the whole corpus.
            continue
    return sorted(documents, key=lambda document: document.updated_at, reverse=True)


def corpus_fingerprint(chatbot_id: str, source_ids: set[str] | None = None) -> str:
    """Identify the corpus by file names and stat data, without reading content.

    Retrieval calls this on every chat message to decide whether its in-memory
    index is still current, so it must stay cheap.
    """
    digest = hashlib.sha256()
    for source_id, path in _iter_markdown_paths(chatbot_id, source_ids):
        try:
            stat = path.stat()
        except OSError:
            continue
        # Nested files routinely share a basename (``<page>/index.md``), so the
        # path relative to the source directory is what identifies them.
        name = path.relative_to(KNOWLEDGE_DIR / chatbot_id / source_id).as_posix()
        digest.update(f"{source_id}/{name}:{stat.st_mtime_ns}:{stat.st_size}\n".encode())
    return digest.hexdigest()


def get_document(chatbot_id: str, file_id: str, source_ids: set[str] | None = None) -> KnowledgeDocument | None:
    return next((document for document in list_documents(chatbot_id, source_ids) if document.id == file_id), None)


def create_document(chatbot_id: str, source_id: str, name: str, content: str) -> KnowledgeDocument:
    relative = _relative_markdown_name(name)
    root = source_directory(chatbot_id, source_id)
    target = root / relative
    resolved_root = root.resolve()
    if resolved_root not in target.resolve().parents:
        raise ValueError("Invalid Markdown file path")
    if target.exists():
        raise FileExistsError(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return _document_from_path(chatbot_id, source_id, target)


def update_document(document: KnowledgeDocument, name: str, content: str) -> KnowledgeDocument:
    root = source_directory(document.chatbot_id, document.source_id)
    old_path = root / document.name
    new_path = root / _relative_markdown_name(name)
    if root.resolve() not in new_path.resolve().parents:
        raise ValueError("Invalid Markdown file path")
    if new_path != old_path and new_path.exists():
        raise FileExistsError(name)
    new_path.parent.mkdir(parents=True, exist_ok=True)
    if new_path != old_path:
        old_path.rename(new_path)
    new_path.write_text(content, encoding="utf-8")
    return _document_from_path(document.chatbot_id, document.source_id, new_path)


def delete_document(document: KnowledgeDocument) -> None:
    path = source_directory(document.chatbot_id, document.source_id) / document.name
    path.unlink(missing_ok=True)


def delete_source_documents(chatbot_id: str, source_id: str) -> None:
    root = source_directory(chatbot_id, source_id)
    if root.is_dir():
        shutil.rmtree(root)


def delete_chatbot_documents(chatbot_id: str) -> None:
    if not _ID.fullmatch(chatbot_id):
        raise ValueError("Invalid chatbot ID")
    root = KNOWLEDGE_DIR / chatbot_id
    if root.is_dir():
        shutil.rmtree(root)
