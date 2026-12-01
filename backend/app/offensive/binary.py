"""Attack category 6: controlled binary modification.

These operations act on an in-memory copy of a registered original's bytes. They never receive a
filesystem path, so they cannot touch system files or the original itself. Their output may no longer
decode; the service then records it as a CORRUPTED_OUTPUT sample.
"""

from __future__ import annotations

import random
import secrets
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.offensive.base import AttackContext, AttackOutput, AttackPreconditionError, Operation, Params

CATEGORY = "binary"

Seed = Annotated[int | None, Field(ge=0, lt=2**63, description="Omit to generate one (it is recorded).")]


class ModifyByteParams(Params):
    offset: Annotated[int, Field(ge=0, description="Zero-based byte offset.")]
    mode: Literal["xor", "set"] = "xor"
    value: Annotated[int, Field(ge=0, le=255, description="XOR mask or new byte value.")] = 0x01

    @model_validator(mode="after")
    def _xor_nonzero(self) -> ModifyByteParams:
        if self.mode == "xor" and self.value == 0:
            raise ValueError("an XOR mask of 0 would not change the byte")
        return self


def modify_byte(ctx: AttackContext, p: ModifyByteParams) -> AttackOutput:
    data = bytearray(ctx.source.data)
    if p.offset >= len(data):
        raise AttackPreconditionError(f"Offset {p.offset} is beyond the end of the {len(data)}-byte file.")
    old = data[p.offset]
    data[p.offset] = old ^ p.value if p.mode == "xor" else p.value
    details = {"reencoded": False, "offset": p.offset, "old_value": old, "new_value": data[p.offset]}
    if old == data[p.offset]:
        details["note"] = "The byte already had this value; the file is unchanged."
    return AttackOutput(data=bytes(data), format=ctx.source.format, details=details)


class TruncateParams(Params):
    keep_bytes: Annotated[int | None, Field(ge=1)] = None
    keep_fraction: Annotated[float | None, Field(gt=0.0, lt=1.0)] = None

    @model_validator(mode="after")
    def _exactly_one(self) -> TruncateParams:
        if (self.keep_bytes is None) == (self.keep_fraction is None):
            raise ValueError("give exactly one of keep_bytes or keep_fraction")
        return self


def truncate(ctx: AttackContext, p: TruncateParams) -> AttackOutput:
    size = len(ctx.source.data)
    keep = p.keep_bytes if p.keep_bytes is not None else max(1, int(size * (p.keep_fraction or 0)))
    if keep >= size:
        raise AttackPreconditionError(f"keep_bytes ({keep}) must be smaller than the file size ({size}).")
    return AttackOutput(
        data=ctx.source.data[:keep],
        format=ctx.source.format,
        details={"reencoded": False, "original_size": size, "kept_bytes": keep, "removed_bytes": size - keep},
    )


class CorruptParams(Params):
    byte_count: Annotated[int, Field(ge=1, le=100_000)] = 16
    start_fraction: Annotated[float, Field(ge=0.0, lt=1.0)] = 0.1
    end_fraction: Annotated[float, Field(gt=0.0, le=1.0)] = 0.9
    seed: Seed = None

    @model_validator(mode="after")
    def _ordered(self) -> CorruptParams:
        if self.end_fraction <= self.start_fraction:
            raise ValueError("end_fraction must be greater than start_fraction")
        return self


def corrupt(ctx: AttackContext, p: CorruptParams) -> AttackOutput:
    seed = p.seed if p.seed is not None else secrets.randbits(62)
    rng = random.Random(seed)
    data = bytearray(ctx.source.data)
    start, end = int(len(data) * p.start_fraction), int(len(data) * p.end_fraction)
    if end - start < p.byte_count:
        raise AttackPreconditionError(
            f"The selected region has {end - start} bytes, fewer than byte_count ({p.byte_count})."
        )
    positions = sorted(rng.sample(range(start, end), p.byte_count))
    for pos in positions:
        data[pos] = (data[pos] + rng.randint(1, 255)) % 256  # always a different value
    return AttackOutput(
        data=bytes(data),
        format=ctx.source.format,
        details={
            "reencoded": False,
            "seed": seed,
            "region": [start, end],
            "bytes_changed": len(positions),
            "first_positions": positions[:20],
        },
        effective_parameters={**p.model_dump(), "seed": seed},
    )


OPERATIONS = [
    Operation(CATEGORY, "modify_byte", "Modify a selected byte",
              "XOR or overwrite a single byte at an offset.", ModifyByteParams, modify_byte, False),
    Operation(CATEGORY, "truncate", "Truncate copy",
              "Cut the file short (by bytes or fraction).", TruncateParams, truncate, False),
    Operation(CATEGORY, "corrupt", "Controlled corruption",
              "Overwrite N randomly chosen bytes inside a region (seeded).", CorruptParams, corrupt, False),
]
