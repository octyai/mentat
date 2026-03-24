from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Request

from mentat.api.singletons import (
    _RBAC_ROLES,
    _rbac_current_principal,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])


@router.get("/api/auth/me")
def auth_me(request: Request) -> dict[str, Any]:
    """Current principal (user_id, display_name, roles, permissions). Wire-ready for Settings.

    When no real auth is configured, uses MENTAT_RBAC_DEFAULT_USER and MENTAT_RBAC_DEFAULT_ROLES.
    Optional headers: X-User-Id, X-Roles (comma-separated) for gateway or test overrides.
    """
    return _rbac_current_principal(request)


@router.get("/api/roles")
def list_roles() -> dict[str, Any]:
    """List role definitions (id, name, description). Wire-ready for Settings role picker."""
    return {"roles": _RBAC_ROLES}


@router.get("/api/ml/auth/me")
def ml_auth_me(request: Request) -> dict[str, Any]:
    """Alias for GET /api/auth/me so Crank Control Settings can use base path /api/ml."""
    return auth_me(request)


@router.get("/api/ml/roles")
def ml_list_roles() -> dict[str, Any]:
    """Alias for GET /api/roles so Crank Control Settings can use base path /api/ml."""
    return list_roles()
