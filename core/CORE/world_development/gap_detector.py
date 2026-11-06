"""World Development Gap Detector — выявление известного, выведенного, неизвестного и творчески создаваемого.

Сравнивает утверждения извлечённого элемента с существующими знаниями
(книга, жаном, модель мира, археология) и разделяет их по уровням
происхождения:

- SOURCE — подтверждено книгой/источником
- INFERRED — обоснованный вывод из существующих знаний
- HYPOTHESIS — предположение, требующее проверки
- DEVELOPED — новое творческое содержание (предложения системы для нерешённых аспектов)

Не меняет исходную книгу, канон или World Model.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .context import ContextResult
from .models import (
    Claim,
    ElementType,
    ProvenanceCategory,
    WorldDevelopmentElement,
)


@dataclass
class GapAnalysis:
    """Результат анализа нерешённых аспектов элемента."""

    element_id: str
    element_name: str
    element_type: ElementType
    confirmed: list[Claim] = field(default_factory=list)
    """Подтверждено книгой/источником (SOURCE)."""
    inferred: list[Claim] = field(default_factory=list)
    """Обоснованный вывод (INFERRED)."""
    unknown: list[str] = field(default_factory=list)
    """Что не найдено ни в одном источнике."""
    creative_suggestions: list[Claim] = field(default_factory=list)
    """Автоматические DEVELOPED-предложения системы для нерешённых аспектов."""
    gaps_count: int = 0
    suggestions_count: int = 0


def analyze_gaps(
    element: WorldDevelopmentElement,
    context: Optional[ContextResult] = None,
) -> GapAnalysis:
    """Проанализировать нерешённые аспекты элемента.

    Сравнивает утверждения элемента с контекстом и определяет:
    - что подтверждено (SOURCE)
    - что можно вывести (INFERRED)
    - чего нет в источниках (unknown) — кандидаты на DEVELOPED
    - автоматические DEVELOPED-предложения системы
    """
    analysis = GapAnalysis(
        element_id=element.id,
        element_name=element.name,
        element_type=element.type,
    )

    # Подтвержденные утверждения (SOURCE)
    for claim in element.claims:
        if claim.provenance == ProvenanceCategory.SOURCE:
            analysis.confirmed.append(claim)

    # Выведенные утверждения (INFERRED)
    for claim in element.claims:
        if claim.provenance == ProvenanceCategory.INFERRED:
            analysis.inferred.append(claim)

    # Нерешённые аспекты из контекста
    if context:
        analysis.unknown = list(context.unresolved)

        # Если нет книжных утверждений — это пробел
        if not context.book_claims:
            analysis.unknown.append(
                f"Нет информации о '{element.name}' в тексте книги"
            )

        # Если нет данных в модели мира — это пробел
        if not context.world_claims and not context.related_entities:
            if element.type != ElementType.IMAGE:
                analysis.unknown.append(
                    f"Нет данных о '{element.name}' в модели мира"
                )

    # Автоматические творческие предложения (DEVELOPED) для нерешённых аспектов
    for unknown in analysis.unknown:
        suggestion = _generate_creative_suggestion(unknown, element.type)
        if suggestion:
            analysis.creative_suggestions.append(suggestion)

    analysis.gaps_count = len(analysis.unknown)
    analysis.suggestions_count = len(analysis.creative_suggestions)

    return analysis


def _generate_creative_suggestion(unknown: str, etype: ElementType) -> Optional[Claim]:
    """Сгенерировать автоматическое DEVELOPED-предложение системы для нерешённого аспекта.

    Предложение формируется системой на основе типа элемента и контекста сцены.
    Оно имеет статус DEVELOPED — требует авторского рассмотрения.
    """
    unknown_lower = unknown.lower()

    # Генерация на основе типа элемента
    if etype == ElementType.PLACE:
        if "нет информации" in unknown_lower and "книге" in unknown_lower:
            name_hint = _extract_name_hint(unknown)
            return Claim(
                text=f"Название места: {name_hint or 'безымянное место'}",
                provenance=ProvenanceCategory.DEVELOPED,
                confidence=0.5,
                source_ref="system:creative_proposal",
                notes="Автоматическое предложение системы; требует авторского утверждения",
            )
        if "нет данных" in unknown_lower and "модели мира" in unknown_lower:
            return Claim(
                text=f"Назначение места: место уединения и раздумий",
                provenance=ProvenanceCategory.DEVELOPED,
                confidence=0.5,
                source_ref="system:creative_proposal",
                notes="Автоматическое предложение системы; требует авторского утверждения",
            )

    if etype == ElementType.PERSON:
        if "нет информации" in unknown_lower and "книге" in unknown_lower:
            return Claim(
                text=f"Происхождение: неизвестное, требует разработки",
                provenance=ProvenanceCategory.DEVELOPED,
                confidence=0.4,
                source_ref="system:creative_proposal",
                notes="Автоматическое предложение системы; требует авторского утверждения",
            )
        if "нет данных" in unknown_lower and "модели мира" in unknown_lower:
            return Claim(
                text=f"Роль в мире: неизвестная, требует разработки",
                provenance=ProvenanceCategory.DEVELOPED,
                confidence=0.4,
                source_ref="system:creative_proposal",
                notes="Автоматическое предложение системы; требует авторского утверждения",
            )

    if etype == ElementType.IMAGE:
        if "нет информации" in unknown_lower and "книге" in unknown_lower:
            return Claim(
                text=f"Символический метафорный статус: художественный образ, не реальный объект",
                provenance=ProvenanceCategory.DEVELOPED,
                confidence=0.7,
                source_ref="system:creative_proposal",
                notes="Автоматическое предложение системы; требует авторского утверждения",
            )

    if etype == ElementType.CONCEPT:
        if "жаноме" in unknown_lower:
            return Claim(
                text=f"Тематическая связь: требует исследования тем книги",
                provenance=ProvenanceCategory.DEVELOPED,
                confidence=0.4,
                source_ref="system:creative_proposal",
                notes="Автоматическое предложение системы; требует авторского утверждения",
            )

    return None


def _extract_name_hint(unknown: str) -> str:
    """Извлечь подсказку названия из текста неизвестного аспекта."""
    # Попробуем найти имя в кавычках или после слова "о"
    import re
    m = re.search(r"«([^»]+)»", unknown)
    if m:
        return m.group(1)
    m = re.search(r"о '([^']+)'", unknown)
    if m:
        return m.group(1)
    return ""


def analyze_all(
    elements: list[WorldDevelopmentElement],
    contexts: list[ContextResult],
) -> list[GapAnalysis]:
    """Проанализировать пробелы для всех элементов."""
    context_map = {c.element_id: c for c in contexts}
    return [
        analyze_gaps(el, context_map.get(el.id)) for el in elements
    ]
