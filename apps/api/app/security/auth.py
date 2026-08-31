from __future__ import annotations

from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import Settings

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGO = "HS256"
COOKIE = "ourbit_session"


def hash_password(raw: str) -> str:
    return pwd.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    return pwd.verify(raw, hashed)


def create_token(settings: Settings, username: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(seconds=settings.session_ttl_seconds)
    return jwt.encode({"sub": username, "exp": exp}, settings.session_secret, algorithm=ALGO)


def read_token(settings: Settings, token: str) -> str | None:
    try:
        payload = jwt.decode(token, settings.session_secret, algorithms=[ALGO])
        sub = payload.get("sub")
        return str(sub) if sub else None
    except JWTError:
        return None
