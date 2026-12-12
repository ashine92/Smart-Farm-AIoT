import time
import httpx

from app.core.config import get_settings
from app.core.http_client import background_http_client

_cached_token: str | None = None
_token_expires_at: float = 0.0


async def get_tb_token(force_refresh: bool = False) -> str | None:
    """Gọi API đăng nhập ThingsBoard để lấy JWT Token, có bộ nhớ đệm (cache) 10 phút"""
    global _cached_token, _token_expires_at

    now = time.time()
    if not force_refresh and _cached_token and now < _token_expires_at:
        return _cached_token

    settings = get_settings()
    if not settings.thingsboard_username or not settings.thingsboard_password:
        return None
    url = f"{settings.thingsboard_url.rstrip('/')}/api/auth/login"
    payload = {
        "username": settings.thingsboard_username,
        "password": settings.thingsboard_password,
    }

    try:
        async with background_http_client(timeout=10) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            token = response.json().get("token")
            if token:
                _cached_token = token
                _token_expires_at = now + 600  # Cache 10 phút
                return token
    except (httpx.HTTPError, OSError):
        return None
    return None
