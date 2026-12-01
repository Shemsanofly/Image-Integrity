from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class VerificationLinks(BaseModel):
    submission: str = Field(description="The submitted file as received (served via the API).")
    reference_content: str | None = Field(description="The registered reference original, if one was resolved.")
    difference_image: str | None = Field(description="PNG highlighting differing pixels, when available.")


class VerificationOut(BaseModel):
    id: str
    classification: str
    explanation: str
    signature_status: str
    submitted_filename: str
    submitted_sha256: str | None
    submitted_file_size: int | None
    reference_image_id: str | None
    processing_time_ms: float | None
    verified_at: datetime
    details: dict[str, Any] = Field(description="Evidence: hashes, reference, signature checks, comparisons.")
    links: VerificationLinks


class VerificationListOut(BaseModel):
    items: list[VerificationOut]
    total: int
    limit: int
    offset: int


class ReferenceVerificationOut(BaseModel):
    image_id: str
    trusted: bool
    signature_status: str
    reasons: list[str]
    signing_key_id: str | None
    trusted_key_id: str
    signed_record: dict[str, Any] | None
    stored_original_intact: bool | None = Field(
        description="Whether the stored copy of the original still matches its fingerprint (reported separately; "
        "it does not affect trust in the signed record)."
    )
    checked_at: datetime
