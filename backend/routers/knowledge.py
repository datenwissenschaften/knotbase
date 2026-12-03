import asyncio
from datetime import datetime
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.auth import authenticate, find_chatbot_for_request, get_db
from backend.db import Source, create_source, delete_source, list_sources
from backend.ingestion import ingest_url, validate_url_for_ssrf
from backend.knowledge import (
    KnowledgeDocument,
    create_document,
    delete_document,
    delete_source_documents,
    get_document,
    list_documents,
    update_document,
)
from backend.lib.validation import is_valid_url


router = APIRouter(prefix="/api/knowledge")
MAX_MARKDOWN_BYTES = 1_000_000


def _file_response(document: KnowledgeDocument) -> dict:
    return {
        "id": document.id,
        "sourceId": document.source_id,
        "name": document.name,
        "content": document.content,
        "createdAt": document.created_at.isoformat(),
        "updatedAt": document.updated_at.isoformat(),
    }


def _editable_source_ids(db: Session, chatbot_id: str) -> set[str]:
    """Only owner-created Markdown is editable; crawled and uploaded knowledge is read-only.

    Older custom files used ``type=file`` without a content hash, so keep those editable while
    excluding uploaded files, which always received a content hash during ingestion.
    """
    return {
        source.id for source in list_sources(db, chatbot_id)
        if source.type == "manual" or (source.type == "file" and not source.content_hash)
    }


def _markdown_payload(payload: dict) -> tuple[str, str]:
    name = payload.get("name")
    content = payload.get("content")
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(status_code=400, detail="Markdown file name is required")
    if not isinstance(content, str):
        raise HTTPException(status_code=400, detail="Markdown file content is required")
    name = name.strip()[:200]
    if not name.lower().endswith(".md"):
        name += ".md"
    if len(content.encode("utf-8")) > MAX_MARKDOWN_BYTES:
        raise HTTPException(status_code=400, detail="Markdown file is too large (max 1MB)")
    return name, content


def _touch_source(db: Session, source: Source) -> None:
    source.status = "indexed"
    source.error = None
    source.updated_at = datetime.utcnow()
    db.commit()


@router.get("/sources")
def list_sources_route(chatbotId: str = "", user=Depends(authenticate), db: Session = Depends(get_db)):
    if not find_chatbot_for_request(db, chatbotId, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    sources = list_sources(db, chatbotId)
    return [
        {"id": source.id, "type": source.type, "locator": source.locator, "status": source.status,
         "error": source.error, "contentHash": source.content_hash, "pageCount": source.page_count,
         "createdAt": source.created_at.isoformat(), "updatedAt": source.updated_at.isoformat()}
        for source in sources
    ]


@router.get("/files")
def list_knowledge_files_route(chatbotId: str = "", user=Depends(authenticate), db: Session = Depends(get_db)):
    if not find_chatbot_for_request(db, chatbotId, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    documents = list_documents(chatbotId, _editable_source_ids(db, chatbotId))
    return [_file_response(document) for document in documents]


@router.post("/files")
def create_knowledge_file_route(payload: dict, user=Depends(authenticate), db: Session = Depends(get_db)):
    chatbot_id = payload.get("chatbotId")
    if not chatbot_id:
        raise HTTPException(status_code=400, detail="chatbotId is required")
    if not find_chatbot_for_request(db, chatbot_id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    name, content = _markdown_payload(payload)

    source = create_source(db, f"src_{uuid.uuid4()}", chatbot_id, "manual", name)

    try:
        document = create_document(chatbot_id, source.id, name, content)
    except FileExistsError:
        delete_source(db, source.id, chatbot_id)
        raise HTTPException(status_code=409, detail="A Markdown file with that name already exists")
    except ValueError as error:
        delete_source(db, source.id, chatbot_id)
        raise HTTPException(status_code=400, detail=str(error))
    except OSError:
        delete_source(db, source.id, chatbot_id)
        raise HTTPException(status_code=500, detail="Could not write the Markdown file")
    _touch_source(db, source)
    return _file_response(document)


@router.patch("/files/{fileId}")
def update_knowledge_file_route(fileId: str, payload: dict, user=Depends(authenticate), db: Session = Depends(get_db)):
    chatbot_id = payload.get("chatbotId")
    if not chatbot_id:
        raise HTTPException(status_code=400, detail="chatbotId is required")
    if not find_chatbot_for_request(db, chatbot_id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    name, content = _markdown_payload(payload)
    document = get_document(chatbot_id, fileId, _editable_source_ids(db, chatbot_id))
    if not document:
        raise HTTPException(status_code=404, detail="Markdown file not found")
    try:
        updated = update_document(document, name, content)
    except FileExistsError:
        raise HTTPException(status_code=409, detail="A Markdown file with that name already exists")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    source = db.query(Source).filter(Source.id == document.source_id).first()
    if source:
        if source.type in {"file", "manual"}:
            source.locator = updated.name
        _touch_source(db, source)
    return _file_response(updated)


@router.delete("/files/{fileId}")
def delete_knowledge_file_route(fileId: str, chatbotId: str = "", user=Depends(authenticate), db: Session = Depends(get_db)):
    if not chatbotId:
        raise HTTPException(status_code=400, detail="chatbotId required")
    if not find_chatbot_for_request(db, chatbotId, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    source_ids = _editable_source_ids(db, chatbotId)
    document = get_document(chatbotId, fileId, source_ids)
    if not document:
        raise HTTPException(status_code=404, detail="Markdown file not found")
    source = db.query(Source).filter(Source.id == document.source_id).first()
    delete_document(document)
    remaining_documents = list_documents(chatbotId, {document.source_id})
    if source and not remaining_documents:
        if source.type in {"file", "manual"}:
            delete_source(db, source.id, chatbotId)
        else:
            source.status = "empty"
            source.error = "No Markdown files remain"
            source.updated_at = datetime.utcnow()
            db.commit()
    elif source:
        _touch_source(db, source)
    return {"success": True}


def _run_ingest_url(source_id: str, chatbot_id: str, url: str):
    asyncio.run(ingest_url(source_id, chatbot_id, url))


@router.post("/sources/{chatbotId}", status_code=202)
async def create_source_route(
    chatbotId: str,
    background_tasks: BackgroundTasks,
    url: str | None = Form(None),
    file: UploadFile | None = File(None),
    user=Depends(authenticate),
    db: Session = Depends(get_db),
):
    if not find_chatbot_for_request(db, chatbotId, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    url = url.strip() if isinstance(url, str) else ""
    if not url and not file:
        raise HTTPException(status_code=400, detail="Provide a URL or file")
    if url:
        if not is_valid_url(url):
            raise HTTPException(status_code=400, detail="URL must use HTTP or HTTPS")
        ssrf_error = validate_url_for_ssrf(url)
        if ssrf_error:
            raise HTTPException(status_code=400, detail=ssrf_error)

    if file:
        raise HTTPException(
            status_code=400,
            detail="File uploads are no longer supported. Create a custom Markdown file instead.",
        )

    source_id = f"src_{uuid.uuid4()}"
    source = create_source(db, source_id, chatbotId, "url", url)
    background_tasks.add_task(_run_ingest_url, source_id, chatbotId, url)

    return {
        "id": source_id,
        "chatbotId": chatbotId,
        "type": "url",
        "locator": url,
        "status": "queued",
        "contentHash": source.content_hash,
    }


@router.delete("/sources/{sourceId}")
def delete_source_route(sourceId: str, chatbotId: str = "", user=Depends(authenticate), db: Session = Depends(get_db)):
    if not chatbotId:
        raise HTTPException(status_code=400, detail="chatbotId required")
    if not find_chatbot_for_request(db, chatbotId, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    source = db.query(Source).filter(Source.id == sourceId, Source.chatbot_id == chatbotId).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    delete_source_documents(chatbotId, sourceId)
    delete_source(db, sourceId, chatbotId)
    return {"success": True}
