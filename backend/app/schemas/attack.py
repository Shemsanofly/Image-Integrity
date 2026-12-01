from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AttackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_id: uuid.UUID = Field(description="Registered image to attack (a copy is modified, never the original).")
    operation: str = Field(description="Operation name within the category; see GET /api/attacks.")
    parameters: dict[str, Any] = Field(default_factory=dict, description="Operation parameters.")


class OperationOut(BaseModel):
    name: str
    title: str
    description: str
    reencodes_pixels: bool
    parameters_schema: dict[str, Any]


class CategoryOut(BaseModel):
    category: str
    title: str
    endpoint: str
    operations: list[OperationOut]


class AttackCatalogOut(BaseModel):
    categories: list[CategoryOut]
    exiftool_available: bool
    notes: list[str]


class ExperimentOutputOut(BaseModel):
    version_id: str
    sha256: str
    file_size: int
    image_format: str | None
    is_decodable: bool
    download_url: str = Field(description="Location of the output file (served via the API).")


class ExperimentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    original_image_id: str
    replacement_image_id: str | None
    attack_type: str
    operation: str
    parameters: dict[str, Any]
    original_sha256: str
    modified_sha256: str | None
    hash_changed: bool | None
    execution_status: str
    error_message: str | None
    result_details: dict[str, Any]
    created_at: datetime
    output: ExperimentOutputOut | None


class ExperimentListOut(BaseModel):
    items: list[ExperimentOut]
    total: int
    limit: int
    offset: int
