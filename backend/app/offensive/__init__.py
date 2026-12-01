"""Offensive module: controlled image-tampering simulation.

Operations are pure functions over in-memory bytes (see ``base.py``). The catalogue below is the single
source of truth for the API (``GET /api/attacks``) and for request validation.
"""

from __future__ import annotations

from app.offensive import binary, compression, geometric, metadata, pixel, replacement
from app.offensive.base import Operation

CATEGORIES: dict[str, str] = {
    pixel.CATEGORY: "Pixel manipulation",
    geometric.CATEGORY: "Geometric transformations",
    replacement.CATEGORY: "Image replacement",
    metadata.CATEGORY: "Metadata manipulation",
    compression.CATEGORY: "Compression and format manipulation",
    binary.CATEGORY: "Controlled binary modification",
}

OPERATIONS: dict[tuple[str, str], Operation] = {
    (op.category, op.name): op
    for module in (pixel, geometric, replacement, metadata, compression, binary)
    for op in module.OPERATIONS
}


def get_operation(category: str, name: str) -> Operation | None:
    return OPERATIONS.get((category, name))
