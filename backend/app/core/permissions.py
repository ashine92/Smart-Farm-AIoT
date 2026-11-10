"""
Role-Based Access Control (RBAC) – permission mapping and FastAPI dependencies.

Architecture:
    Authentication (get_current_user)
        ↓
    Current User → Role
        ↓
    ROLE_PERMISSIONS mapping
        ↓
    require_permission(permission) dependency
        ↓
    Business Service

The role is always read from the **database** (via get_current_user),
never from a stale JWT claim, so role changes take effect immediately.
"""

from __future__ import annotations

from typing import Set

from fastapi import Depends

from app.core.exceptions import ForbiddenException
from app.models.enums import UserRole

# ── Permission matrix ────────────────────────────────────────────────────
# Permissions are checked by ``require_permission()``.
# Farm-scoped permissions also require passing ``require_farm_access()``.
#
# device.control is separated from device.manage because controlling
# (changing state) of a physical device is a distinct action from
# managing device metadata (CRUD).

ROLE_PERMISSIONS: dict[UserRole, Set[str]] = {
    UserRole.ADMIN: {
        # System administration
        "user.manage",
        # Farm operations (no scope limit for admin)
        "farm.view",
        "farm.manage",
        "farm.create",
        "farm.delete",
        # Device
        "device.view",
        "device.manage",
        "device.control",
        # Telemetry & monitoring
        "telemetry.view",
        "telemetry.create",
        "alarm.view",
        "alarm.manage",
        "recommendation.view",
        "irrigation.view",
        "farm_log.view",
        "farm_log.create",
        # Knowledge Base — ADMIN can manage/delete but NOT review/approve content
        "kb.view",
        "kb.create",
        "kb.update",
        # "kb.approve" — intentionally excluded: only AGRICULTURAL_EXPERT
        "kb.delete",
        "ai.assistant.use",
        "ai.web_search.use",
        # MCP Administration
        "mcp.manage",
        "mcp.audit",
        # VietGAP Annex C forms (TCVN 11892-1:2026)
        "vietgap.view",
        "vietgap.create",
        "vietgap.manage",
        "vietgap.export",
    },
    UserRole.FARM_MANAGER: {
        # Farm operations (scoped to assigned farms)
        "farm.view",
        "farm.manage",
        "farm.create",
        "farm.delete",
        # Device
        "device.view",
        "device.manage",
        "device.control",
        # Telemetry & monitoring
        "telemetry.view",
        "telemetry.create",
        "alarm.view",
        "alarm.manage",
        "recommendation.view",
        "irrigation.view",
        "farm_log.view",
        "farm_log.create",
        "kb.view",
        "ai.assistant.use",
        "ai.web_search.use",
        # VietGAP Annex C forms
        "vietgap.view",
        "vietgap.create",
        "vietgap.manage",
        "vietgap.export",
    },
    UserRole.FARMER: {
        # Farm operations (scoped to own farm via farm_id)
        "farm.view",
        # Device
        "device.view",
        "device.control",
        # Telemetry & monitoring
        "telemetry.view",
        "telemetry.create",
        "alarm.view",
        "recommendation.view",
        "irrigation.view",
        "farm_log.view",
        "farm_log.create",
        "kb.view",
        "ai.assistant.use",
        "ai.web_search.use",
        # VietGAP Annex C forms
        "vietgap.view",
        "vietgap.create",
        "vietgap.export",
    },
    UserRole.AGRICULTURAL_EXPERT: {
        # Knowledge Base management — Expert is the ONLY role that can
        # review document content and make approval decisions.
        "kb.view",
        "kb.create",
        "kb.update",
        "kb.approve",
        "kb.review_content",  # view original + normalized markdown for review
        "kb.delete",
        "recommendation.view",
        "irrigation.view",
        "ai.assistant.use",
        "ai.web_search.use",
        # VietGAP Annex C forms
        "vietgap.view",
        "vietgap.create",
        "vietgap.export",
    },
    UserRole.VIEWER: {
        "farm.view",
        "device.view",
        "telemetry.view",
        "alarm.view",
        "recommendation.view",
        "irrigation.view",
        "farm_log.view",
        "kb.view",
        "ai.assistant.use",
        "vietgap.view",
        "vietgap.export",
    },
}


def has_permission(role: Any, permission: str) -> bool:
    """Check whether a role has a specific permission."""
    if isinstance(role, str):
        try:
            role = UserRole(role.upper())
        except Exception:
            return False
    return permission in ROLE_PERMISSIONS.get(role, set())


def require_permission(permission: str):
    """
    FastAPI dependency factory that enforces a permission check.

    Usage::

        @router.get("/users", dependencies=[Depends(require_permission("user.manage"))])
        async def list_users(...): ...

    Or as a parameter dependency::

        async def list_users(
            current_user: User = Depends(require_permission("user.manage")),
        ): ...

    Authentication is handled by ``get_current_user`` — this dependency
    only adds the authorization layer on top.
    """
    from app.core.dependencies import get_current_user
    from app.models.user import User

    async def _check_permission(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if not has_permission(current_user.role, permission):
            raise ForbiddenException(
                f"Permission '{permission}' is required"
            )
        return current_user

    return _check_permission
