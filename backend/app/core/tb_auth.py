import httpx

from app.core.config import get_settings

async def get_tb_token() -> str | None:
    """Gọi API đăng nhập ThingsBoard để lấy JWT Token mới"""
    settings = get_settings()
    if not settings.thingsboard_username or not settings.thingsboard_password:
        return None
    url = f"{settings.thingsboard_url.rstrip('/')}/api/auth/login"
    payload = {
        "username": settings.thingsboard_username,
        "password": settings.thingsboard_password,
    }
    
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            return response.json().get("token")
    except (httpx.HTTPError, OSError):
        return None