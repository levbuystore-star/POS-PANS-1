import hashlib
import secrets
from datetime import datetime
from typing import Dict, Iterable, Optional

from fastapi import Depends, HTTPException, Header, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import AuditLog, User

# In-memory Bearer token session store: token -> {"user_id": int, "created_at": datetime}
ACTIVE_SESSIONS: Dict[str, dict] = {}


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    return hash_password(password) == password_hash


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    ACTIVE_SESSIONS[token] = {"user_id": user_id, "created_at": datetime.utcnow()}
    return token


def revoke_session(token: str) -> None:
    ACTIVE_SESSIONS.pop(token, None)


def extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    token = extract_bearer_token(authorization)
    if not token or token not in ACTIVE_SESSIONS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token. Please log in again.",
        )
    session_info = ACTIVE_SESSIONS[token]
    user = db.query(User).filter(User.id == session_info["user_id"]).first()
    if not user or not user.is_active:
        ACTIVE_SESSIONS.pop(token, None)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or no longer exists.",
        )
    return user


def require_roles(allowed_roles: Iterable[str]):
    allowed = set(allowed_roles)

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {', '.join(sorted(allowed))}.",
            )
        return user

    return _checker


def log_audit(db: Session, actor: str, action: str, details: str = "") -> None:
    entry = AuditLog(actor=actor, action=action, details=details)
    db.add(entry)
    db.commit()
