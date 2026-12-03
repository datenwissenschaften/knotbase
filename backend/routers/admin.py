"""User administration, restricted to the account named by ADMIN_EMAIL."""

import uuid
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.auth import authenticate, create_access_token, get_db, is_admin_email
from backend.config import AVATAR_DIR, WIDGET_ICON_DIR
from backend.db import Chatbot, MagicLink, Message, RefreshToken, User, find_user_by_email, find_user_by_id
from backend.knowledge import delete_chatbot_documents
from backend.lib.validation import is_valid_email

router = APIRouter(prefix="/api/admin")


class CreateUserBody(BaseModel):
    email: str | None = None


def require_admin(user=Depends(authenticate), db: Session = Depends(get_db)) -> User:
    """Check the signed user ID against the database instead of trusting an email claim alone."""
    stored = find_user_by_id(db, user.get("userId", ""))
    if not stored or not is_admin_email(stored.email):
        raise HTTPException(status_code=403, detail="Administrator access required")
    return stored


def _user_payloads(db: Session) -> list[dict]:
    message_counts = dict(
        db.query(Chatbot.id, func.count(Message.id))
        .outerjoin(Message, Message.chatbot_id == Chatbot.id)
        .group_by(Chatbot.id)
        .all()
    )
    users = db.query(User).order_by(User.created_at.desc(), User.email.asc()).all()
    payloads = []
    for user in users:
        assistants = [
            {
                "id": assistant.id,
                "name": assistant.name,
                "website": assistant.website or "",
                "messageCount": int(message_counts.get(assistant.id, 0)),
            }
            for assistant in sorted(user.chatbots, key=lambda item: item.created_at or user.created_at, reverse=True)
        ]
        payloads.append({
            "id": user.id,
            "email": user.email,
            "isAdmin": is_admin_email(user.email),
            "createdAt": user.created_at.isoformat() if user.created_at else "",
            "assistantCount": len(assistants),
            "totalMessages": sum(item["messageCount"] for item in assistants),
            "assistants": assistants,
        })
    return payloads


@router.get("/users")
def list_users(admin=Depends(require_admin), db: Session = Depends(get_db)):
    return _user_payloads(db)


@router.post("/users", status_code=201)
def create_user(body: CreateUserBody, admin=Depends(require_admin), db: Session = Depends(get_db)):
    email = body.email.strip().lower() if isinstance(body.email, str) else ""
    if not is_valid_email(email):
        raise HTTPException(status_code=400, detail="A valid email address is required")
    if find_user_by_email(db, email):
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    user = User(
        id="user_" + uuid.uuid4().hex[:8],
        email=email,
        password=None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return next(item for item in _user_payloads(db) if item["id"] == user.id)


@router.delete("/users/{user_id}")
def delete_user(user_id: str, admin=Depends(require_admin), db: Session = Depends(get_db)):
    user = find_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if is_admin_email(user.email):
        raise HTTPException(status_code=400, detail="The platform administrator cannot be deleted")

    assistant_ids = [assistant.id for assistant in user.chatbots]
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id).delete(synchronize_session=False)
    db.query(MagicLink).filter(func.lower(MagicLink.email) == user.email.lower()).delete(synchronize_session=False)
    db.delete(user)
    db.commit()

    for assistant_id in assistant_ids:
        delete_chatbot_documents(assistant_id)
        for directory in (Path(AVATAR_DIR), Path(WIDGET_ICON_DIR)):
            for path in directory.glob(f"{assistant_id}.*") if directory.is_dir() else ():
                path.unlink(missing_ok=True)
    return {"success": True}


@router.post("/users/{user_id}/impersonate")
def impersonate_user(user_id: str, admin=Depends(require_admin), db: Session = Depends(get_db)):
    target = find_user_by_id(db, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="You are already signed in as this user")
    access_token = create_access_token(
        {
            "userId": target.id,
            "email": target.email,
            "impersonatedBy": admin.id,
        },
        expires_delta=timedelta(minutes=30),
    )
    return {
        "accessToken": access_token,
        "user": {"id": target.id, "email": target.email, "isAdmin": is_admin_email(target.email)},
    }
