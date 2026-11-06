"""World Development Context — исследование контекста извлечённого элемента.

Использует существующие Knowledge Cards и World Engine для поиска того,
что уже известно о похожих местах, персонажах, образах в мире книги.

Не меняет исходную книгу, канон или World Model.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from knowledge_card.builder import get_card_builder
from narrative_engine.world_engine import get_world_engine

from .models import (
    Claim,
    ElementType,
    ProvenanceCategory,
    WorldDevelopmentElement,
)


@dataclass
class ContextResult:
    """Результат исследования контекста элемента."""

    element_id: str
    element_name: str
    element_type: ElementType
    element_kind: str
    """«real_entity», «image» или «attribute»."""
    book_claims: list[dict] = field(default_factory=list)
    """Утверждения из текста книги (SOURCE) с source_ref."""
    genome_claims: list[dict] = field(default_factory=list)
    """Утверждения из жанома (DERIVED)."""
    world_claims: list[dict] = field(default_factory=list)
    """Утверждения из модели мира (DERIVED)."""
    archaeology_claims: list[dict] = field(default_factory=list)
    """Утверждения из археологии (EXTERNAL_SOURCE)."""
    related_entities: list[dict] = field(default_factory=list)
    """Связанные сущности из World Engine."""
    unresolved: list[str] = field(default_factory=list)
    """Что не найдено ни в одном источнике."""


def _extract_claims_from_source(card_dict: dict, source_name: str) -> list[dict]:
    """Достать claims из одного источника Knowledge Card."""
    claims: list[dict] = []
    for source in card_dict.get("sources", []):
        if source.get("source_name") != source_name:
            continue
        for claim in source.get("claims", []):
            claims.append(
                {
                    "text": claim.get("text", ""),
                    "provenance": claim.get("provenance", {}),
                    "source_ref": claim.get("source_ref", ""),
                    "source_title": claim.get("source_title", ""),
                }
            )
    return claims


def research_element(element: WorldDevelopmentElement) -> ContextResult:
    """Исследовать контекст элемента через существующие знания.

    Для каждого элемента извлечённой сцены ищет:
    - Knowledge Card (книга, жаном, мир, археология, сценарий)
    - World Engine (сущности и связи модели мира)

    Результат — отдельный объект, элемент не меняется.
    """
    builder = get_card_builder()
    card = builder.build(element.name)
    card_dict = card.to_dict() if card else {}

    result = ContextResult(
        element_id=element.id,
        element_name=element.name,
        element_type=element.type,
        element_kind="real_entity",
    )

    # Claims из Knowledge Card по источникам
    result.book_claims = _extract_claims_from_source(card_dict, "book")
    result.genome_claims = _extract_claims_from_source(card_dict, "genome")
    result.world_claims = _extract_claims_from_source(card_dict, "world_model")
    result.archaeology_claims = _extract_claims_from_source(card_dict, "archaeology")

    # Связанные сущности из World Engine (только для реальных объектов)
    if element.type != ElementType.IMAGE:
        engine = get_world_engine()
        try:
            engine.initialize()
            entity = engine.get_entity(element.name)
            if entity:
                result.related_entities.append(
                    {
                        "id": entity.get("id", ""),
                        "name": entity.get("name", ""),
                        "category": entity.get("category", ""),
                        "description": entity.get("description", ""),
                        "provenance": entity.get("provenance", []),
                    }
                )
            context = engine.get_entity_context(element.name)
            relations = context.get("relations", {}) if isinstance(context, dict) else {}
            for rel_type, items in relations.items():
                for item in items if isinstance(items, list) else []:
                    if isinstance(item, dict):
                        result.related_entities.append(
                            {
                                "id": item.get("id", ""),
                                "name": item.get("name", item.get("target", "")),
                                "relation": rel_type,
                            }
                        )
        except Exception:
            # World Engine может быть не инициализирован — не прерываем исследование
            pass

    # Определяем нерешённые аспекты
    if not result.book_claims:
        result.unresolved.append(f"Нет подтверждений из текста книги для '{element.name}'")
    if not result.world_claims and not result.related_entities and element.type != ElementType.IMAGE:
        result.unresolved.append(f"Нет данных в модели мира для '{element.name}'")
    if not result.genome_claims:
        result.unresolved.append(f"Нет данных в жаноме книги для '{element.name}'")

    return result


def research_all(elements: list[WorldDevelopmentElement]) -> list[ContextResult]:
    """Исследовать контекст для всех элементов."""
    return [research_element(el) for el in elements]


def context_summary(result: ContextResult) -> ContextResult:
    """Формировать человекочитаемую сводку контекста (не меняет данные)."""
    return result
