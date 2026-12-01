"""SQLAlchemy ORM models.

The complete schema (all six tables from the design) is defined from Milestone 1 so that the ER design is
fixed early. Tables populated by later milestones (``image_versions``, ``attack_experiments``,
``verification_records``) are created empty until the corresponding engine is implemented.
"""

from app.models.audit import AuditLog
from app.models.experiment import AttackExperiment, ExecutionStatus
from app.models.image import Image, ImageVersion, TrustedReference
from app.models.verification import Classification, SignatureStatus, VerificationRecord

__all__ = [
    "AttackExperiment",
    "AuditLog",
    "Classification",
    "ExecutionStatus",
    "Image",
    "ImageVersion",
    "SignatureStatus",
    "TrustedReference",
    "VerificationRecord",
]
