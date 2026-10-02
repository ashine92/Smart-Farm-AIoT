"""
Test suite for Farm API — FARM-01 / FARM-02 authorization and functional tests.

Covers:
- ADMIN: full access
- FARM_MANAGER: scoped to assigned farms
- FARMER: read-only, scoped to own farm
- IDOR prevention
- 403 / 404 / 422 error handling
"""

import uuid
import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.user import User
from app.models.user_farm_assignment import UserFarmAssignment


# ── Helpers ──────────────────────────────────────────────────────────────

def _make_token(user_id: str) -> dict:
    """Create an Authorization header with a valid JWT for the given user_id."""
    token = create_access_token({"sub": user_id, "type": "access"})
    return {"Authorization": f"Bearer {token}"}


async def _create_user(
    db: AsyncSession,
    *,
    role: UserRole = UserRole.FARMER,
    farm_id: uuid.UUID | None = None,
    username: str | None = None,
) -> User:
    """Insert a user directly into the test database."""
    user = User(
        id=uuid.uuid4(),
        username=username or f"user_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex[:8]}@test.com",
        hashed_password="$2b$12$fakehash",
        full_name="Test User",
        role=role,
        is_active=True,
        farm_id=farm_id,
    )
    db.add(user)
    await db.flush()
    return user


async def _create_farm(db: AsyncSession, name: str = "Test Farm") -> Farm:
    """Insert a farm directly into the test database."""
    farm = Farm(
        id=uuid.uuid4(),
        name=name,
        location="Test Location",
        crop_type="pineapple",
    )
    db.add(farm)
    await db.flush()
    return farm


async def _assign_manager(
    db: AsyncSession, user_id: uuid.UUID, farm_id: uuid.UUID
) -> None:
    """Create a user_farm_assignment record."""
    assignment = UserFarmAssignment(
        user_id=user_id,
        farm_id=farm_id,
    )
    db.add(assignment)
    await db.flush()


# ── FARM-01: List Farms ─────────────────────────────────────────────────

class TestListFarms:
    """GET /api/v1/farms — resource-scoped listing."""

    @pytest.mark.asyncio
    async def test_admin_sees_all_farms(self, client: AsyncClient, db_session: AsyncSession):
        admin = await _create_user(db_session, role=UserRole.ADMIN)
        farm1 = await _create_farm(db_session, "Farm Alpha")
        farm2 = await _create_farm(db_session, "Farm Beta")
        await db_session.commit()

        resp = await client.get("/api/v1/farms", headers=_make_token(str(admin.id)))
        assert resp.status_code == 200
        data = resp.json()["data"]
        farm_ids = {f["id"] for f in data}
        assert str(farm1.id) in farm_ids
        assert str(farm2.id) in farm_ids

    @pytest.mark.asyncio
    async def test_manager_sees_only_assigned_farms(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        manager = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        farm_assigned = await _create_farm(db_session, "Assigned Farm")
        farm_other = await _create_farm(db_session, "Other Farm")
        await _assign_manager(db_session, manager.id, farm_assigned.id)
        await db_session.commit()

        resp = await client.get("/api/v1/farms", headers=_make_token(str(manager.id)))
        assert resp.status_code == 200
        data = resp.json()["data"]
        farm_ids = {f["id"] for f in data}
        assert str(farm_assigned.id) in farm_ids
        assert str(farm_other.id) not in farm_ids  # IDOR prevention

    @pytest.mark.asyncio
    async def test_farmer_sees_only_own_farm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        farm = await _create_farm(db_session, "Farmer's Farm")
        farmer = await _create_user(
            db_session, role=UserRole.FARMER, farm_id=farm.id
        )
        other_farm = await _create_farm(db_session, "Other Farm")
        await db_session.commit()

        resp = await client.get("/api/v1/farms", headers=_make_token(str(farmer.id)))
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 1
        assert data[0]["id"] == str(farm.id)

    @pytest.mark.asyncio
    async def test_farmer_without_farm_sees_empty(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        farmer = await _create_user(db_session, role=UserRole.FARMER)
        await db_session.commit()

        resp = await client.get("/api/v1/farms", headers=_make_token(str(farmer.id)))
        assert resp.status_code == 200
        assert resp.json()["data"] == []

    @pytest.mark.asyncio
    async def test_unauthenticated_request_returns_401(self, client: AsyncClient):
        resp = await client.get("/api/v1/farms")
        assert resp.status_code == 401


# ── FARM-01: Get Farm Detail ────────────────────────────────────────────

class TestGetFarm:
    """GET /api/v1/farms/{farm_id} — detail with scope check."""

    @pytest.mark.asyncio
    async def test_admin_can_get_any_farm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        admin = await _create_user(db_session, role=UserRole.ADMIN)
        farm = await _create_farm(db_session)
        await db_session.commit()

        resp = await client.get(
            f"/api/v1/farms/{farm.id}", headers=_make_token(str(admin.id))
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["id"] == str(farm.id)

    @pytest.mark.asyncio
    async def test_manager_can_get_assigned_farm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        manager = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        farm = await _create_farm(db_session)
        await _assign_manager(db_session, manager.id, farm.id)
        await db_session.commit()

        resp = await client.get(
            f"/api/v1/farms/{farm.id}", headers=_make_token(str(manager.id))
        )
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_manager_cannot_get_unassigned_farm_403(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        manager = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        farm = await _create_farm(db_session)
        await db_session.commit()

        resp = await client.get(
            f"/api/v1/farms/{farm.id}", headers=_make_token(str(manager.id))
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_farmer_can_get_own_farm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        farm = await _create_farm(db_session)
        farmer = await _create_user(
            db_session, role=UserRole.FARMER, farm_id=farm.id
        )
        await db_session.commit()

        resp = await client.get(
            f"/api/v1/farms/{farm.id}", headers=_make_token(str(farmer.id))
        )
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_farmer_cannot_get_other_farm_403(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        farm = await _create_farm(db_session, "Own Farm")
        other_farm = await _create_farm(db_session, "Other Farm")
        farmer = await _create_user(
            db_session, role=UserRole.FARMER, farm_id=farm.id
        )
        await db_session.commit()

        resp = await client.get(
            f"/api/v1/farms/{other_farm.id}", headers=_make_token(str(farmer.id))
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_nonexistent_farm_returns_404(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        admin = await _create_user(db_session, role=UserRole.ADMIN)
        await db_session.commit()

        fake_id = uuid.uuid4()
        resp = await client.get(
            f"/api/v1/farms/{fake_id}", headers=_make_token(str(admin.id))
        )
        assert resp.status_code == 404


# ── FARM-02: Create Farm ────────────────────────────────────────────────

class TestCreateFarm:
    """POST /api/v1/farms — create with permission check."""

    @pytest.mark.asyncio
    async def test_admin_can_create_farm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        admin = await _create_user(db_session, role=UserRole.ADMIN)
        await db_session.commit()

        payload = {
            "name": "New Admin Farm",
            "location": "Somewhere",
            "crop_type": "pineapple",
        }
        resp = await client.post(
            "/api/v1/farms/", json=payload, headers=_make_token(str(admin.id))
        )
        assert resp.status_code == 201
        assert resp.json()["data"]["name"] == "New Admin Farm"

    @pytest.mark.asyncio
    async def test_manager_can_create_farm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        manager = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        await db_session.commit()

        payload = {
            "name": "Manager Farm",
            "location": "Manager Location",
        }
        resp = await client.post(
            "/api/v1/farms/", json=payload, headers=_make_token(str(manager.id))
        )
        assert resp.status_code == 201

    @pytest.mark.asyncio
    async def test_farmer_cannot_create_farm_403(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        farmer = await _create_user(db_session, role=UserRole.FARMER)
        await db_session.commit()

        payload = {"name": "Illegal Farm", "location": "Nowhere"}
        resp = await client.post(
            "/api/v1/farms/", json=payload, headers=_make_token(str(farmer.id))
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_create_farm_invalid_payload_422(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        admin = await _create_user(db_session, role=UserRole.ADMIN)
        await db_session.commit()

        # Missing required 'location' field
        payload = {"name": ""}
        resp = await client.post(
            "/api/v1/farms/", json=payload, headers=_make_token(str(admin.id))
        )
        assert resp.status_code == 422


# ── FARM-02: Update Farm ────────────────────────────────────────────────

class TestUpdateFarm:
    """PUT /api/v1/farms/{farm_id} — update with scope check."""

    @pytest.mark.asyncio
    async def test_admin_can_update_any_farm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        admin = await _create_user(db_session, role=UserRole.ADMIN)
        farm = await _create_farm(db_session, "Original Name")
        await db_session.commit()

        resp = await client.put(
            f"/api/v1/farms/{farm.id}",
            json={"name": "Updated Name"},
            headers=_make_token(str(admin.id)),
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["name"] == "Updated Name"

    @pytest.mark.asyncio
    async def test_manager_can_update_assigned_farm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        manager = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        farm = await _create_farm(db_session)
        await _assign_manager(db_session, manager.id, farm.id)
        await db_session.commit()

        resp = await client.put(
            f"/api/v1/farms/{farm.id}",
            json={"description": "Updated by manager"},
            headers=_make_token(str(manager.id)),
        )
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_manager_cannot_update_unassigned_farm_403(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        manager = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        farm = await _create_farm(db_session)
        await db_session.commit()

        resp = await client.put(
            f"/api/v1/farms/{farm.id}",
            json={"name": "Hacked Name"},
            headers=_make_token(str(manager.id)),
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_farmer_cannot_update_farm_403(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        farm = await _create_farm(db_session)
        farmer = await _create_user(
            db_session, role=UserRole.FARMER, farm_id=farm.id
        )
        await db_session.commit()

        resp = await client.put(
            f"/api/v1/farms/{farm.id}",
            json={"name": "Hacked"},
            headers=_make_token(str(farmer.id)),
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_update_nonexistent_farm_404(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        admin = await _create_user(db_session, role=UserRole.ADMIN)
        await db_session.commit()

        fake_id = uuid.uuid4()
        resp = await client.put(
            f"/api/v1/farms/{fake_id}",
            json={"name": "Ghost"},
            headers=_make_token(str(admin.id)),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_update_with_invalid_data_422(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        admin = await _create_user(db_session, role=UserRole.ADMIN)
        farm = await _create_farm(db_session)
        await db_session.commit()

        # latitude out of range
        resp = await client.put(
            f"/api/v1/farms/{farm.id}",
            json={"latitude": 999},
            headers=_make_token(str(admin.id)),
        )
        assert resp.status_code == 422


# ── IDOR Prevention ─────────────────────────────────────────────────────

class TestIDOR:
    """Verify that changing farm_id in URL does not bypass authorization."""

    @pytest.mark.asyncio
    async def test_manager_idor_on_get(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Manager A tries to access Manager B's farm by manipulating the URL."""
        manager_a = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        manager_b = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        farm_a = await _create_farm(db_session, "Farm A")
        farm_b = await _create_farm(db_session, "Farm B")
        await _assign_manager(db_session, manager_a.id, farm_a.id)
        await _assign_manager(db_session, manager_b.id, farm_b.id)
        await db_session.commit()

        # Manager A tries to access Farm B
        resp = await client.get(
            f"/api/v1/farms/{farm_b.id}",
            headers=_make_token(str(manager_a.id)),
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_manager_idor_on_update(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        manager_a = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        manager_b = await _create_user(db_session, role=UserRole.FARM_MANAGER)
        farm_b = await _create_farm(db_session, "Farm B")
        await _assign_manager(db_session, manager_b.id, farm_b.id)
        await db_session.commit()

        resp = await client.put(
            f"/api/v1/farms/{farm_b.id}",
            json={"name": "Hijacked"},
            headers=_make_token(str(manager_a.id)),
        )
        assert resp.status_code == 403
