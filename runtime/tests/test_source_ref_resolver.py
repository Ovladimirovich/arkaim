# -*- coding: utf-8 -*-
"""Резолвер ссылок на источник: все поддерживаемые форматы и отрицательные случаи.

Проверяется контракт резолвера:

- успешное разрешение возвращает **точный объект источника** и
  адресуемый фрагмент;
- различаются четыре исхода: RESOLVED, MISSING, AMBIGUOUS, INVALID
  (и UNSUPPORTED для неизвестного формата);
- разрешение ссылки **не подтверждает** утверждение: ``confirms_claim``
  всегда ``False``;
- ни одна сохранённая ссылка не меняется.
"""

from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard.source_ref import (  # noqa: E402
    SourceRefStatus,
    resolve_source_ref,
)


# ── 1. Поддерживаемые форматы ───────────────────────────────────────


def test_book_chunk_resolves_to_exact_object():
    result = resolve_source_ref("book:chunk_p_0009_93b8b29e9d48")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.kind == "book"
    assert result.source_object is not None
    assert result.source_object.get("id") == "chunk_p_0009_93b8b29e9d48"
    assert "пещеры" in str(result.fragment).lower()


def test_book_chunk_m2_scheme_resolves_too():
    """Схема M2 ``book:chunk:<id>`` ведёт к тому же фрагменту."""
    a = resolve_source_ref("book:chunk_p_0009_93b8b29e9d48")
    b = resolve_source_ref("book:chunk:chunk_p_0009_93b8b29e9d48")
    assert a.status is SourceRefStatus.RESOLVED
    assert b.status is SourceRefStatus.RESOLVED
    assert a.source_object.get("id") == b.source_object.get("id")


def test_world_model_record_resolves():
    result = resolve_source_ref("world_model:arkaim_settlement:description")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.kind == "world_model"
    assert result.fragment
    assert result.source_object is not None


def test_world_model_composite_identifier_resolves():
    """Идентификатор записи мира может содержать двоеточие.

    Карточки ссылаются на персонажей и места составным идентификатором:
    `world_model:character:велик:description`. Поле отделяется справа,
    а не делится по всем двоеточиям.
    """
    result = resolve_source_ref("world_model:character:велик:description")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.kind == "world_model"
    assert result.fragment
    assert result.source_object is not None
    assert "description" in (result.path or "")


def test_archaeology_file_resolves_to_field():
    result = resolve_source_ref("ARCHAEOLOGY.json:аркаим:facts.area")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.kind == "file"
    assert result.source_object.get("name") == "Аркаим"
    assert result.fragment


def test_archaeology_list_field_resolves():
    result = resolve_source_ref("ARCHAEOLOGY.json:аркаим:hypothetical.0")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.fragment is not None


def test_cross_references_file_resolves():
    result = resolve_source_ref(
        "CROSS_REFERENCES.json:энергетика_мест_силовые_линии:parallel.0"
    )
    assert result.status is SourceRefStatus.RESOLVED
    assert result.fragment is not None


def test_academic_file_resolves():
    result = resolve_source_ref(
        "ACADEMIC_CONFIRMATIONS.json:путь_духовного_преображения:source.0"
    )
    assert result.status is SourceRefStatus.RESOLVED
    assert result.fragment


def test_author_intent_resolves():
    result = resolve_source_ref("author_intent:ai_peshera_uedinenie_001")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.kind == "author_intent"
    assert "уединения" in str(result.fragment)


def test_genome_theme_resolves():
    result = resolve_source_ref("genome:theme:theme_138")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.kind == "genome"
    assert result.source_object.get("id") == "theme_138"


def test_screenplay_scene_resolves():
    result = resolve_source_ref("screenplay:scene:scene_000")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.kind == "screenplay"


def test_external_locator_resolves_through_existing_registry():
    """Схема ``external:`` обслуживается существующим реестром проекта."""
    result = resolve_source_ref("external:archaeology:аркаим:facts.area")
    assert result.status is SourceRefStatus.RESOLVED
    assert result.kind == "external"
    assert result.fragment


def test_book_os_fact_missing_is_reported():
    result = resolve_source_ref("book_os:нет_такого_факта")
    assert result.status in (SourceRefStatus.MISSING, SourceRefStatus.UNSUPPORTED)
    assert result.reason


# ── 2. Отрицательные случаи ─────────────────────────────────────────


def test_empty_reference_is_invalid():
    result = resolve_source_ref("")
    assert result.status is SourceRefStatus.INVALID
    assert result.reason


def test_reference_without_identifier_is_invalid():
    assert resolve_source_ref("book:").status is SourceRefStatus.INVALID
    assert resolve_source_ref("world_model:").status is SourceRefStatus.INVALID
    assert resolve_source_ref("author_intent:").status is SourceRefStatus.INVALID


def test_unknown_format_is_unsupported():
    result = resolve_source_ref("неизвестный:формат")
    assert result.status is SourceRefStatus.UNSUPPORTED
    assert result.reason


def test_missing_source_is_missing():
    result = resolve_source_ref("book:chunk_missing_0000")
    assert result.status is SourceRefStatus.MISSING
    assert "не найден" in result.reason


def test_missing_field_is_missing():
    result = resolve_source_ref("ARCHAEOLOGY.json:аркаим:нет_такого_поля")
    assert result.status is SourceRefStatus.MISSING
    assert result.source_object is not None, "объект источника должен оставаться доступным"


def test_missing_record_is_missing():
    result = resolve_source_ref("ARCHAEOLOGY.json:нет_такой_записи:location")
    assert result.status is SourceRefStatus.MISSING


def test_too_many_parts_is_invalid():
    result = resolve_source_ref("ARCHAEOLOGY.json:аркаим:facts.area:лишнее")
    assert result.status is SourceRefStatus.INVALID


def test_ambiguity_is_reported_with_candidates(monkeypatch):
    """Один ключ у нескольких записей — это неоднозначность, а не выбор."""
    from provenance_standard import source_ref as module

    entries = [
        {"id": "a1", "name": "Синташта"},
        {"id": "a2", "name": "Синташта"},
    ]
    monkeypatch.setattr(module._CATALOG, "file_entries", lambda filename: entries)
    result = resolve_source_ref("ARCHAEOLOGY.json:синташта:location")
    assert result.status is SourceRefStatus.AMBIGUOUS
    assert result.candidates
    assert result.source_object is None, "при неоднозначности выбирать нельзя"


# ── 3. Границы контракта ─────────────────────────────────────────────


def test_resolution_does_not_confirm_claim():
    """Разрешение ссылки не подтверждает утверждение."""
    resolved = resolve_source_ref("book:chunk_p_0009_93b8b29e9d48")
    assert resolved.resolved
    assert resolved.confirms_claim is False


def test_missing_source_does_not_confirm_claim():
    assert resolve_source_ref("book:chunk_missing_0000").confirms_claim is False


def test_resolver_does_not_change_saved_references():
    """Резолвер читает данные и ничего в них не меняет."""
    from provenance_standard import source_ref as module

    before = {
        path.name: path.stat().st_mtime
        for path in (
            module.KNOWLEDGE_DIR / "enriched_chunks.json",
            module.KNOWLEDGE_DIR / "AUTHOR_INTENT.json",
            module.KNOWLEDGE_DIR / "ARCHAEOLOGY.json",
        )
        if path.exists()
    }
    resolve_source_ref("book:chunk_p_0009_93b8b29e9d48")
    resolve_source_ref("author_intent:ai_peshera_uedinenie_001")
    resolve_source_ref("ARCHAEOLOGY.json:аркаим:facts.area")
    after = {
        path.name: path.stat().st_mtime
        for path in (
            module.KNOWLEDGE_DIR / "enriched_chunks.json",
            module.KNOWLEDGE_DIR / "AUTHOR_INTENT.json",
            module.KNOWLEDGE_DIR / "ARCHAEOLOGY.json",
        )
        if path.exists()
    }
    assert before == after


def test_result_is_stable():
    """Повторное разрешение даёт тот же результат."""
    first = resolve_source_ref("ARCHAEOLOGY.json:аркаим:facts.area")
    second = resolve_source_ref("ARCHAEOLOGY.json:аркаим:facts.area")
    assert first.status is second.status
    assert first.path == second.path
    assert first.fragment == second.fragment
