import hashlib
import secrets
import uuid
import jwt
from datetime import datetime, timedelta
from typing import Optional, Any
from fastapi import Header, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from backend.config import (
    ACCESS_TOKEN_EXPIRY_MINUTES, ADMIN_EMAIL, DISABLE_AUTH, DEFAULT_USER_ID, JWT_SECRET, REFRESH_TOKEN_EXPIRY_DAYS,
)
from backend.db import SessionLocal, User, Chatbot

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRY_MINUTES))
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, JWT_SECRET, algorithm="HS256")

def create_refresh_token(user_id: str) -> tuple[str, str, datetime]:
    """Returns (jwt, jti, expires_at). The caller persists (jti, expires_at) so the token can
    be revoked; the JWT itself is never stored, only handed to the client."""
    jti = uuid.uuid4().hex
    expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRY_DAYS)
    token = jwt.encode({"userId": user_id, "jti": jti, "exp": expire, "type": "refresh"}, JWT_SECRET, algorithm="HS256")
    return token, jti, expire

def verify_token(token: str, expected_type: str = "access"):
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != expected_type:
        return None
    return payload

def hash_magic_link_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

def generate_magic_link_token() -> str:
    return secrets.token_urlsafe(32)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

async def authenticate(
    authorization: Optional[str] = Header(None),
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    if DISABLE_AUTH:
        return {"userId": DEFAULT_USER_ID, "email": "local@knotbase.local"}
    
    actual_token = None
    if authorization and authorization.startswith("Bearer "):
        actual_token = authorization.split(" ")[1]
    elif token:
        actual_token = token
        
    if not actual_token:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    payload = verify_token(actual_token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
        
    return payload

def is_admin_email(email: str) -> bool:
    return bool(ADMIN_EMAIL) and email.strip().lower() == ADMIN_EMAIL

def find_chatbot_for_request(db: Session, chatbot_id: str, user_id: str = None):
    if DISABLE_AUTH:
        return db.query(Chatbot).filter(Chatbot.id == chatbot_id).first()
    return db.query(Chatbot).filter(Chatbot.id == chatbot_id, Chatbot.user_id == user_id).first()

def list_chatbots_for_request(db: Session, user_id: str):
    if DISABLE_AUTH:
        # Show all chatbots for the default local user
        all_bots = db.query(Chatbot).filter(Chatbot.user_id == user_id).all()
        if all_bots:
            return all_bots
        # Fallback to demo user
        demo_user = db.query(User).filter(User.email == "demo@example.com").first()
        if demo_user and demo_user.id != user_id:
            return db.query(Chatbot).filter(Chatbot.user_id == demo_user.id).all()
        return all_bots
    return db.query(Chatbot).filter(Chatbot.user_id == user_id).all()
