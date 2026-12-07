"""
Security utilities: JWT token creation/validation, password hashing.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

settings = get_settings()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a plain-text password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a bcrypt hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    data: dict[str, Any],
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    session_exp = min(int(data.get("session_exp") or (now + timedelta(minutes=settings.jwt_session_expire_minutes)).timestamp()),
                      int((now + timedelta(minutes=settings.jwt_session_expire_minutes)).timestamp()))
    expire = now + (
        expires_delta
        or timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )
    to_encode.update({"exp": min(int(expire.timestamp()), session_exp), "iat": int(now.timestamp()),
                      "session_exp": session_exp, "type": "access"})
    return jwt.encode(
        to_encode,
        settings.effective_jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def create_refresh_token(
    data: dict[str, Any],
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a JWT refresh token."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    session_exp = min(int(data.get("session_exp") or (now + timedelta(minutes=settings.jwt_session_expire_minutes)).timestamp()),
                      int((now + timedelta(minutes=settings.jwt_session_expire_minutes)).timestamp()))
    expire = now + (
        expires_delta
        or timedelta(days=settings.jwt_refresh_token_expire_days)
    )
    to_encode.update({"exp": min(int(expire.timestamp()), session_exp), "iat": int(now.timestamp()),
                      "session_exp": session_exp, "type": "refresh"})
    return jwt.encode(
        to_encode,
        settings.effective_jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def decode_token(token: str) -> dict[str, Any]:
    """
    Decode and validate a JWT token.

    Raises:
        JWTError: If the token is invalid or expired.
    """
    try:
        payload = jwt.decode(
            token,
            settings.effective_jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        session_exp = payload.get("session_exp")
        if not isinstance(session_exp, (int, float)) or session_exp <= datetime.now(timezone.utc).timestamp():
            raise JWTError("Login session expired; please sign in again")
        return payload
    except JWTError:
        raise


def verify_access_token(token: str) -> Optional[str]:
    """
    Verify an access token and return the subject (user ID).
    Returns None if the token is invalid.
    """
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None
        sub: Optional[str] = payload.get("sub")
        if sub is None:
            return None
        return sub
    except JWTError:
        return None


def verify_refresh_token(token: str) -> Optional[str]:
    """
    Verify a refresh token and return the subject (user ID).
    Returns None if the token is invalid.
    """
    try:
        payload = decode_token(token)
        if payload.get("type") != "refresh":
            return None
        sub: Optional[str] = payload.get("sub")
        if sub is None:
            return None
        return sub
    except JWTError:
        return None
