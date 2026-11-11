# -*- coding: utf-8 -*-
"""
World Development — регрессионные тесты этапа D.

Покрытие:
- SOURCE присваивается только при точном совпадении с абзацем книги;
- SOURCE прикрепляется только к элементам, чей опорный фрагмент реально
  есть в этом абзаце (никаких «все фрагменты — всем элементам»);
- при неустановленной связи показывается недостаточность доказательств,
  а не подтверждённое происхождение;
- сцена из нескольких абзацев даёт отдельные SOURCE-утверждения на каждый;
- пересказ, изменённый символ и произвольный текст SOURCE не получают;
- различие ё/е и лишних пробелов совпадению не мешает;
- текст SOURCE — буквальный текст абзаца книги, а не сцена и не пересказ;
- извлекаются значимые объекты мира, а не отдельные слова сцены;
- шумовые слова не становятся элементами, реальные сущности и образы
  не теряются;
- AUTHOR_INTENT хранится в AUTHOR_INTENT.json и не смешивается с SOURCE;
- элемент World Development хранит ссылку на намерение, а не его текст;
- ссылка разрешается в исходную запись намерения;
- связь и утверждения переживают пересоздание хранилища (персистентность);
- семантический детектор ловит подмену Учителя жрецами.
"""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "core" / "CORE"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from world_development import author_intent as ai  # noqa: E402
from world_development.consistency import _semantic_conflict  # noqa: E402
from world_development.extractor import (  # noqa: E402
    _find_book_source,
    extract_from_scene,
)
from world_development.models import ProvenanceCategory  # noqa: E402
from world_development.store import WorldDevelopmentStore  # noqa: E402

BOOK_DOC = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"
INTENT_ID = "ai_peshera_uedinenie_001"

#: Слова, которые не должны становиться самостоятельными элементами.
NOISE_WORDS = {
    "давно", "очень", "уйдя", "пределы", "состоянии", "тело",
    "нашло", "приют", "этом", "уединенном", "земной", "суеты", "месте",
    "сидящая", "глубине", "была", "пределов",
}


@pytest.fixture(scope="module")
def book_paragraphs() -> dict:
    with open(BOOK_DOC, encoding="utf-8") as f:
        doc = json.load(f)
    return {p["id"]: p for p in doc["content"]["paragraphs"]}


@pytest.fixture(scope="module")
def scene(book_paragraphs: dict) -> str:
    """Сцена из двух абзацев книги: фигура в пещере."""
    return book_paragraphs["p_0009"]["text"] + " " + book_paragraphs["p_0010"]["text"]


def _source_claims(result) -> list:
    return [
        c
        for element in result.all_elements()
        for c in element.claims
        if c.provenance == ProvenanceCategory.SOURCE
    ]


def _source_refs_of(element) -> set:
    return {c.source_ref for c in element.claims if c.provenance == ProvenanceCategory.SOURCE}


def _names(result) -> set:
    return {e.name.lower() for e in result.all_elements()}


# ── SOURCE: только при точном совпадении ────────────────────────


def test_exact_single_paragraph_gives_source(book_paragraphs: dict):
    result = extract_from_scene(book_paragraphs["p_0010"]["text"], chapter="ch_01", paragraph="p_0010")
    refs = {c.source_ref for c in _source_claims(result)}
    assert "book:chapter_ch_01:p_0010" in refs


def test_composite_scene_covers_both_paragraphs(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    refs = {c.source_ref for c in _source_claims(result)}
    assert refs == {"book:chapter_ch_01:p_0009", "book:chapter_ch_01:p_0010"}


def test_source_attached_only_to_confirming_elements(scene: str):
    """SOURCE не прикрепляется ко всем элементам сцены подряд."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    by_name = {e.name: e for e in result.all_elements()}

    cave = by_name["Пещера"]
    assert _source_refs_of(cave) == {"book:chapter_ch_01:p_0009"}, "«Пещера» есть только в p_0009"

    space = by_name["Пространство"]
    assert _source_refs_of(space) == {"book:chapter_ch_01:p_0010"}, "«Пространство» есть только в p_0010"

    for element in result.all_elements():
        assert len(_source_refs_of(element)) <= 1, f"у «{element.name}» лишние SOURCE"


def test_source_text_is_literal_book_text(scene: str, book_paragraphs: dict):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    literals = {book_paragraphs["p_0009"]["text"], book_paragraphs["p_0010"]["text"]}
    claims = _source_claims(result)
    assert claims, "ожидались SOURCE-утверждения"
    for claim in claims:
        assert claim.text in literals, "SOURCE должен быть буквальным текстом книги"


def test_source_ref_points_to_own_paragraph(scene: str, book_paragraphs: dict):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    by_ref = {
        "book:chapter_ch_01:p_0009": book_paragraphs["p_0009"]["text"],
        "book:chapter_ch_01:p_0010": book_paragraphs["p_0010"]["text"],
    }
    for claim in _source_claims(result):
        assert claim.source_ref in by_ref
        assert claim.text == by_ref[claim.source_ref]


def test_paraphrase_gets_no_source():
    paraphrase = "Давным-давно он покинул обычный мир и укрылся в тихом месте, где ничто не тревожило его покой."
    assert _find_book_source(paraphrase) == []
    result = extract_from_scene(paraphrase)
    assert _source_claims(result) == []


def test_changed_character_gets_no_source(book_paragraphs: dict):
    changed = book_paragraphs["p_0010"]["text"].replace("приют", "приютх", 1)
    assert _find_book_source(changed) == []
    assert _source_claims(extract_from_scene(changed)) == []


def test_orthography_difference_still_matches(book_paragraphs: dict):
    """ё/е и лишние пробелы не мешают точному совпадению."""
    text = book_paragraphs["p_0010"]["text"].replace("изменённом", "измененном")
    matches = _find_book_source(text)
    assert [m["id"] for m in matches] == ["p_0010"]


def test_arbitrary_text_gets_no_source():
    arbitrary = "Пещера была полна золота и жрецы приносили дары."
    assert _find_book_source(arbitrary) == []
    assert _source_claims(extract_from_scene(arbitrary)) == []


def test_inferred_meta_claims_present_without_source():
    result = extract_from_scene("Пещера была полна золота и жрецы приносили дары.")
    assert result.all_elements()
    for element in result.all_elements():
        inferred = element.claims_by_provenance(ProvenanceCategory.INFERRED)
        assert inferred, "мета-утверждение должно носить уровень INFERRED"


def test_insufficient_evidence_is_reported():
    """Нет подтверждения — значит нет SOURCE, а есть явное указание на это."""
    result = extract_from_scene("Пещера была полна золота и жрецы приносили дары.")
    for element in result.all_elements():
        assert _source_refs_of(element) == set()
        notes = " ".join(c.notes or "" for c in element.claims)
        assert "не подтверждено" in notes


# ── Извлечение значимых объектов, а не отдельных слов ─────────


def test_control_scene_has_no_noise_elements(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    names = _names(result)
    for noise in NOISE_WORDS:
        assert noise not in names, f"шумовое слово «{noise}» стало элементом"


def test_control_scene_expected_elements(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    names = _names(result)
    assert "пещера" in names
    assert "фигура" in names
    assert "каменное изваяние" in names


def test_control_scene_covers_all_categories(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    types = {e.type.value for e in result.all_elements()}
    assert "PERSON" in types
    assert "PLACE" in types
    assert "IMAGE" in types
    assert "CONCEPT" in types


def test_control_scene_is_compact(scene: str):
    """Сцена из двух абзацев не должна давать десятки элементов."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    assert len(result.all_elements()) <= 12


def test_other_chapters_keep_real_entities(book_paragraphs: dict):
    """Сцены из других глав: имена и места не теряются."""
    cases = [
        ("p_0088", {"велик"}),
        ("p_0494", {"гиперборея"}),
        ("p_0495", {"наставник"}),
        ("p_0698", {"велиусмус"}),
    ]
    for pid, expected in cases:
        result = extract_from_scene(book_paragraphs[pid]["text"])
        names = _names(result)
        for name in expected:
            assert name in names, f"в {pid} потерян элемент «{name}» (получено {sorted(names)})"


def test_comparison_phrase_stays_one_image(book_paragraphs: dict):
    """«словно каменное изваяние» — один образ, а не слово + образ."""
    result = extract_from_scene(book_paragraphs["p_0009"]["text"])
    image_names = {e.name.lower() for e in result.images}
    assert image_names == {"каменное изваяние"}
    assert "каменный" not in _names(result)


# ── AUTHOR_INTENT ───────────────────────────────────────────────


def test_author_intent_record_exists():
    intent = ai.get_intent(INTENT_ID)
    assert intent is not None
    assert intent["text"] == "Пещера — место уединения Учителя"
    assert intent["status"] == "active"
    assert len(intent["author_constraints"]) == 4
    assert intent["decisions"], "у намерения должна быть история решений"


def test_author_intent_scenes_point_to_book_paragraphs(book_paragraphs: dict):
    intent = ai.get_intent(INTENT_ID)
    scenes = intent["related_scenes"]
    assert scenes
    for scene_ref in scenes:
        assert scene_ref["paragraph_id"] in book_paragraphs
        assert scene_ref["text"] == book_paragraphs[scene_ref["paragraph_id"]]["text"]


def test_author_intent_scene_text_spelling():
    """Точность написания в связанных сценах (в т.ч. «изваяние»)."""
    intent = ai.get_intent(INTENT_ID)
    texts = [s["text"] for s in intent["related_scenes"]]
    assert any("изваяние" in t for t in texts)
    assert not any("извяяние" in t for t in texts)
    assert not any("извеяние" in t for t in texts)


def test_author_intent_is_not_source():
    """Extractor не должен выдавать AUTHOR_INTENT как SOURCE."""
    result = extract_from_scene("Пещера была полна золота.")
    for element in result.all_elements():
        assert element.claims_by_provenance(ProvenanceCategory.AUTHOR_INTENT) == []


def test_element_stores_link_not_text(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    cave = next(e for e in result.all_elements() if e.name == "Пещера")
    cave.add_author_constraint(ai.make_ref(INTENT_ID))
    assert cave.author_constraints == [f"author_intent:{INTENT_ID}"]
    intent_text = ai.get_intent(INTENT_ID)["text"]
    assert intent_text not in cave.author_constraints, "текст намерения не должен дублироваться"


def test_link_resolves_to_source_record(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    cave = next(e for e in result.all_elements() if e.name == "Пещера")
    cave.add_author_constraint(ai.make_ref(INTENT_ID))
    resolved = ai.resolve_ref(cave.author_constraints[0])
    assert resolved is not None
    assert resolved["id"] == INTENT_ID
    assert ai.resolve_texts(cave.author_constraints) == [ai.get_intent(INTENT_ID)["text"]]


def test_intents_for_scene_by_book_paragraph(scene: str):
    found = [i["id"] for i in ai.intents_for_scene(scene)]
    assert INTENT_ID in found


# ── Персистентность ─────────────────────────────────────────────


def test_element_persists_with_link_and_claims(scene: str, tmp_path: Path):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    cave = next(e for e in result.all_elements() if e.name == "Пещера")
    cave.add_author_constraint(ai.make_ref(INTENT_ID))

    store = WorldDevelopmentStore(data_dir=tmp_path)
    store.propose_element(cave)

    reloaded = WorldDevelopmentStore(data_dir=tmp_path).get_element(cave.id)
    assert reloaded is not None
    assert reloaded.author_constraints == [f"author_intent:{INTENT_ID}"]
    assert len(reloaded.claims) == len(cave.claims)
    assert _source_refs_of(reloaded) == {"book:chapter_ch_01:p_0009"}


# ── Семантическая защита авторского намерения ──────────────────


def test_priest_substitution_is_detected():
    intent_text = ai.get_intent(INTENT_ID)["text"]
    assert _semantic_conflict("Пещера — место жреческой деятельности", intent_text)
    assert not _semantic_conflict("Назначение места: место уединения и раздумий", intent_text)
