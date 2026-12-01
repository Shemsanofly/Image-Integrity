"""Attack experiment orchestration (offensive module).

Flow for one experiment:
 1. Validate the operation name and its parameters (invalid input -> HTTP 422, nothing recorded).
 2. Load the registered original **into memory** and confirm it still matches its registered SHA-256.
    A mismatch means the trusted store itself was altered; the experiment is recorded as FAILED and an
    ORIGINAL_INTEGRITY_FAILURE audit event is written.
 3. Run the operation on the in-memory copy. ``AttackPreconditionError`` -> recorded as FAILED.
 4. Check the output with the isolated decoder: decodes -> SUCCESS, does not decode -> CORRUPTED_OUTPUT.
 5. Store the output in storage/versions (new random name, exclusive create) and record the experiment,
    the version and an audit event in one transaction. The original is never opened for writing.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError, StorageError
from app.core.hashing import digests_equal, sha256_bytes
from app.core.image_validation import SUPPORTED_FORMATS, DecodeLimits, decode_isolated
from app.core.storage import StorageArea, StorageService, StoredFile
from app.models import AttackExperiment, ExecutionStatus, Image, ImageVersion
from app.offensive import CATEGORIES, get_operation
from app.offensive.base import AttackContext, AttackOutput, AttackPreconditionError, Operation, SourceImage
from app.offensive.exiftool import find_exiftool
from app.services.audit import record_event

logger = logging.getLogger(__name__)


class InvalidAttackRequestError(AppError):
    status_code = 422
    code = "invalid_attack_parameters"


class AuditEventType:
    ATTACK_EXECUTED = "ATTACK_EXECUTED"
    ATTACK_FAILED = "ATTACK_FAILED"
    ORIGINAL_INTEGRITY_FAILURE = "ORIGINAL_INTEGRITY_FAILURE"


@dataclass(frozen=True)
class AttackSettings:
    max_pixels: int
    max_output_bytes: int
    decode_limits: DecodeLimits


def _validation_errors(exc: ValidationError) -> list[dict[str, Any]]:
    return [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]


class AttackService:
    def __init__(self, *, session: Session, storage: StorageService, settings: AttackSettings) -> None:
        self.session = session
        self.storage = storage
        self.settings = settings

    # -- request validation ---------------------------------------------------------------------------------
    def resolve(self, category: str, operation: str, parameters: dict[str, Any]) -> tuple[Operation, Any]:
        if category not in CATEGORIES:
            raise InvalidAttackRequestError(f"Unknown attack category '{category}'.")
        op = get_operation(category, operation)
        if op is None:
            raise InvalidAttackRequestError(
                f"Unknown operation '{operation}' for category '{category}'.",
                details={"category": category},
            )
        try:
            params = op.params_model.model_validate(parameters)
        except ValidationError as exc:
            raise InvalidAttackRequestError(
                "Invalid parameters for this operation.", details={"errors": _validation_errors(exc)}
            ) from exc
        return op, params

    # -- execution -------------------------------------------------------------------------------------------
    def run(self, category: str, image_id: uuid.UUID, operation: str, parameters: dict[str, Any]) -> AttackExperiment:
        op, params = self.resolve(category, operation, parameters)
        image = self._get_image(str(image_id))
        replacement_row: Image | None = None
        if category == "replace":
            replacement_row = self._get_image(str(params.replacement_image_id), what="Replacement image")

        experiment = AttackExperiment(
            id=str(uuid.uuid4()),
            original_image_id=image.id,
            replacement_image_id=replacement_row.id if replacement_row else None,
            attack_type=category,
            operation=operation,
            parameters=params.model_dump(mode="json"),
            original_sha256=image.sha256,
            result_details={},
        )

        started = time.perf_counter()
        stored: StoredFile | None = None
        try:
            source = self._load_verified(image, experiment)
            if source is None:
                return self._finish_failed(
                    experiment,
                    "The registered original on disk no longer matches its registered SHA-256; refusing to run.",
                    started,
                )
            replacement = self._load_verified(replacement_row, experiment) if replacement_row else None
            if replacement_row is not None and replacement is None:
                return self._finish_failed(
                    experiment, "The replacement image on disk no longer matches its registered SHA-256.", started
                )

            ctx = AttackContext(
                source=source,
                replacement=replacement,
                max_pixels=self.settings.max_pixels,
                tmp_dir=self.storage.root / StorageArea.TMP.value,
                exiftool_path=find_exiftool(),
            )
            try:
                output = op.func(ctx, params)
            except AttackPreconditionError as exc:
                return self._finish_failed(experiment, exc.message, started)
            except Exception:  # noqa: BLE001 - unexpected engine errors are recorded, not leaked
                logger.exception("Attack %s/%s failed unexpectedly", category, operation)
                return self._finish_failed(experiment, "Unexpected error while executing the attack.", started)

            if len(output.data) > self.settings.max_output_bytes:
                return self._finish_failed(
                    experiment,
                    f"Output would be {len(output.data)} bytes, above the {self.settings.max_output_bytes}-byte limit.",
                    started,
                )
            if output.effective_parameters is not None:
                experiment.parameters = op.params_model.model_validate(output.effective_parameters).model_dump(
                    mode="json"
                )

            stored = self.storage.store_bytes(output.data, StorageArea.VERSIONS, output.format.extension)
            decode = decode_isolated(stored.absolute_path, self.settings.decode_limits)
            self._record_success(experiment, image, output, stored, decode, op, started)
            self.session.commit()
            logger.info("Experiment %s %s/%s -> %s", experiment.id, category, operation, experiment.execution_status)
            return experiment
        except BaseException:
            self.session.rollback()
            if stored is not None:
                self.storage.delete(stored)
            raise

    # -- helpers ---------------------------------------------------------------------------------------------
    def _get_image(self, image_id: str, what: str = "Image") -> Image:
        row = self.session.get(Image, image_id)
        if row is None:
            raise NotFoundError(f"{what} not found.", details={"image_id": image_id})
        return row

    def _load_verified(self, image: Image, experiment: AttackExperiment) -> SourceImage | None:
        path: Path = self.storage.resolve(image.file_path)
        try:
            data = path.read_bytes()
        except FileNotFoundError as exc:
            raise StorageError("A registered original is missing from storage.") from exc
        actual = sha256_bytes(data)
        if not digests_equal(actual, image.sha256):
            record_event(
                self.session,
                AuditEventType.ORIGINAL_INTEGRITY_FAILURE,
                f"Stored file of registered image {image.id} does not match its registered SHA-256.",
                entity_id=image.id,
                details={"registered_sha256": image.sha256, "actual_sha256": actual, "experiment_id": experiment.id},
            )
            return None
        return SourceImage(
            image_id=image.id,
            data=data,
            format=SUPPORTED_FORMATS[image.image_format],
            width=image.width,
            height=image.height,
            sha256=image.sha256,
        )

    def _finish_failed(self, experiment: AttackExperiment, message: str, started: float) -> AttackExperiment:
        experiment.execution_status = ExecutionStatus.FAILED.value
        experiment.error_message = message
        experiment.modified_sha256 = None
        experiment.result_details = {"duration_ms": round((time.perf_counter() - started) * 1000, 2)}
        self.session.add(experiment)
        record_event(
            self.session,
            AuditEventType.ATTACK_FAILED,
            f"{experiment.attack_type}/{experiment.operation} on image {experiment.original_image_id} failed: {message}",
            entity_id=experiment.id,
        )
        self.session.commit()
        return experiment

    def _record_success(
        self,
        experiment: AttackExperiment,
        image: Image,
        output: AttackOutput,
        stored: StoredFile,
        decode: dict[str, Any],
        op: Operation,
        started: float,
    ) -> ImageVersion:
        modified_sha256 = sha256_bytes(output.data)
        decodable = bool(decode.get("ok")) and decode.get("format") == output.format.name
        experiment.modified_sha256 = modified_sha256
        experiment.execution_status = (
            ExecutionStatus.SUCCESS.value if decodable else ExecutionStatus.CORRUPTED_OUTPUT.value
        )
        details: dict[str, Any] = {
            **output.details,
            "reencodes_pixels": op.reencodes_pixels,
            "hash_changed": not digests_equal(modified_sha256, image.sha256),
            "output_container": output.format.name,
            "output_size_bytes": len(output.data),
            "original_size_bytes": image.file_size,
            "output_decodable": decodable,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        }
        if decodable:
            details["output_dimensions"] = [decode.get("width"), decode.get("height")]
        else:
            details["decode_failure"] = decode.get("error", "format_mismatch")
        if not details["hash_changed"]:
            details["identical_to_original"] = True
        experiment.result_details = details

        version = ImageVersion(
            original_image_id=image.id,
            experiment_id=experiment.id,
            filename=stored.stored_filename,
            file_path=stored.relative_path,
            sha256=modified_sha256,
            file_size=len(output.data),
            image_format=output.format.name if decodable else None,
            is_decodable=decodable,
        )
        self.session.add_all([experiment, version])
        record_event(
            self.session,
            AuditEventType.ATTACK_EXECUTED,
            f"{experiment.attack_type}/{experiment.operation} on image {image.id}: {experiment.execution_status}",
            entity_id=experiment.id,
            details={"original_sha256": image.sha256, "modified_sha256": modified_sha256},
        )
        return version
