"""FastAPI dependencies. Runtime services are created once in ``create_app`` and kept on ``app.state``.

Role-based access control
-------------------------
Three roles separate the offensive and defensive sides of the system:

* ``attacker``  (red team)  — offensive laboratory: targets, attacks, its own experiments and outputs.
* ``defender``  (blue team) — registration, verification, reference checks and verification reports.
* ``admin``     (instructor) — everything.

Each role has its own bearer token (``IIS_ATTACKER_TOKEN``, ``IIS_DEFENDER_TOKEN``, ``IIS_API_TOKEN``). When no
token is configured the server runs in *local-lab mode*: every request gets the ``lab`` role, which may do
everything. The interface still separates the workspaces, but the server cannot tell the roles apart, and the
UI states this.
"""

from __future__ import annotations

import hmac
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.image_validation import DecodeLimits
from app.core.storage import StorageService
from app.defensive.signing import ReferenceSigner


class Role(StrEnum):
    ADMIN = "admin"
    ATTACKER = "attacker"
    DEFENDER = "defender"
    LAB = "lab"  # no authentication configured


FULL_ACCESS = {Role.ADMIN, Role.LAB}


@dataclass
class AppServices:
    settings: Settings
    session_factory: sessionmaker[Session]
    storage: StorageService
    signer: ReferenceSigner
    decode_limits: DecodeLimits


def get_services(request: Request) -> AppServices:
    return request.app.state.services


def get_db(services: Annotated[AppServices, Depends(get_services)]) -> Iterator[Session]:
    session = services.session_factory()
    try:
        yield session
    finally:
        session.close()


def identify_role(settings: Settings, authorization: str | None) -> Role | None:
    """Role for this request; ``None`` if authentication is enabled and no valid token was given."""
    if not settings.auth_enabled:
        return Role.LAB
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not supplied:
        return None
    match: Role | None = None
    for role, token in settings.role_tokens():
        # Compare against every token (no early exit) so timing does not reveal which role matched.
        if hmac.compare_digest(supplied.encode(), token.encode()):
            match = Role(role)
    return match


def current_role(
    services: Annotated[AppServices, Depends(get_services)],
    authorization: Annotated[str | None, Header()] = None,
) -> Role:
    role = identify_role(services.settings, authorization)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return role


def require_roles(*allowed: Role):
    """Dependency admitting the given roles plus admin and local-lab mode."""

    def check(role: Annotated[Role, Depends(current_role)]) -> Role:
        if role in FULL_ACCESS or role in allowed:
            return role
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This operation is not available to the {role.value} role.",
        )

    return Depends(check)


ServicesDep = Annotated[AppServices, Depends(get_services)]
DbDep = Annotated[Session, Depends(get_db)]
RoleDep = Annotated[Role, Depends(current_role)]

AnyRole = require_roles(Role.ATTACKER, Role.DEFENDER)
AttackerAccess = require_roles(Role.ATTACKER)
DefenderAccess = require_roles(Role.DEFENDER)
