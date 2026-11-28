# -*- coding: utf-8 -*-
"""Граница допуска на пути выдачи: Knowledge Core → Dialogue → voice_prompt.

Защищаемое свойство: значения ``admissibility`` из единой модели происхождения
доходят до слоя выдачи и **используются**, а не теряются. Без этого защитное
правило адаптера остаётся гарантией данных, но не гарантией ответа.

Политика согласуется с уже принятой в проекте (условие «не смешивать
происхождение»):material не удаляется и не скрывается — он понижается в
приоритете и получает явную метку. ``NOT_ADMISSIBLE`` нельзя подать как
подтверждение; ``CONDITIONAL`` — только с оговоркой.
"""

from __future__ import annotations


from core.services.knowledge_core_context import (
    _extract_claims,
    admissibility_label,
    project_dialogue_facts,
    render_dialogue_facts_block,
)

QUESTION = "Как устроены стены Аркаима?"
LAYER_TEXT = "Аркаим — укреплённое поселение, стены и дворы."


def _card(claims: list[dict]) -> dict:
    return {"sources": [{"source_name": "archaeology", "claims": claims}]}


def test_extract_claims_carries_admissibility_and_verification() -> None:
    """Оси не теряются: они переходят из карточки в контекст."""
    card = _card(
        [
            {
                "text": "Двойное кольцо стен",
                "source_ref": "ARCHAEOLOGY.json:arkaim",
                "provenance": {"category": "EXTERNAL_SOURCE"},
                "axes": {"admissibility": "NOT_ADMISSIBLE", "verification": "UNVERIFIED"},
            }
        ]
    )
    claim = _extract_claims(card, "archaeology")[0]

    assert claim["admissibility"] == "NOT_ADMISSIBLE"
    assert claim["verification"] == "UNVERIFIED"
    assert claim["provenance"] == {"category": "EXTERNAL_SOURCE"}, "provenance переносится без изменений"


def test_extract_claims_without_axes_stays_compatible() -> None:
    """Карточка без осей (старые данные) не получает пустых полей и не ломается."""
    card = _card([{"text": "текст", "source_ref": "book:chunk_1", "provenance": {"category": "AUTHOR_CANON"}}])
    claim = _extract_claims(card, "archaeology")[0]

    assert "admissibility" not in claim
    assert "verification" not in claim
    assert claim["text"] == "текст"


def test_extract_claims_never_invents_admissibility() -> None:
    """Пустое или мусорное значение оси не превращается в допуск."""
    card = _card(
        [
            {"text": "а", "axes": {"admissibility": ""}},
            {"text": "б", "axes": {"admissibility": None}},
            {"text": "в", "axes": "не словарь"},
            {"text": "г", "axes": {"admissibility": "   "}},
        ]
    )
    claims = _extract_claims(card, "archaeology")

    assert all("admissibility" not in c for c in claims), [c for c in claims]


def test_projection_keeps_admissibility_on_fact() -> None:
    contexts = [
        {
            "entity_id": "arkaim",
            "entity_name": "Аркаим",
            "archaeology_claims": [{"text": "стены Аркаима", "provenance": {"category": "EXTERNAL_SOURCE"}, "admissibility": "NOT_ADMISSIBLE"}],
        }
    ]
    facts = project_dialogue_facts(contexts, question=QUESTION, layer_text=LAYER_TEXT)

    assert facts, "факт отобран"
    assert facts[0]["admissibility"] == "NOT_ADMISSIBLE"


def test_projection_does_not_hide_not_admissible() -> None:
    """Неподтверждённое не удаляется — та же политика, что и у меток категорий."""
    contexts = [
        {
            "entity_id": "arkaim",
            "entity_name": "Аркаим",
            "archaeology_claims": [{"text": "стены Аркаима", "provenance": {}, "admissibility": "NOT_ADMISSIBLE"}],
        }
    ]
    facts = project_dialogue_facts(contexts, question=QUESTION, layer_text=LAYER_TEXT)

    assert len(facts) == 1
    assert "стены Аркаима" in render_dialogue_facts_block(facts)


def test_projection_prefers_admissible_at_equal_relevance() -> None:
    """При равной релевантности опора идёт выше неподтверждённого."""
    contexts = [
        {
            "entity_id": "arkaim",
            "entity_name": "Аркаим",
            "archaeology_claims": [
                {"text": "стены Аркаима не подтверждены", "provenance": {}, "admissibility": "NOT_ADMISSIBLE"},
                {"text": "стены Аркаима описаны в раскопках", "provenance": {}, "admissibility": "ADMISSIBLE"},
            ],
        }
    ]
    facts = project_dialogue_facts(contexts, question=QUESTION, layer_text=LAYER_TEXT)

    assert len(facts) == 2
    assert facts[0]["relevance"] == facts[1]["relevance"], "проверяется именно допуск, а не разная релевантность"
    assert facts[0]["admissibility"] == "ADMISSIBLE", f"порядок нарушен: {[f['admissibility'] for f in facts]}"


def test_projection_limits_take_admissible_first() -> None:
    """Когда фактов больше лимита, отсекается наименее опираемое, а не наоборот.

    Тексты заведомо равнорелевантны вопросу (разные слова только внутри
    предложения), чтобы проверялся именно допуск, а не пересечение стемов.
    """
    claims = [
        {"text": "стены Аркаима слева", "provenance": {}, "admissibility": "NOT_ADMISSIBLE"},
        {"text": "стены Аркаима справа", "provenance": {}, "admissibility": "CONDITIONAL"},
        {"text": "стены Аркаима сверху", "provenance": {}, "admissibility": "ADMISSIBLE"},
    ]
    contexts = [{"entity_id": "arkaim", "entity_name": "Аркаим", "archaeology_claims": claims}]

    facts = project_dialogue_facts(contexts, question=QUESTION, layer_text=LAYER_TEXT, max_facts=2)

    assert [f["admissibility"] for f in facts] == ["ADMISSIBLE", "CONDITIONAL"], f"порядок по допуску нарушен: {[f['admissibility'] for f in facts]}"


def test_projection_relevance_still_wins_over_admissibility() -> None:
    """Релевантность остаётся первичной: допуск не протаскивает посторонний текст."""
    contexts = [
        {
            "entity_id": "arkaim",
            "entity_name": "Аркаим",
            "archaeology_claims": [
                {"text": "керамика и кострища", "provenance": {}, "admissibility": "ADMISSIBLE"},
                {"text": "стены Аркаима описаны в раскопках", "provenance": {}, "admissibility": "NOT_ADMISSIBLE"},
            ],
        }
    ]
    facts = project_dialogue_facts(contexts, question=QUESTION, layer_text=LAYER_TEXT)

    assert facts[0]["text"] == "стены Аркаима описаны в раскопках", "допуск не должен вытеснять релевантный материал"


def test_projection_without_axes_is_not_punished() -> None:
    """Факт без осей не опускается ниже NOT_ADMISSIBLE и не поднимается выше ADMISSIBLE."""
    contexts = [
        {
            "entity_id": "arkaim",
            "entity_name": "Аркаим",
            "archaeology_claims": [
                {"text": "стены Аркаима запрещены", "provenance": {}, "admissibility": "NOT_ADMISSIBLE"},
                {"text": "стены Аркаима без осей", "provenance": {}},
            ],
        }
    ]
    facts = project_dialogue_facts(contexts, question=QUESTION, layer_text=LAYER_TEXT)

    assert facts[0]["text"] == "стены Аркаима без осей"
    assert "admissibility" not in facts[0]


def test_render_block_marks_not_admissible() -> None:
    facts = [{"entity": "Аркаим", "text": "стены Аркаима", "provenance": {"category": "EXTERNAL_SOURCE"}, "admissibility": "NOT_ADMISSIBLE", "relevance": 3}]
    block = render_dialogue_facts_block(facts)

    assert "[внешний источник]" in block, "метка категории сохранена"
    assert "нельзя использовать как подтверждение" in block
    assert "Материал с меткой «нельзя использовать как подтверждение»" in block, "правило допуска добавлено"


def test_render_block_marks_conditional() -> None:
    facts = [{"entity": "Аркаим", "text": "стены Аркаима", "provenance": {"category": "HYPOTHESIS"}, "admissibility": "CONDITIONAL", "relevance": 3}]
    block = render_dialogue_facts_block(facts)

    assert "условно — только с оговоркой" in block
    assert "только с оговоркой" in block


def test_render_block_admissible_needs_no_caveat() -> None:
    """Полный допуск не получает оговорки — иначе метка обесценивается."""
    facts = [{"entity": "Аркаим", "text": "стены Аркаима", "provenance": {"category": "AUTHOR_CANON"}, "admissibility": "ADMISSIBLE", "relevance": 3}]
    block = render_dialogue_facts_block(facts)

    assert "нельзя использовать как подтверждение" not in block
    assert "условно" not in block
    assert "- [канон книги] стены Аркаима (сущность: Аркаим)" in block


def test_render_block_without_axes_is_unchanged() -> None:
    """Обратная совместимость: старые факты рендерятся ровно как раньше."""
    facts = [
        {"entity": "Аркаим", "text": "стены Аркаима", "provenance": {"category": "HYPOTHESIS"}, "relevance": 2},
    ]
    block = render_dialogue_facts_block(facts)

    assert block.splitlines()[1] == "- [гипотеза] стены Аркаима (сущность: Аркаим)"
    assert "ПРАВИЛА ДОПОЛНИТЕЛЬНЫХ МАТЕРИАЛОВ:" in block
    assert "Материал с меткой «нельзя использовать" not in block


def test_admissibility_label_values() -> None:
    assert admissibility_label("NOT_ADMISSIBLE") == "нельзя использовать как подтверждение"
    assert admissibility_label("CONDITIONAL") == "условно — только с оговоркой"
    assert admissibility_label("ADMISSIBLE") == "ADMISSIBLE", "полный допуск не переводится в оговорку"
    assert admissibility_label("") == ""
    assert admissibility_label(None) == ""
    assert admissibility_label("MYSTERY") == "MYSTERY", "неизвестное значение не подменяется"


def test_unknown_admissibility_is_not_silently_upgraded() -> None:
    """Неизвестная метка допуска попадает в блок как есть, а не как разрешение."""
    contexts = [
        {"entity_id": "arkaim", "entity_name": "Аркаим", "archaeology_claims": [{"text": "стены Аркаима", "provenance": {}, "admissibility": "MYSTERY"}]}
    ]
    facts = project_dialogue_facts(contexts, question=QUESTION, layer_text=LAYER_TEXT)
    block = render_dialogue_facts_block(facts)

    assert "MYSTERY" in block
    assert "нельзя использовать как подтверждение" not in block
    assert facts[0]["admissibility"] == "MYSTERY"
