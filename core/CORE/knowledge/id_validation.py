"""Строгая валидация ID-ссылок в correction-записях (M7).

Оставляет существующую архитектуру Knowledge Core нетронутой: валидатор не
хранит собственных данных, а подключается через DI к уже существующим
реестрам (реализации — ``core/routes/correction_lookups.py``):
  - subject   → KnowledgeCardBuilder._resolve_entity + WorldKnowledgeResolver
                + WorldModel (метаконтекст ``world_model``)
  - claims    → Knowledge Card (мост ``_card_claim_id``, тот же, что в API
                /knowledge/cards) + M17 ClaimTemporalLinker
  - evidence  → Knowledge Card evidence-projection + EvidenceRepository (M2)
  - reasoning → ReasoningRepository (+ принадлежность контексту записи)
  - temporal  → canonical temporal nodes WorldModel (источник
                GET /book/temporal/nodes: эпохи + temporal_today)

Задачи модуля:
  1. Формат всех ID (непустые, min_length, без пробелов).
  2. Принадлежность ссылок контексту коррекции (subject_id совпадает).
  3. Существование связанных claims / evidence / reasoning / temporal.
  4. Понятные сообщения об ошибках.

Правила принадлежности (честные границы, без имитации проверок):
  * claims/evidence проверяются В контексте subject_id — ссылка на чужую
    карточку не пройдёт; глобального реестра claims не существует
    (ProvenanceRegistry в рантайме не заполняется), поэтому claim, которого
    нет в карточке субъекта и который не подтверждён M17, в этом контексте
    считается несуществующим — а не «проверенным».
  * reasoning принадлежит контексту, если запись вообще имеет привязку
    (subject_id или metadata.subjects); запись без привязки — глобальная.
  * temporal-узел глобален, если у него нет entity_ids; иначе subject должен
    входить в entity_ids. ``subject_id=world_model`` — метаконтекст WorldModel:
    для него проверяется существование, а принадлежность не ограничена.
  * Источник недоступен → ссылка считается несуществующей (fail-closed) с
    warning в логе: проверка никогда не выдаётся за успешную.

Модуль не подменяет backend-валидацию — это первая линия защиты перед
сохранением; окончательная проверка происходит на уровне схемы
Pydantic (CorrectionRecord) и репозитория.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from schemas.correction import CorrectionRecord, CorrectionStatus


# ── Протоколы lookup-источников (подключаются через DI) ───────────────────────
#
# Все existence-протоколы принимают subject_id: claims/evidence/temporal
# проверяются в контексте субъекта коррекции, а не «где угодно».
# Реализации — в core/routes/correction_lookups.py (существующие реестры).

class ClaimLookup(Protocol):
    """Существует ли claim в контексте субъекта (Knowledge Card + M17 linker)."""
    def exists(self, claim_id: str, subject_id: str | None = None) -> bool: ...

class EvidenceLookup(Protocol):
    """Существует ли evidence в контексте субъекта (карточка + EvidenceRepository)."""
    def exists(self, evidence_id: str, subject_id: str | None = None) -> bool: ...

class TemporalLookup(Protocol):
    """Существует ли temporal-узел и принадлежит ли он контексту субъекта."""
    def exists(self, temporal_id: str, subject_id: str | None = None) -> bool: ...

class ReasoningRecord(Protocol):
    """Минимальный контракт записи рассуждения для проверки принадлежности."""
    subject_id: str | None
    metadata: dict[str, Any]


class ReasoningLookup(Protocol):
    """Вернуть запись reasoning по ID (None → не существует).

    Существование и принадлежность разведены намеренно: запись может
    существовать, но принадлежать другому контексту — валидатор различает
    эти две ошибки, чтобы сообщение было понятным.
    """
    def get(self, reasoning_id: str) -> ReasoningRecord | None: ...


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

    Параметры (опциональные lookup-функции, подключаются через DI):
      claim_lookup:     существует ли claim в контексте subject_id
                        (superseded/replacement)
      reasoning_lookup: запись reasoning по ID (существование + принадлежность)
      evidence_lookup:  существует ли evidence в контексте subject_id
      temporal_lookup:  существует ли temporal-узел в контексте subject_id
      subject_exists:   существует ли сам контекст знания (subject_id)
    """

    def __init__(
        self,
        claim_lookup: ClaimLookup | None = None,
        reasoning_lookup: ReasoningLookup | None = None,
        evidence_lookup: EvidenceLookup | None = None,
        temporal_lookup: TemporalLookup | None = None,
        subject_exists: Callable[[str], bool] | None = None,
    ):
        self._claim_lookup = claim_lookup
        self._reasoning_lookup = reasoning_lookup
        self._evidence_lookup = evidence_lookup
        self._temporal_lookup = temporal_lookup
        self._subject_exists = subject_exists

    # ── Публичные методы ──────────────────────────────────────────────────────

    def validate(self, record: CorrectionRecord) -> ValidationResult:
        """Полная валидация: формат + принадлежность + существование ссылок."""
        errors: list[IdFormatError] = []
        errors.extend(self._validate_format(record))
        if not any(e.__class__ is IdFormatError and "пустой" in e.reason for e in errors):
            # Только при отсутствии критических ошибок формата — проверяем существование
            errors.extend(self._ownership_then_references(record))
        return ValidationResult(errors=errors)

    def validate_create(self, record: CorrectionRecord) -> ValidationResult:
        """Валидация перед созданием нового PENDING-предложения."""
        errors: list[IdFormatError] = []
        errors.extend(self._validate_format(record))
        if record.status is not CorrectionStatus.PENDING:
            errors.append(IdFormatError("status", record.status.value, "новое предложение должно быть PENDING"))
        errors.extend(self._ownership_then_references(record))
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

        errors.extend(self._ownership_then_references(updated))
        return ValidationResult(errors=errors)

    # ── Внутренние проверки ───────────────────────────────────────────────────

    def _ownership_then_references(self, record: CorrectionRecord) -> list[IdFormatError]:
        """Сначала контекст (subject), затем ссылки в этом контексте.

        Если сам контекст не найден, ссылки не проверяются: иначе пользователь
        получил бы каскад одинаковых ошибок «не найдено в контексте '...'>»
        вместо одной понятной причины.
        """
        ownership_errors = self._validate_ownership(record)
        if ownership_errors:
            return ownership_errors
        return self._validate_references(record)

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
        """Проверка существования и принадлежности внешних ссылок.

        Пустые списки не вызывают lookups вовсе (быстрый путь: правка только
        ``reason`` не строит Knowledge Card и не читает реестры).
        """
        errors: list[IdFormatError] = []
        subject = record.subject_id or None

        if self._claim_lookup is not None:
            if record.replacement_claim_id and not _lookup_exists(
                self._claim_lookup, record.replacement_claim_id, subject
            ):
                errors.append(
                    IdFormatError(
                        "replacement_claim_id", record.replacement_claim_id,
                        _not_found_message("claim", record.replacement_claim_id, subject),
                    )
                )
            for claim_id in record.superseded_claim_ids:
                if not _lookup_exists(self._claim_lookup, claim_id, subject):
                    errors.append(
                        IdFormatError(
                            "superseded_claim_ids", claim_id,
                            _not_found_message("claim", claim_id, subject),
                        )
                    )

        if self._reasoning_lookup is not None and record.affected_reasoning_ids:
            for rid in record.affected_reasoning_ids:
                try:
                    found = self._reasoning_lookup.get(rid)
                except Exception:
                    found = None  # источник недоступен → fail-closed
                if found is None:
                    errors.append(
                        IdFormatError(
                            "affected_reasoning_ids", rid,
                            f"reasoning '{rid}' не существует",
                        )
                    )
                    continue
                owners = _record_subjects(found)
                if owners and subject not in owners:
                    errors.append(
                        IdFormatError(
                            "affected_reasoning_ids", rid,
                            f"reasoning '{rid}' принадлежит другому контексту "
                            f"(ожидается '{subject}', найден: {', '.join(sorted(owners))})",
                        )
                    )

        if self._evidence_lookup is not None:
            for eid in record.evidence_ids:
                if not _lookup_exists(self._evidence_lookup, eid, subject):
                    errors.append(
                        IdFormatError(
                            "evidence_ids", eid,
                            _not_found_message("evidence", eid, subject),
                        )
                    )

        if self._temporal_lookup is not None:
            for tid in record.temporal_reference_ids:
                if not _lookup_exists(self._temporal_lookup, tid, subject):
                    errors.append(
                        IdFormatError(
                            "temporal_reference_ids", tid,
                            _not_found_message("temporal reference", tid, subject),
                        )
                    )

        return errors


# ── Вспомогательные функции (безопасные обёртки) ──────────────────────────────

def _lookup_exists(lookup: Any, key: str, subject_id: str | None) -> bool:
    """Вызвать existence-lookup с контекстом субъекта (fail-closed)."""
    try:
        return bool(lookup.exists(key, subject_id))
    except Exception:
        # Источник недоступен → не считаем ссылку существующей: проверка
        # не выдаётся за успешную (warning пишет адаптер-реализация).
        return False


def _not_found_message(kind: str, value: str, subject_id: str | None) -> str:
    """Понятное сообщение: с указанием контекста, если он известен."""
    if subject_id:
        return f"{kind} '{value}' не найден в контексте '{subject_id}'"
    return f"{kind} '{value}' не существует"


def _record_subjects(record: Any) -> set[str]:
    """Контексты, которым принадлежит запись (reasoning).

    Источники привязки — существующий контракт ReasoningResult: прямое поле
    ``subject_id`` и ``metadata.subjects[].subject_id`` (по нему же фильтрует
    GET /knowledge/reasoning?subject_id=...). Пустое множество = запись без
    привязки (глобальная) — она не считается чужой для любого контекста.
    """
    subjects: set[str] = set()
    direct = getattr(record, "subject_id", None)
    if isinstance(direct, str) and direct:
        subjects.add(direct)
    metadata = getattr(record, "metadata", None)
    if isinstance(metadata, dict):
        for item in metadata.get("subjects") or []:
            if isinstance(item, dict) and item.get("subject_id"):
                subjects.add(str(item["subject_id"]))
    return subjects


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
    "EvidenceLookup",
    "TemporalLookup",
    "ReasoningLookup",
    "ReasoningRecord",
    "IdFormatError",
    "ValidationResult",
    "CorrectionIdValidator",
]
