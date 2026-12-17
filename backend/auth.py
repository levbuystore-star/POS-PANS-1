import hashlib
import secrets
from datetime import datetime
from typing import Dict, Iterable, Optional

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import AuditLog, User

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
    # Seamless single-owner mode: no login popup required.
    # If a valid token is sent, use that user; otherwise return the default owner account.
    token = extract_bearer_token(authorization)
    if token and token in ACTIVE_SESSIONS:
        user = db.query(User).filter(User.id == ACTIVE_SESSIONS[token]["user_id"]).first()
        if user and user.is_active:
            return user

    owner = db.query(User).filter(User.role == "admin").order_by(User.id.asc()).first()
    if owner:
        return owner
    first_user = db.query(User).order_by(User.id.asc()).first()
    if first_user:
        return first_user
    # Fallback transient object if DB somehow has no users yet
    return User(id=1, username="owner", full_name="Store Owner", role="admin", is_active=True)


def require_roles(allowed_roles: Iterable[str]):
    # All features unlocked in single-owner mode (no Admin/Manager/Staff restriction).
    def _checker(user: User = Depends(get_current_user)) -> User:
        return user

    return _checker


def log_audit(db: Session, actor: str, action: str, details: str = "") -> None:
    entry = AuditLog(actor=actor, action=action, details=details)
    db.add(entry)
    db.commit()
