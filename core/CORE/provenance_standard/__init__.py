"""Единая модель происхождения и доказательств Arkaim.

Пакет вводит шесть независимых осей (происхождение, природа, доказательство,
состояние проверки, уверенность, допустимость) и общий валидатор, который
проверяет смысл утверждения, а не только наличие полей.

Ничего не удаляет, не скрывает и не переписывает: существующие записи
проецируются в общую форму только для проверки.
"""

from .adapters import (
    AUTHOR_INTENT_SOURCE,
    SIMILAR_SOURCE,
    MACHINE_DERIVED_CATEGORIES,
    aggregate_axes,
    from_card_claim,
    from_unified_claim,
    from_world_development_claim,
    from_world_model_record,
)
from .axes import (
    CORRESPONDENCE,
    SCALE_NOTES,
    AdmissibilityAxis,
    AxesView,
    Correspondence,
    NatureAxis,
    OriginAxis,
    StandardClaim,
    VerificationAxis,
    has_supporting_evidence,
    missing_supporting_evidence,
)
from .source_ref import (
    FILE_COLLECTIONS,
    ResolvedSource,
    SourceCatalog,
    SourceRefStatus,
    resolve_many,
    resolve_source_ref,
)
from .subject_match import SubjectMatch, match_subject, normalize_name
from .validator import (
    ValidationIssue,
    ValidationReport,
    aggregate,
    validate_claim,
    validate_collection,
)

__all__ = [
    "AUTHOR_INTENT_SOURCE",
    "AdmissibilityAxis",
    "AxesView",
    "CORRESPONDENCE",
    "Correspondence",
    "FILE_COLLECTIONS",
    "MACHINE_DERIVED_CATEGORIES",
    "NatureAxis",
    "OriginAxis",
    "ResolvedSource",
    "SCALE_NOTES",
    "SIMILAR_SOURCE",
    "SourceCatalog",
    "SourceRefStatus",
    "StandardClaim",
    "SubjectMatch",
    "ValidationIssue",
    "ValidationReport",
    "VerificationAxis",
    "aggregate",
    "aggregate_axes",
    "from_card_claim",
    "from_unified_claim",
    "from_world_development_claim",
    "from_world_model_record",
    "match_subject",
    "normalize_name",
    "resolve_many",
    "resolve_source_ref",
    "validate_claim",
    "validate_collection",
]
