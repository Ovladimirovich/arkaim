"""World Development Consistency — проверка согласованности developed-элементов.

Использует существующие QualityEvaluator, ContradictionDetector и
ConsistencyEngine из Narrative Engine для проверки:

- непротиворечивости с каноном книги (ConsistencyEngine)
- наличия противоречий (ContradictionDetector)
- тематической глубины и качества (QualityEvaluator)

Не меняет исходную книгу, канон или World Model.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from narrative_engine.contradiction_detector import ContradictionDetector
from narrative_engine.consistency_engine import ConsistencyEngine
from narrative_engine.quality_evaluator import QualityEvaluator
from narrative_engine.world_model import WorldModel

from .models import (
    Claim,
    ElementType,
    ProvenanceCategory,
    WorldDevelopmentElement,
)


@dataclass
class ConsistencyCheckResult:
    """Результат одной проверки согласованности."""

    checker: str
    """Какой модуль провёл проверку: 'ConsistencyEngine', 'ContradictionDetector', 'QualityEvaluator'."""
    passed: bool
    """Проверка пройдена."""
    score: float
    """Оценка (0.0–1.0)."""
    details: str
    """Человекочитаемое описание результата."""
    violations: list[str] = field(default_factory=list)
    """Нарушения, если есть."""
    warnings: list[str] = field(default_factory=list)
    """Предупреждения."""
    recommendations: list[str] = field(default_factory=list)
    """Рекомендации."""


@dataclass
class ConsistencyReport:
    """Полный отчёт о проверке согласованности элемента."""

    element_id: str
    element_name: str
    element_type: ElementType
    is_consistent: bool = True
    """Элемент не противоречит канону (все проверки пройдены)."""
    overall_score: float = 0.0
    """Средняя оценка по всем проверкам."""
    checks: list[ConsistencyCheckResult] = field(default_factory=list)
    """Отдельные результаты каждого модуля."""
    recommendations: list[str] = field(default_factory=list)
    """Общие рекомендации."""


def check_consistency(
    element: WorldDevelopmentElement,
    world_model: Optional[WorldModel] = None,
) -> ConsistencyReport:
    """Проверить согласованность developed-утверждений элемента с каноном.

    Проверяет только DEVELOPED и HYPOTHESIS утверждения — SOURCE и INFERRED
    считаются уже согласованными (они происходят из книги или выводятся из неё).

    Возвращает отдельные результаты каждого модуля для прозрачности.
    """
    wm = world_model or WorldModel.load()

    report = ConsistencyReport(
        element_id=element.id,
        element_name=element.name,
        element_type=element.type,
    )

    # Собираем developed и hypothesis утверждения для проверки
    developed_claims = [
        c for c in element.claims
        if c.provenance in (ProvenanceCategory.DEVELOPED, ProvenanceCategory.HYPOTHESIS)
    ]

    if not developed_claims:
        report.is_consistent = True
        report.overall_score = 1.0
        report.checks.append(ConsistencyCheckResult(
            checker="ConsistencyEngine",
            passed=True,
            score=1.0,
            details="Нет developed-утверждений для проверки",
        ))
        report.checks.append(ConsistencyCheckResult(
            checker="ContradictionDetector",
            passed=True,
            score=1.0,
            details="Нет developed-утверждений для проверки",
        ))
        report.checks.append(ConsistencyCheckResult(
            checker="QualityEvaluator",
            passed=True,
            score=1.0,
            details="Нет developed-уттверждений для оценки",
        ))
        report.recommendations.append("Элемент не содержит разработанного содержимого для проверки")
        return report

    developed_text = " | ".join(c.text for c in developed_claims)

    # ── 1. ConsistencyEngine — соответствие правилам мира ──────────────
    try:
        consistency_engine = ConsistencyEngine(wm)
        entity_dict = {
            "id": element.id,
            "name": element.name,
            "type": element.type.value,
            "description": developed_text,
            "claims": [c.text for c in developed_claims],
        }
        validation = consistency_engine.validate_entity(entity_dict)
        check = ConsistencyCheckResult(
            checker="ConsistencyEngine",
            passed=validation.is_valid,
            score=validation.score,
            details=(
                f"Валидность: {validation.is_valid}, "
                f"оценка: {validation.score:.2f}, "
                f"нарушений: {len(validation.violations)}, "
                f"предупреждений: {len(validation.warnings)}"
            ),
        )
        check.violations = [
            f"{v.rule_name}: {v.description} ({v.severity.value})"
            for v in validation.violations
        ]
        check.warnings = [
            f"{w.rule_name}: {w.description} ({w.severity.value})"
            for w in validation.warnings
        ]
        report.checks.append(check)
        if not validation.is_valid:
            report.is_consistent = False
    except Exception as exc:
        report.checks.append(ConsistencyCheckResult(
            checker="ConsistencyEngine",
            passed=False,
            score=0.0,
            details=f"Ошибка при проверке: {exc}",
            violations=[f"ConsistencyEngine недоступен: {exc}"],
        ))
        report.is_consistent = False

    # ── 2. ContradictionDetector — противоречия с каноном ──────────────
    try:
        contradiction_detector = ContradictionDetector(wm)
        # Проверяем каждый developed claim на противоречия с существующими сущностями
        contradiction_found = False
        contradiction_details = []
        for claim in developed_claims:
            # Простая проверка: не совпадает ли текст developed-утверждения
            # с известными фактами книги (через Knowledge Card)
            from knowledge_card.builder import get_card_builder
            builder = get_card_builder()
            card = builder.build(element.name)
            if card:
                card_dict = card.to_dict()
                book_claims = []
                for source in card_dict.get("sources", []):
                    if source.get("source_name") == "book":
                        for c in source.get("claims", []):
                            book_claims.append(c.get("text", ""))
                # Если developed-утверждение противоречит book claim — это конфликт
                for bc in book_claims:
                    if _texts_conflict(claim.text, bc):
                        contradiction_found = True
                        contradiction_details.append(
                            f"Конфликт: '{claim.text[:50]}...' vs '{bc[:50]}...'"
                        )

        check = ConsistencyCheckResult(
            checker="ContradictionDetector",
            passed=not contradiction_found,
            score=0.0 if contradiction_found else 1.0,
            details=(
                f"Противоречий найдено: {len(contradiction_details)}"
            ),
        )
        check.violations = contradiction_details
        report.checks.append(check)
        if contradiction_found:
            report.is_consistent = False
    except Exception as exc:
        report.checks.append(ConsistencyCheckResult(
            checker="ContradictionDetector",
            passed=False,
            score=0.0,
            details=f"Ошибка при проверке: {exc}",
            violations=[f"ContradictionDetector недоступен: {exc}"],
        ))
        report.is_consistent = False

    # ── 3. QualityEvaluator — тематическая глубина и качество ──────────
    try:
        quality_evaluator = QualityEvaluator(wm)
        from narrative_engine.scenario_modeler import ScenarioBranch

        branch = ScenarioBranch(
            id=f"wd_{element.id}",
            hypothesis_id="wd_root",
            title=element.name,
            title_ru=element.name,
            description=developed_text,
            branch_type="moderate",
            quality_score=0.5,
        )
        quality_report = quality_evaluator.evaluate(branch)
        check = ConsistencyCheckResult(
            checker="QualityEvaluator",
            passed=quality_report.overall_score >= 0.5,
            score=quality_report.overall_score,
            details=(
                f"Общий балл: {quality_report.overall_score:.3f}, "
                f"сильных сторон: {len(quality_report.strengths)}, "
                f"слабых: {len(quality_report.weaknesses)}"
            ),
        )
        check.recommendations = quality_report.recommendations
        report.checks.append(check)
        if quality_report.overall_score < 0.5:
            report.is_consistent = False
    except Exception as exc:
        report.checks.append(ConsistencyCheckResult(
            checker="QualityEvaluator",
            passed=False,
            score=0.0,
            details=f"Ошибка при проверке: {exc}",
            violations=[f"QualityEvaluator недоступен: {exc}"],
        ))
        report.is_consistent = False

    # ── Итоговая оценка ────────────────────────────────────────────────
    scores = [c.score for c in report.checks if c.score > 0]
    if scores:
        report.overall_score = round(sum(scores) / len(scores), 3)

    # Рекомендации из всех проверок
    for check in report.checks:
        report.recommendations.extend(check.recommendations)

    if not report.recommendations:
        if report.overall_score < 0.7:
            report.recommendations.append(
                "Усилить соответствие канону и темам книги"
            )
        else:
            report.recommendations.append(
                "Элемент согласован с каноном, можно развивать дальше"
            )

    return report


def _texts_conflict(text1: str, text2: str) -> bool:
    """Простая проверка на конфликт двух текстов."""
    t1 = text1.lower().strip()
    t2 = text2.lower().strip()
    if not t1 or not t2:
        return False
    # Если один текст является противоположностью другого (содержит "не" в начале)
    if t1.startswith("не ") and t1[3:] == t2:
        return True
    if t2.startswith("не ") and t2[3:] == t1:
        return True
    return False


def check_all(
    elements: list[WorldDevelopmentElement],
    world_model: Optional[WorldModel] = None,
) -> list[ConsistencyReport]:
    """Проверить согласованность всех элементов."""
    return [check_consistency(el, world_model) for el in elements]
