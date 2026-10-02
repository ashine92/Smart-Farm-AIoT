"""
Authentication and User Management API tests.

Covers:
  AUTH-01: Login
  AUTH-02: Refresh
  USR-01: User CRUD
  USR-02: Role assignment
"""

import asyncio
import pytest
from httpx import AsyncClient


# ═══════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════

async def register_user(client: AsyncClient, **overrides) -> dict:
    """Register a user and return the response JSON."""
    defaults = {
        "username": "testuser",
        "email": "test@example.com",
        "full_name": "Test User",
        "password": "testpass123",
        "role": "FARMER",
    }
    defaults.update(overrides)
    resp = await client.post("/api/v1/auth/register", json=defaults)
    return resp


async def login_user(client: AsyncClient, username: str, password: str) -> dict:
    """Login and return the response JSON."""
    resp = await client.post("/api/v1/auth/login", json={
        "username": username,
        "password": password,
    })
    return resp


async def create_admin(client: AsyncClient) -> tuple[str, str]:
    """Register an ADMIN user and return (access_token, refresh_token)."""
    await register_user(
        client,
        username="adminuser",
        email="admin@example.com",
        full_name="Admin User",
        password="admin12345",
        role="ADMIN",
    )
    resp = await login_user(client, "adminuser", "admin12345")
    data = resp.json()["data"]
    return data["access_token"], data["refresh_token"]


def auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ═══════════════════════════════════════════════════════════════════════════
# AUTH-01 — Login
# ═══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    """✓ Login đúng thông tin → 200 + tokens."""
    await register_user(client, username="loginuser", email="login@example.com")
    resp = await login_user(client, "loginuser", "testpass123")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"
    assert data["expires_in"] > 0


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    """✓ Sai password → 401."""
    await register_user(client, username="wrongpw", email="wrongpw@example.com")
    resp = await login_user(client, "wrongpw", "bad_password")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_user_not_exists(client: AsyncClient):
    """✓ User không tồn tại → 401."""
    resp = await login_user(client, "ghost_user", "whatever")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_inactive_user(client: AsyncClient):
    """✓ User inactive → 401."""
    # Register admin + target user
    admin_token, _ = await create_admin(client)
    await register_user(client, username="inactive1", email="inactive1@example.com")

    # Login to get user id
    login_resp = await login_user(client, "inactive1", "testpass123")
    user_id = login_resp.json()["data"]["user"]["id"]

    # Admin deactivates the user
    await client.patch(
        f"/api/v1/users/{user_id}/status",
        json={"is_active": False},
        headers=auth_header(admin_token),
    )

    # Inactive user tries to login
    resp = await login_user(client, "inactive1", "testpass123")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_returns_access_and_refresh_tokens(client: AsyncClient):
    """✓ Sinh Access Token và Refresh Token."""
    await register_user(client, username="tokenuser", email="token@example.com")
    resp = await login_user(client, "tokenuser", "testpass123")
    data = resp.json()["data"]
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["access_token"] != data["refresh_token"]


# ═══════════════════════════════════════════════════════════════════════════
# AUTH-02 — Refresh
# ═══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_refresh_valid_token(client: AsyncClient):
    """✓ Refresh Token hợp lệ → new access token."""
    await register_user(client, username="refreshuser", email="refresh@example.com")
    login_resp = await login_user(client, "refreshuser", "testpass123")
    refresh_tok = login_resp.json()["data"]["refresh_token"]

    await asyncio.sleep(1)  # Ensure token issued at timestamp differs
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_tok})
    assert resp.status_code == 200
    new_data = resp.json()["data"]
    assert "access_token" in new_data
    assert new_data["access_token"] != login_resp.json()["data"]["access_token"]


@pytest.mark.asyncio
async def test_refresh_invalid_token(client: AsyncClient):
    """✓ Token sai → 401."""
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": "invalid.token.here"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_refresh_expired_or_malformed(client: AsyncClient):
    """✓ Token hết hạn/malformed → 401."""
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": "eyJ.bad.token"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_refresh_inactive_user(client: AsyncClient):
    """✓ User inactive → 401 on refresh."""
    admin_token, _ = await create_admin(client)
    await register_user(client, username="ref_inactive", email="ref_inactive@example.com")
    login_resp = await login_user(client, "ref_inactive", "testpass123")
    refresh_tok = login_resp.json()["data"]["refresh_token"]
    user_id = login_resp.json()["data"]["user"]["id"]

    # Deactivate
    await client.patch(
        f"/api/v1/users/{user_id}/status",
        json={"is_active": False},
        headers=auth_header(admin_token),
    )

    # Refresh should fail
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_tok})
    assert resp.status_code == 401


# ═══════════════════════════════════════════════════════════════════════════
# USR-01 — User Management
# ═══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_admin_list_users(client: AsyncClient):
    """✓ ADMIN xem danh sách user."""
    admin_token, _ = await create_admin(client)
    resp = await client.get("/api/v1/users", headers=auth_header(admin_token))
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data


@pytest.mark.asyncio
async def test_admin_create_user(client: AsyncClient):
    """✓ ADMIN tạo user."""
    admin_token, _ = await create_admin(client)
    resp = await client.post("/api/v1/users", json={
        "username": "newuser",
        "email": "newuser@example.com",
        "full_name": "New User",
        "password": "newpass123",
        "role": "FARMER",
    }, headers=auth_header(admin_token))
    assert resp.status_code == 201
    assert resp.json()["data"]["username"] == "newuser"


@pytest.mark.asyncio
async def test_admin_update_user(client: AsyncClient):
    """✓ ADMIN cập nhật user."""
    admin_token, _ = await create_admin(client)
    # Create a user first
    create_resp = await client.post("/api/v1/users", json={
        "username": "updateme",
        "email": "updateme@example.com",
        "full_name": "Update Me",
        "password": "updatepass123",
        "role": "FARMER",
    }, headers=auth_header(admin_token))
    user_id = create_resp.json()["data"]["id"]

    # Update
    resp = await client.patch(f"/api/v1/users/{user_id}", json={
        "full_name": "Updated Name",
    }, headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert resp.json()["data"]["full_name"] == "Updated Name"


@pytest.mark.asyncio
async def test_admin_deactivate_user(client: AsyncClient):
    """✓ ADMIN deactivate user."""
    admin_token, _ = await create_admin(client)
    create_resp = await client.post("/api/v1/users", json={
        "username": "deactme",
        "email": "deactme@example.com",
        "full_name": "Deact Me",
        "password": "deactpass123",
        "role": "FARMER",
    }, headers=auth_header(admin_token))
    user_id = create_resp.json()["data"]["id"]

    resp = await client.patch(f"/api/v1/users/{user_id}/status", json={
        "is_active": False,
    }, headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert resp.json()["data"]["is_active"] is False


@pytest.mark.asyncio
async def test_nonadmin_forbidden_list(client: AsyncClient):
    """✓ Non-admin bị 403."""
    await register_user(client, username="farmer1", email="farmer1@example.com", role="FARMER")
    login_resp = await login_user(client, "farmer1", "testpass123")
    token = login_resp.json()["data"]["access_token"]

    resp = await client.get("/api/v1/users", headers=auth_header(token))
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_nonadmin_forbidden_create(client: AsyncClient):
    """✓ Non-admin cannot create users → 403."""
    await register_user(client, username="farmer2", email="farmer2@example.com", role="FARMER")
    login_resp = await login_user(client, "farmer2", "testpass123")
    token = login_resp.json()["data"]["access_token"]

    resp = await client.post("/api/v1/users", json={
        "username": "hacker",
        "email": "hacker@example.com",
        "full_name": "Hacker",
        "password": "hacker123",
        "role": "ADMIN",
    }, headers=auth_header(token))
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_duplicate_username_rejected(client: AsyncClient):
    """✓ Duplicate username bị từ chối → 409."""
    admin_token, _ = await create_admin(client)
    await client.post("/api/v1/users", json={
        "username": "dupuser",
        "email": "dup1@example.com",
        "full_name": "Dup User 1",
        "password": "duppass123",
        "role": "FARMER",
    }, headers=auth_header(admin_token))

    resp = await client.post("/api/v1/users", json={
        "username": "dupuser",
        "email": "dup2@example.com",
        "full_name": "Dup User 2",
        "password": "duppass123",
        "role": "FARMER",
    }, headers=auth_header(admin_token))
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_duplicate_email_rejected(client: AsyncClient):
    """✓ Duplicate email bị từ chối → 409."""
    admin_token, _ = await create_admin(client)
    await client.post("/api/v1/users", json={
        "username": "emaildup1",
        "email": "dupemail@example.com",
        "full_name": "Email Dup 1",
        "password": "duppass123",
        "role": "FARMER",
    }, headers=auth_header(admin_token))

    resp = await client.post("/api/v1/users", json={
        "username": "emaildup2",
        "email": "dupemail@example.com",
        "full_name": "Email Dup 2",
        "password": "duppass123",
        "role": "FARMER",
    }, headers=auth_header(admin_token))
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_get_user_not_found(client: AsyncClient):
    """✓ User không tồn tại → 404."""
    admin_token, _ = await create_admin(client)
    resp = await client.get(
        "/api/v1/users/00000000-0000-0000-0000-000000000000",
        headers=auth_header(admin_token),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_unauthenticated_access(client: AsyncClient):
    """✓ Chưa xác thực → 401."""
    resp = await client.get("/api/v1/users")
    assert resp.status_code == 401


# ═══════════════════════════════════════════════════════════════════════════
# USR-02 — Role Assignment
# ═══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_admin_change_role(client: AsyncClient):
    """✓ ADMIN thay đổi Role."""
    admin_token, _ = await create_admin(client)
    create_resp = await client.post("/api/v1/users", json={
        "username": "roleuser",
        "email": "roleuser@example.com",
        "full_name": "Role User",
        "password": "rolepass123",
        "role": "FARMER",
    }, headers=auth_header(admin_token))
    user_id = create_resp.json()["data"]["id"]

    resp = await client.patch(f"/api/v1/users/{user_id}/role", json={
        "role": "FARM_MANAGER",
    }, headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert resp.json()["data"]["role"] == "FARM_MANAGER"


@pytest.mark.asyncio
async def test_invalid_role_rejected(client: AsyncClient):
    """✓ Role không hợp lệ → 422."""
    admin_token, _ = await create_admin(client)
    create_resp = await client.post("/api/v1/users", json={
        "username": "badrole",
        "email": "badrole@example.com",
        "full_name": "Bad Role",
        "password": "badrolepass",
        "role": "FARMER",
    }, headers=auth_header(admin_token))
    user_id = create_resp.json()["data"]["id"]

    resp = await client.patch(f"/api/v1/users/{user_id}/role", json={
        "role": "SUPER_ADMIN",
    }, headers=auth_header(admin_token))
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_role_change_user_not_found(client: AsyncClient):
    """✓ User không tồn tại → 404."""
    admin_token, _ = await create_admin(client)
    resp = await client.patch(
        "/api/v1/users/00000000-0000-0000-0000-000000000000/role",
        json={"role": "ADMIN"},
        headers=auth_header(admin_token),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_nonadmin_cannot_change_role(client: AsyncClient):
    """✓ Non-admin bị 403 khi đổi role."""
    await register_user(client, username="farmer3", email="farmer3@example.com", role="FARMER")
    login_resp = await login_user(client, "farmer3", "testpass123")
    token = login_resp.json()["data"]["access_token"]
    user_id = login_resp.json()["data"]["user"]["id"]

    resp = await client.patch(
        f"/api/v1/users/{user_id}/role",
        json={"role": "ADMIN"},
        headers=auth_header(token),
    )
    assert resp.status_code == 403


# ═══════════════════════════════════════════════════════════════════════════
# AUTH — Register (existing functionality)
# ═══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_register_user(client: AsyncClient):
    """Test user registration."""
    response = await register_user(client)
    assert response.status_code == 201
    data = response.json()
    assert data["success"] is True
    assert data["data"]["username"] == "testuser"
    assert data["data"]["email"] == "test@example.com"


@pytest.mark.asyncio
async def test_register_duplicate_username(client: AsyncClient):
    """Test duplicate username registration fails."""
    await register_user(client, username="duplicate", email="dup1@example.com")
    resp = await register_user(client, username="duplicate", email="dup2@example.com")
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_get_profile_authenticated(client: AsyncClient):
    """Test getting profile with valid token."""
    await register_user(client, username="profileuser", email="profile@example.com")
    login_resp = await login_user(client, "profileuser", "testpass123")
    token = login_resp.json()["data"]["access_token"]

    response = await client.get("/api/v1/auth/me", headers=auth_header(token))
    assert response.status_code == 200
    assert response.json()["data"]["username"] == "profileuser"


@pytest.mark.asyncio
async def test_get_profile_unauthorized(client: AsyncClient):
    """Test getting profile without token."""
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    """Test health check endpoint."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
