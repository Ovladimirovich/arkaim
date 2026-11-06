"""Строгая валидация ID-ссылок в correction-записях (M7).

Оставляет существующую архитектуру Knowledge Core нетронутой:
  - claims → NarrativeEngine CanonClaim (registry.get_claims_by_entity / CanonClaim.make_id)
  - reasoning → ReasoningRepository.get()
  - evidence → EvidenceLookup protocol (DeterministicReasoner)
  - temporal → claim_temporal_linker.get_links_for_claim()

Задачи модуля:
  1. Формат всех ID (непустые, min_length, без пробелов).
  2. Принадлежность ссылок контексту коррекции (subject_id совпадает).
  3. Существование связанных reasoning / claims (опциональная проверка).
  4. Понятные сообщения об ошибках.

Модуль не подменяет backend-валидацию — это первая линия защиты перед
сохранением; окончательная проверка происходит на уровне схемы
Pydantic (CorrectionRecord) и репозитория.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from schemas.correction import CorrectionRecord, CorrectionStatus


# ── Протоколы для внешнего world-lookup (не фиксируем конкретные реализации) ──

class ClaimLookup(Protocol):
    """Протокол: проверить, существует ли claim с данным ID. None → пропуск проверки."""
    def exists(self, claim_id: str) -> bool: ...

class ReasoningLookup(Protocol):
    """Протокол: проверить, существует ли reasoning с данным ID. None → пропуск проверки."""
    def exists(self, reasoning_id: str) -> bool: ...

class EvidenceLookup(Protocol):
    """Протокол: проверить, существует ли evidence с данным ID. None → пропуск проверки."""
    def exists(self, evidence_id: str) -> bool: ...


# ── Формат ID ─────────────────────────────────────────────────────────────────

# Значения, которые не являются корректными ссылками
_INVALID_ID_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*$"),          # пусто / только пробелы
    re.compile(r"^[0-9a-fA-F]{64}$"),  # SHA-256 hash — не ID (это fingerprint)
]

# Максимальная длина ID (опытный предел для всех существующих систем)
_MAX_ID_LENGTH = 200

# Разрешённые символы: латиница, цифры, _, -, ., /
_ALLOWED_ID_RE = re.compile(r"^[A-Za-z0-9_.\-/]+$")


class IdFormatError(ValueError):
    """ID не соответствует формату или содержит недопустимые символы."""

    def __init__(self, field_name: str, value: str, reason: str):
        self.field_name = field_name
        self.value = value
        self.reason = reason
        super().__init__(f"{field_name}: {reason} (value={value!r})")


def _validate_single_id(field_name: str, value: str) -> None:
    """Проверить один ID на формат. Бросает IdFormatError при ошибке."""
    if not value:
        raise IdFormatError(field_name, value, "пустой ID")
    if len(value) > _MAX_ID_LENGTH:
        raise IdFormatError(
            field_name, value,
            f"слишком длинный ID ({len(value)} > {_MAX_ID_LENGTH} символов)",
        )
    stripped = value.strip()
    if stripped != value:
        raise IdFormatError(field_name, value, "лишние пробелы в начале или конце")
    for pattern in _INVALID_ID_PATTERNS:
        if pattern.match(stripped):
            raise IdFormatError(field_name, value, "недопустимое значение")
    if not _ALLOWED_ID_RE.match(stripped):
        raise IdFormatError(
            field_name, value,
            "допустимые символы: латиница, цифры, _, -, ., /",
        )


def _validate_id_list(field_name: str, ids: list[str]) -> None:
    """Проверить список ID (каждый элемент)."""
    for i, item in enumerate(ids):
        if not isinstance(item, str):
            raise IdFormatError(field_name, str(item), "ID должен быть строкой")
        _validate_single_id(f"{field_name}[{i}]", item)


# ── Результат валидации ────────────────────────────────────────────────────────

@dataclass
class ValidationResult:
    """Результат валидации: список проблем или пустой список (всё ок)."""
    errors: list[IdFormatError]

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


# ── Валидатор коррекции ───────────────────────────────────────────────────────

class CorrectionIdValidator:
    """
    Строгий валидатор ID-ссылок в CorrectionRecord.

    Параметры (опциональные lookup-функции):
      claim_lookup:   существует ли claim с данным ID (проверка superseded/replacement)
      reasoning_lookup: существует ли reasoning с данным ID
      evidence_lookup:  существует ли evidence с данным ID
      subject_exists:  существует ли subject (сущность) с данным ID
    """

    def __init__(
        self,
        claim_lookup: ClaimLookup | None = None,
        reasoning_lookup: ReasoningLookup | None = None,
        evidence_lookup: EvidenceLookup | None = None,
        subject_exists: Callable[[str], bool] | None = None,
    ):
        self._claim_lookup = claim_lookup
        self._reasoning_lookup = reasoning_lookup
        self._evidence_lookup = evidence_lookup
        self._subject_exists = subject_exists

    # ── Публичные методы ──────────────────────────────────────────────────────

    def validate(self, record: CorrectionRecord) -> ValidationResult:
        """Полная валидация: формат + принадлежность + существование ссылок."""
        errors: list[IdFormatError] = []
        errors.extend(self._validate_format(record))
        if not any(e.__class__ is IdFormatError and "пустой" in e.reason for e in errors):
            # Только при отсутствии критических ошибок формата — проверяем существование
            errors.extend(self._validate_ownership(record))
            errors.extend(self._validate_references(record))
        return ValidationResult(errors=errors)

    def validate_create(self, record: CorrectionRecord) -> ValidationResult:
        """Валидация перед созданием нового PENDING-предложения."""
        errors: list[IdFormatError] = []
        errors.extend(self._validate_format(record))
        if record.status is not CorrectionStatus.PENDING:
            errors.append(IdFormatError("status", record.status.value, "новое предложение должно быть PENDING"))
        errors.extend(self._validate_ownership(record))
        errors.extend(self._validate_references(record))
        return ValidationResult(errors=errors)

    def validate_patch(
        self,
        record: CorrectionRecord,
        *,
        superseded_claim_ids: list[str] | None = None,
        evidence_ids: list[str] | None = None,
        temporal_reference_ids: list[str] | None = None,
        affected_reasoning_ids: list[str] | None = None,
    ) -> ValidationResult:
        """Валидация перед PATCH (обновлением PENDING-предложения)."""
        errors: list[IdFormatError] = []

        # Валидируем формат переданных списков (безопасно — бросаем в errors)
        if superseded_claim_ids is not None:
            _validate_id_list_safe(errors, "superseded_claim_ids", superseded_claim_ids)
        if evidence_ids is not None:
            _validate_id_list_safe(errors, "evidence_ids", evidence_ids)
        if temporal_reference_ids is not None:
            _validate_id_list_safe(errors, "temporal_reference_ids", temporal_reference_ids)
        if affected_reasoning_ids is not None:
            _validate_id_list_safe(errors, "affected_reasoning_ids", affected_reasoning_ids)

        # Собираем обновлённую запись для проверки
        updates: dict[str, Any] = {}
        if superseded_claim_ids is not None:
            updates["superseded_claim_ids"] = superseded_claim_ids
        if evidence_ids is not None:
            updates["evidence_ids"] = evidence_ids
        if temporal_reference_ids is not None:
            updates["temporal_reference_ids"] = temporal_reference_ids
        if affected_reasoning_ids is not None:
            updates["affected_reasoning_ids"] = affected_reasoning_ids

        updated = record.model_copy(update=updates)

        # Статус: только PENDING можно обновлять
        if record.status is not CorrectionStatus.PENDING:
            errors.append(
                IdFormatError("status", record.status.value,
                              f"PATCH разрешён только для PENDING (текущий: {record.status.value})")
            )

        errors.extend(self._validate_ownership(updated))
        errors.extend(self._validate_references(updated))
        return ValidationResult(errors=errors)

    # ── Внутренние проверки ───────────────────────────────────────────────────

    def _validate_format(self, record: CorrectionRecord) -> list[IdFormatError]:
        errors: list[IdFormatError] = []

        if not record.id:
            errors.append(IdFormatError("id", "", "пустой ID коррекции"))
        elif len(record.id) > _MAX_ID_LENGTH:
            errors.append(IdFormatError("id", record.id, f"слишком длинный ID ({len(record.id)} > {_MAX_ID_LENGTH})"))

        if not record.finding_id:
            errors.append(IdFormatError("finding_id", "", "пустой finding_id"))
        else:
            _validate_single_id_safe(errors, "finding_id", record.finding_id)

        if not record.subject_id:
            errors.append(IdFormatError("subject_id", "", "пустой subject_id"))
        else:
            _validate_single_id_safe(errors, "subject_id", record.subject_id)

        if record.replacement_claim_id:
            _validate_single_id_safe(errors, "replacement_claim_id", record.replacement_claim_id)

        _validate_id_list_safe(errors, "superseded_claim_ids", record.superseded_claim_ids)
        _validate_id_list_safe(errors, "evidence_ids", record.evidence_ids)
        _validate_id_list_safe(errors, "temporal_reference_ids", record.temporal_reference_ids)
        _validate_id_list_safe(errors, "affected_reasoning_ids", record.affected_reasoning_ids)

        return errors

    def _validate_ownership(self, record: CorrectionRecord) -> list[IdFormatError]:
        """Проверка принадлежности: subject_id должен существовать (если доступен lookup)."""
        errors: list[IdFormatError] = []
        if self._subject_exists and record.subject_id:
            if not self._subject_exists(record.subject_id):
                errors.append(
                    IdFormatError(
                        "subject_id", record.subject_id,
                        f"сущность '{record.subject_id}' не найдена в системе",
                    )
                )
        return errors

    def _validate_references(self, record: CorrectionRecord) -> list[IdFormatError]:
        """Проверка существования внешних ссылок (claims, reasoning, evidence)."""
        errors: list[IdFormatError] = []

        if self._claim_lookup:
            if record.replacement_claim_id and not self._claim_lookup.exists(record.replacement_claim_id):
                errors.append(
                    IdFormatError(
                        "replacement_claim_id", record.replacement_claim_id,
                        f"claim '{record.replacement_claim_id}' не существует",
                    )
                )
            for claim_id in record.superseded_claim_ids:
                if not self._claim_lookup.exists(claim_id):
                    errors.append(
                        IdFormatError(
                            "superseded_claim_ids", claim_id,
                            f"superseded claim '{claim_id}' не существует",
                        )
                    )

        if self._reasoning_lookup:
            for rid in record.affected_reasoning_ids:
                if not self._reasoning_lookup.exists(rid):
                    errors.append(
                        IdFormatError(
                            "affected_reasoning_ids", rid,
                            f"reasoning '{rid}' не существует в системе",
                        )
                    )

        if self._evidence_lookup:
            for eid in record.evidence_ids:
                if not self._evidence_lookup.exists(eid):
                    errors.append(
                        IdFormatError(
                            "evidence_ids", eid,
                            f"evidence '{eid}' не существует в системе",
                        )
                    )

        return errors


# ── Вспомогательные функции (безопасные обёртки) ──────────────────────────────

def _validate_single_id_safe(errors: list[IdFormatError], field_name: str, value: str) -> None:
    """Валидация одного ID, бросает в errors вместо исключения."""
    try:
        _validate_single_id(field_name, value)
    except IdFormatError as e:
        errors.append(e)


def _validate_id_list_safe(errors: list[IdFormatError], field_name: str, ids: list[str]) -> None:
    """Валидация списка ID, бросает в errors вместо исключения."""
    for i, item in enumerate(ids):
        _validate_single_id_safe(errors, f"{field_name}[{i}]", str(item))


__all__ = [
    "ClaimLookup",
    "ReasoningLookup",
    "EvidenceLookup",
    "IdFormatError",
    "ValidationResult",
    "CorrectionIdValidator",
]
