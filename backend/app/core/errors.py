"""Domain errors mapped to HTTP responses by ``app.main``.

Messages in these exceptions are shown to API clients, so they must never contain filesystem paths,
stack traces, key material or other internal details.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status_code: int = 400
    code: str = "bad_request"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class UploadTooLargeError(AppError):
    status_code = 413
    code = "upload_too_large"


class UnsupportedFormatError(AppError):
    status_code = 415
    code = "unsupported_format"


class InvalidImageError(AppError):
    status_code = 422
    code = "invalid_image"


class DuplicateImageError(AppError):
    status_code = 409
    code = "duplicate_image"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class StorageError(AppError):
    status_code = 500
    code = "storage_error"


class SigningKeyError(AppError):
    status_code = 500
    code = "signing_key_error"
