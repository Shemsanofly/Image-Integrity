"""FastAPI dependencies. Runtime services are created once in ``create_app`` and kept on ``app.state``."""

from __future__ import annotations

import hmac
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.image_validation import DecodeLimits
from app.core.storage import StorageService
from app.defensive.signing import ReferenceSigner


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


def require_write_access(
    services: Annotated[AppServices, Depends(get_services)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Enforce the bearer token on mutating endpoints when ``IIS_API_TOKEN`` is configured."""
    if not services.settings.auth_enabled:
        return
    expected = services.settings.api_token.get_secret_value()  # type: ignore[union-attr]
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid bearer token is required for this operation.",
            headers={"WWW-Authenticate": "Bearer"},
        )


ServicesDep = Annotated[AppServices, Depends(get_services)]
DbDep = Annotated[Session, Depends(get_db)]
WriteAccess = Depends(require_write_access)
