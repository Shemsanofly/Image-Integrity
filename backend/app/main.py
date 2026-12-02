"""Application factory.

Run locally with::

    uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from sqlalchemy import select
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import attacks, images, integrity, reports, system
from app.api.deps import AppServices
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.image_validation import DecodeLimits, decode_isolated
from app.core.middleware import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.core.storage import StorageService
from app.database.session import create_session_factory, create_sqlite_engine, init_database
from app.defensive.signing import ReferenceSigner
from app.models import Image

logger = logging.getLogger("app")

MULTIPART_OVERHEAD_BYTES = 1024 * 1024


def _error(status_code: int, code: str, message: str, details: dict | None = None, headers=None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": jsonable_encoder(details or {})}},
        headers=headers,
    )


def build_services(settings: Settings) -> AppServices:
    storage = StorageService(settings.storage_dir)
    storage.initialise()

    engine = create_sqlite_engine(settings.database_path)
    init_database(engine)

    passphrase = settings.signing_key_passphrase.get_secret_value() if settings.signing_key_passphrase else None
    signer = ReferenceSigner.load_or_create(
        settings.signing_key_path,
        passphrase=passphrase,
        auto_generate=settings.auto_generate_signing_key,
        public_key_path=settings.signing_public_key_path,
    )
    services = AppServices(
        settings=settings,
        session_factory=create_session_factory(engine),
        storage=storage,
        signer=signer,
        decode_limits=DecodeLimits(
            max_pixels=settings.max_image_pixels,
            timeout_seconds=settings.decode_timeout_seconds,
            memory_limit_mb=settings.decode_memory_limit_mb,
            cpu_limit_seconds=settings.decode_cpu_limit_seconds,
        ),
    )
    backfill_perceptual_hashes(services)
    return services


def backfill_perceptual_hashes(services: AppServices) -> int:
    """Compute missing perceptual hashes (images registered before schema v3), using the isolated decoder."""
    filled = 0
    with services.session_factory() as db:
        for image in db.scalars(select(Image).where(Image.perceptual_hash.is_(None))).all():
            try:
                result = decode_isolated(services.storage.resolve(image.file_path), services.decode_limits)
            except AppError:
                continue
            if result.get("ok") and result.get("perceptual_hash"):
                image.perceptual_hash = result["perceptual_hash"]
                filled += 1
        db.commit()
    if filled:
        logger.info("Backfilled perceptual hashes for %d registered image(s).", filled)
    return filled


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    services = build_services(settings)
    if not settings.auth_enabled:
        logger.warning(
            "No role tokens set (IIS_API_TOKEN, IIS_ATTACKER_TOKEN, IIS_DEFENDER_TOKEN): local-lab mode, "
            "attacker and defender roles are NOT enforced by the server."
        )

    app = FastAPI(
        title="Image Integrity API",
        version="0.4.0",
        description=(
            "Offensive simulation and defensive verification of image integrity. "
            "Integrity here means byte-for-byte identity with a registered, signed reference. "
            "This is not a malware scanner: AUTHENTIC does not mean safe."
        ),
    )
    app.state.services = services

    # Starlette runs the last-added middleware first: CORS -> security headers -> body size limit -> app,
    # so that even a 413 produced by the size limit carries CORS and security headers.
    app.add_middleware(BodySizeLimitMiddleware, max_body_bytes=settings.max_upload_bytes + MULTIPART_OVERHEAD_BYTES)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("%s: %s", exc.code, exc.message, exc_info=exc)
        return _error(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed", 413: "upload_too_large"}.get(exc.status_code, "http_error")
        return _error(exc.status_code, code, str(exc.detail), headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
        return _error(422, "validation_error", "Request validation failed.", {"errors": errors})

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error", exc_info=exc)
        return _error(500, "internal_error", "An internal error occurred.")

    app.include_router(system.router)
    app.include_router(images.router)
    app.include_router(attacks.router)
    app.include_router(integrity.router)
    app.include_router(reports.router)
    return app
