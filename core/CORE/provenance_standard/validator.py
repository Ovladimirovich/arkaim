"""Общий валидатор происхождения и доказательств.

Проверяет **смысл**, а не только наличие полей:

- якорь действительно присутствует в указанном тексте;
- граница ограничивает утверждение, а не расширяет его;
- у вывода есть явное основание;
- уверенность не выдаётся за доказательство;
- допуск ``ADMISSIBLE`` и заявленное ``SUPPORTED`` требуют подтверждающих
  данных, а не декларации статуса;
- авторское намерение не подменяет текст книги;
- подтверждённым не может быть то, что не подтверждено.

Валидатор **только читает**. Он ничего не удаляет, не скрывает и не
переклассифицирует: отсутствие якоря означает лишь, что утверждение нельзя
выдавать за подтверждённое текстом.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from .axes import (
    AdmissibilityAxis,
    NatureAxis,
    OriginAxis,
    StandardClaim,
    VerificationAxis,
    missing_supporting_evidence,
)

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_NOTE = "note"

#: Ограничивающие формулировки: без них граница ничего не запрещает.
_LIMIT_MARKERS = (
    "не подтверждает",
    "не переносит",
    "не устанавливает",
    "не называет",
    "не доказывает",
)


@dataclass(frozen=True)
class ValidationIssue:
    """Одно замечание валидатора."""

    code: str
    severity: str
    subject: str
    message: str


@dataclass
class ValidationReport:
    """Результат проверки одного утверждения или набора."""

    subject: str
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == SEVERITY_ERROR]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == SEVERITY_WARNING]

    @property
    def notes(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == SEVERITY_NOTE]

    @property
    def ok(self) -> bool:
        """Пройдено ли: нет ни одной ошибки.

        Предупреждения не делают утверждение негодным: они означают, что
        записи нельзя выдавать за подтверждённое.
        """
        return not self.errors

    def add(self, code: str, severity: str, message: str) -> None:
        self.issues.append(
            ValidationIssue(code=code, severity=severity, subject=self.subject, message=message)
        )

    def summary(self) -> dict:
        return {
            "subject": self.subject,
            "ok": self.ok,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "notes": len(self.notes),
        }


def validate_claim(
    claim: StandardClaim,
    *,
    resolve: Optional[Callable[[str], Optional[str]]] = None,
    book_text: Optional[str] = None,
) -> ValidationReport:
    """Проверить одно утверждение.

    ``resolve`` — функция, возвращающая текст источника по его ссылке.
    Если текст получить нельзя, проверка якоря пропускается: неизвестный
    источник — это не «неверный якорь».
    ``book_text`` — текст книги, если утверждение претендует на цитату из неё.
    """
    report = ValidationReport(subject=claim.subject or claim.id)

    # 1. Природа не должна занимать место происхождения.
    if isinstance(claim.origin, str) and claim.origin in {
        item.value for item in NatureAxis
    }:
        report.add(
            "origin_is_nature",
            SEVERITY_ERROR,
            f"в поле происхождения стоит природа «{claim.origin}»: "
            "природа — отдельная ось",
        )

    # 2. Происхождение может быть не установлено — это не ошибка.
    if claim.origin is None:
        report.add(
            "origin_not_set",
            SEVERITY_NOTE,
            "происхождение в единой модели не установлено: требуется решение "
            "человека, автоматический перевод не выполняется",
        )

    # 3. Прямое происхождение требует якоря.
    if claim.origin is OriginAxis.SOURCE and not claim.evidence_span:
        report.add(
            "source_without_anchor",
            SEVERITY_WARNING,
            "прямое утверждение без якоря: его нельзя выдавать за "
            "подтверждённое текстом, но и удалять или скрывать его нельзя",
        )

    # 4. Прямое утверждение требует границы.
    if claim.origin is OriginAxis.SOURCE and not claim.evidence_scope:
        report.add(
            "source_without_scope",
            SEVERITY_WARNING,
            "у прямого утверждения не задана граница: неизвестно, что оно "
            "не доказывает",
        )

    # 5. Граница должна что-то ограничивать.
    if claim.evidence_scope:
        lowered = claim.evidence_scope.lower()
        if not any(marker in lowered for marker in _LIMIT_MARKERS):
            report.add(
                "scope_without_limit",
                SEVERITY_WARNING,
                "граница не содержит ограничивающей формулировки: она "
                "описывает, но ничего не запрещает",
            )

    # 6. Якорь должен действительно быть в указанном тексте.
    if claim.evidence_span:
        source_text = None
        if resolve is not None and claim.source_ref:
            source_text = resolve(claim.source_ref)
        if source_text is None:
            source_text = book_text
        if source_text is None:
            report.add(
                "source_text_unavailable",
                SEVERITY_NOTE,
                "текст источника недоступен: якорь не проверен, "
                "но это не признак неверного якоря",
            )
        elif claim.evidence_span.lower() not in source_text.lower():
            report.add(
                "anchor_not_in_source",
                SEVERITY_ERROR,
                f"якорь «{claim.evidence_span}» в указанном источнике "
                "не найден",
            )

    # 7. Вывод требует явного основания.
    if claim.origin is OriginAxis.INFERRED and not claim.evidence_basis:
        report.add(
            "inferred_without_basis",
            SEVERITY_WARNING,
            "у вывода нет явного основания: ссылка на сцену или источник "
            "сама по себе основанием не является",
        )

    # 8. Подтверждённым не может быть неподтверждённое.
    if claim.admissibility is AdmissibilityAxis.ADMISSIBLE and (
        claim.verification is VerificationAxis.UNVERIFIED
        or claim.verification is VerificationAxis.CONFLICT
    ):
        report.add(
            "admissible_but_unverified",
            SEVERITY_ERROR,
            "утверждение помечено как пригодное для подтверждения, хотя "
            f"состояние проверки — {claim.verification.value}",
        )

    # 8b. Допуск требует подтверждающих данных, а не декларации статуса.
    #     Правило ловит и обход через другие поля: отсутствие обязательного
    #     якоря (или основания) не заменяется ни наличием происхождения, ни
    #     природы, ни уверенности, ни ссылки на источник.
    missing_evidence = missing_supporting_evidence(
        origin=claim.origin,
        evidence_span=claim.evidence_span,
        evidence_basis=claim.evidence_basis,
    )
    if claim.admissibility is AdmissibilityAxis.ADMISSIBLE and missing_evidence:
        report.add(
            "admissible_without_evidence",
            SEVERITY_ERROR,
            f"допуск ``ADMISSIBLE`` выдан без подтверждающих данных: требуется "
            f"{missing_evidence}; декларация статуса сама по себе подтверждением не является",
        )

    # 8c. SUPPORTED без подтверждающих данных — необоснованное присвоение.
    #     Отдельное замечание: даже если допуск уже понижён адаптером,
    #     заявленное «подтверждено» без якоря/основания остаётся ошибкой
    #     разметки и должно быть видно.
    if claim.verification is VerificationAxis.SUPPORTED and missing_evidence:
        report.add(
            "supported_without_evidence",
            SEVERITY_WARNING,
            f"состояние проверки объявлено ``SUPPORTED``, но нет подтверждающих "
            f"данных: требуется {missing_evidence}; уверенность и заполненные оси "
            "статус не подтверждают",
        )

    # 9. Уверенность не заменяет доказательство.
    if (
        claim.confidence >= 0.9
        and claim.verification is not VerificationAxis.SUPPORTED
        and not claim.evidence_span
    ):
        report.add(
            "confidence_without_evidence",
            SEVERITY_WARNING,
            f"высокая уверенность ({claim.confidence:.2f}) при отсутствии "
            "якоря: уверенность не заменяет доказательство",
        )

    # 10. Намерение не подменяет текст книги.
    if claim.origin is OriginAxis.AUTHOR_INTENT and book_text is not None:
        if claim.text and claim.text.strip() == book_text.strip():
            report.add(
                "intent_replaces_book",
                SEVERITY_ERROR,
                "авторское намерение подставлено вместо текста книги",
            )

    # 11. Ссылка на источник.
    if not claim.source_ref:
        report.add(
            "no_source_ref",
            SEVERITY_NOTE,
            "у утверждения нет ссылки на источник",
        )

    return report


def validate_collection(
    claims: Iterable[StandardClaim],
    *,
    resolve: Optional[Callable[[str], Optional[str]]] = None,
    book_text_of: Optional[Callable[[StandardClaim], Optional[str]]] = None,
) -> list[ValidationReport]:
    """Проверить набор утверждений."""
    reports = []
    for claim in claims:
        text = book_text_of(claim) if book_text_of is not None else None
        reports.append(validate_claim(claim, resolve=resolve, book_text=text))
    return reports


def aggregate(reports: Iterable[ValidationReport]) -> dict:
    """Сводка по набору отчётов."""
    reports = list(reports)
    codes: dict[str, int] = {}
    for report in reports:
        for issue in report.issues:
            codes[issue.code] = codes.get(issue.code, 0) + 1
    return {
        "checked": len(reports),
        "passed": sum(1 for r in reports if r.ok),
        "failed": sum(1 for r in reports if not r.ok),
        "errors": sum(len(r.errors) for r in reports),
        "warnings": sum(len(r.warnings) for r in reports),
        "notes": sum(len(r.notes) for r in reports),
        "codes": codes,
    }


__all__ = [
    "SEVERITY_ERROR",
    "SEVERITY_NOTE",
    "SEVERITY_WARNING",
    "ValidationIssue",
    "ValidationReport",
    "aggregate",
    "validate_claim",
    "validate_collection",
]
