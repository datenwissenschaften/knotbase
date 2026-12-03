from typing import List, Dict, Any, Literal
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from backend.db import SOURCE_STATUSES_IN_PROGRESS, Source, Message

AssistantStatus = Literal["draft", "building", "ready", "error"]

def compute_assistant_status(sources: List[Dict[str, Any]]) -> AssistantStatus:
    if not sources:
        return "draft"
    if any(s.get("status") in SOURCE_STATUSES_IN_PROGRESS for s in sources):
        return "building"
    if any(s.get("status") == "indexed" for s in sources):
        return "ready"
    return "error"

def get_last_knowledge_update(db: Session, chatbot_id: str) -> str:
    res = db.query(func.max(Source.updated_at)).filter(Source.chatbot_id == chatbot_id).scalar()
    return res.isoformat() if res else None

def get_usage_summary(db: Session, chatbot_id: str) -> Dict[str, Any]:
    res = db.query(
        func.count(func.distinct(Message.user_identifier)).label("conversations"),
        func.count(Message.id).label("messages")
    ).filter(Message.chatbot_id == chatbot_id, Message.role == "user").first()
    
    return {
        "conversations": res.conversations or 0,
        "messages": res.messages or 0
    }

def build_assistant_summary(db: Session, chatbot: Any) -> Dict[str, Any]:
    sources = db.query(Source).filter(Source.chatbot_id == chatbot.id).all()
    sources_dicts = [{"status": s.status} for s in sources]
    usage = get_usage_summary(db, chatbot.id)
    
    return {
        "_id": chatbot.id,
        "name": chatbot.name,
        "website": chatbot.website or "",
        "avatar": chatbot.avatar or "",
        "createdAt": chatbot.created_at.isoformat() if chatbot.created_at else None,
        "status": compute_assistant_status(sources_dicts),
        "lastKnowledgeUpdate": get_last_knowledge_update(db, chatbot.id),
        "conversations": usage["conversations"],
        "messages": usage["messages"],
    }
