"""Единая модель происхождения и доказательств Arkaim.

Пакет вводит шесть независимых осей (происхождение, природа, доказательство,
состояние проверки, уверенность, допустимость) и общий валидатор, который
проверяет смысл утверждения, а не только наличие полей.

Ничего не удаляет, не скрывает и не переписывает: существующие записи
проецируются в общую форму только для проверки.
"""

from .adapters import (
    from_unified_claim,
    from_world_development_claim,
    from_world_model_record,
)
from .axes import (
    CORRESPONDENCE,
    SCALE_NOTES,
    AdmissibilityAxis,
    Correspondence,
    NatureAxis,
    OriginAxis,
    StandardClaim,
    VerificationAxis,
)
from .validator import (
    ValidationIssue,
    ValidationReport,
    aggregate,
    validate_claim,
    validate_collection,
)

__all__ = [
    "AdmissibilityAxis",
    "CORRESPONDENCE",
    "Correspondence",
    "NatureAxis",
    "OriginAxis",
    "SCALE_NOTES",
    "StandardClaim",
    "ValidationIssue",
    "ValidationReport",
    "VerificationAxis",
    "aggregate",
    "from_unified_claim",
    "from_world_development_claim",
    "from_world_model_record",
    "validate_claim",
    "validate_collection",
]
