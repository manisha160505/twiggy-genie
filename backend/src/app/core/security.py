"""Password hashing and signed tokens."""

import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config.settings import get_settings

_hasher = PasswordHasher()
ISSUER = "twiggy"
TokenKind = Literal["session", "mcp"]


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except (VerificationError, InvalidHashError):
        return False


def issue_token(user_id: str, token_version: int, kind: TokenKind, ttl: timedelta) -> str:
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "sub": user_id,
        "kind": kind,
        "ver": token_version,
        "iat": now,
        "exp": now + ttl,
    }
    return jwt.encode(claims, get_settings().jwt_secret, algorithm="HS256")


def read_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=["HS256"],
            issuer=ISSUER,
            options={"require": ["exp", "sub", "ver", "kind"]},
        )
    except jwt.PyJWTError:
        return None


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_urlsafe(16)}"


def clean_name(text: str, limit: int = 24) -> str:
    """Names typed by people end up near a language model, so keep them to plain name characters."""
    return re.sub(r"[^\w .'-]", "", text, flags=re.UNICODE).strip()[:limit]
