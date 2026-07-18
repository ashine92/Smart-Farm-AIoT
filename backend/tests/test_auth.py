"""
Authentication API tests.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_user(client: AsyncClient):
    """Test user registration."""
    response = await client.post("/api/v1/auth/register", json={
        "username": "testuser",
        "email": "test@example.com",
        "full_name": "Test User",
        "password": "testpass123",
        "role": "user",
    })
    assert response.status_code == 201
    data = response.json()
    assert data["success"] is True
    assert data["data"]["username"] == "testuser"
    assert data["data"]["email"] == "test@example.com"


@pytest.mark.asyncio
async def test_register_duplicate_username(client: AsyncClient):
    """Test duplicate username registration fails."""
    user_data = {
        "username": "duplicate",
        "email": "dup1@example.com",
        "full_name": "Dup User",
        "password": "testpass123",
        "role": "user",
    }
    await client.post("/api/v1/auth/register", json=user_data)

    user_data["email"] = "dup2@example.com"
    response = await client.post("/api/v1/auth/register", json=user_data)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    """Test successful login."""
    # Register first
    await client.post("/api/v1/auth/register", json={
        "username": "loginuser",
        "email": "login@example.com",
        "full_name": "Login User",
        "password": "testpass123",
        "role": "user",
    })

    # Login
    response = await client.post("/api/v1/auth/login", json={
        "username": "loginuser",
        "password": "testpass123",
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data["data"]
    assert "refresh_token" in data["data"]
    assert data["data"]["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    """Test login with wrong password."""
    await client.post("/api/v1/auth/register", json={
        "username": "wrongpass",
        "email": "wrong@example.com",
        "full_name": "Wrong Pass",
        "password": "testpass123",
        "role": "user",
    })

    response = await client.post("/api/v1/auth/login", json={
        "username": "wrongpass",
        "password": "wrongpassword",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_profile_authenticated(client: AsyncClient):
    """Test getting profile with valid token."""
    # Register and login
    await client.post("/api/v1/auth/register", json={
        "username": "profileuser",
        "email": "profile@example.com",
        "full_name": "Profile User",
        "password": "testpass123",
        "role": "user",
    })
    login_resp = await client.post("/api/v1/auth/login", json={
        "username": "profileuser",
        "password": "testpass123",
    })
    token = login_resp.json()["data"]["access_token"]

    # Get profile
    response = await client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {token}"
    })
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
