"""Attack category 3: image replacement.

Simulates an attacker swapping the original file for a completely different image. The output is a
byte-for-byte copy of another *registered* image. The original image ID and the replacement image ID are
both recorded on the experiment.
"""

from __future__ import annotations

import uuid

from app.offensive.base import AttackContext, AttackOutput, AttackPreconditionError, Operation, Params

CATEGORY = "replace"


class ReplaceParams(Params):
    replacement_image_id: uuid.UUID


def replace(ctx: AttackContext, p: ReplaceParams) -> AttackOutput:
    replacement = ctx.replacement
    if replacement is None:  # resolved by the service before the call
        raise AttackPreconditionError("Replacement image could not be loaded.")
    if replacement.image_id == ctx.source.image_id:
        raise AttackPreconditionError("The replacement image must be different from the original.")
    return AttackOutput(
        data=replacement.data,
        format=replacement.format,
        details={
            "reencoded": False,
            "replacement_image_id": replacement.image_id,
            "replacement_sha256": replacement.sha256,
            "replacement_format": replacement.format.name,
            "replacement_size": [replacement.width, replacement.height],
        },
    )


OPERATIONS = [
    Operation(CATEGORY, "replace", "Replace with another image",
              "Substitute the original with a different registered image.", ReplaceParams, replace, False),
]
