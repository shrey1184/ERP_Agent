"""Optional dashboard login using signed, expiring tokens (stdlib only)."""
import base64
import hashlib
import hmac
import secrets
import time

from fastapi import Header, HTTPException

from .config import settings

_FALLBACK_KEY = secrets.token_hex(32)


def _key() -> bytes:
    return (settings.secret_key or _FALLBACK_KEY).encode()


def _sign(payload: str) -> str:
    return hmac.new(_key(), payload.encode(), hashlib.sha256).hexdigest()


def auth_required() -> bool:
    return bool(settings.dashboard_password)


def make_token(user: str) -> str:
    exp = int(time.time()) + settings.session_hours * 3600
    payload = base64.urlsafe_b64encode(f"{user}|{exp}".encode()).decode()
    return f"{payload}.{_sign(payload)}"


def read_token(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    payload, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(sig, _sign(payload)):
        return None
    try:
        user, exp = base64.urlsafe_b64decode(payload).decode().rsplit("|", 1)
        return user if int(exp) > time.time() else None
    except Exception:
        return None


def current_user(authorization: str | None) -> str | None:
    if not auth_required():
        return settings.dashboard_user
    if authorization and authorization.lower().startswith("bearer "):
        return read_token(authorization[7:])
    return None


def require_login(authorization: str | None = Header(default=None)) -> str:
    user = current_user(authorization)
    if not user:
        raise HTTPException(401, "Please sign in")
    return user
