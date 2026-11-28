# -*- coding: utf-8 -*-
"""
World Development — регрессионные тесты этапа D и приёмки этапа E.

Покрытие:
- SOURCE присваивается только при точном совпадении с абзацем книги;
- SOURCE прикрепляется только к элементам, чей опорный фрагмент реально
  есть в этом абзаце (никаких «все фрагменты — всем элементам»);
- у каждого утверждения есть машиночитаемый якорь (evidence_span),
  граница подтверждения (evidence_scope) и честное состояние
  (verification_status);
- при неустановленной связи показывается недостаточность доказательств,
  а не подтверждённое происхождение;
- сцена из нескольких абзацев даёт отдельные SOURCE-утверждения на каждый;
- пересказ, изменённый символ и произвольный текст SOURCE не получают;
- различие ё/е и лишних пробелов совпадению не мешает;
- текст SOURCE — буквальный текст абзаца книги, а не сцена и не пересказ;
- извлекаются значимые объекты мира, а не отдельные слова сцены;
- шумовые слова не становятся элементами, реальные сущности и образы
  не теряются;
- прилагательное «южный» не создаёт элемент «Юг», настоящее имя эпохи
  «Кали Юги» продолжает извлекаться;
- союз «как» сам по себе не порождает образ, корректные сравнения
  («словно …») продолжают извлекаться;
- AUTHOR_INTENT хранится в AUTHOR_INTENT.json и не смешивается с SOURCE;
- элемент World Development хранит ссылку на намерение, а не его текст;
- ссылка разрешается в исходную запись намерения;
- связь, якорь и утверждения переживают пересоздание хранилища;
- семантический детектор ловит подмену Учителя жрецами;
- три уровня знания не смешиваются: SOURCE (текст книги), ATTRIBUTE/RELATION
  (характеристика или связь), INFERRED/DEVELOPED (вывод или развитие);
- слово в книге не доказывает принадлежность признака конкретному объекту;
- у каждого INFERRED-вывода указано явное основание;
- утверждения адресуются составным ключом (element_id, claim_id).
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
    mentions_entity,
)
from world_development.models import (  # noqa: E402
    Claim,
    ClaimKind,
    ProvenanceCategory,
    VerificationStatus,
)
from world_development.store import WorldDevelopmentStore  # noqa: E402

BOOK_DOC = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"
INTENT_ID = "ai_peshera_uedinenie_001"

#: Слова, которые не должны становиться самостоятельными элементами.
NOISE_WORDS = {
    "давно",
    "очень",
    "уйдя",
    "пределы",
    "состоянии",
    "тело",
    "нашло",
    "приют",
    "этом",
    "уединенном",
    "земной",
    "суеты",
    "месте",
    "сидящая",
    "глубине",
    "была",
    "пределов",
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
    return [c for element in result.all_elements() for c in element.claims if c.provenance == ProvenanceCategory.SOURCE]


def _source_refs_of(element) -> set:
    return {c.source_ref for c in element.claims if c.provenance == ProvenanceCategory.SOURCE}


def _names(result) -> set:
    return {e.name.lower() for e in result.all_elements()}


def _element(result, name: str):
    return next(e for e in result.all_elements() if e.name == name)


# ── Сценарий 1. Пещера ─────────────────────────────────────────────


def test_scenario1_cave_anchor_and_limit(book_paragraphs: dict, scene: str):
    """SOURCE — полный абзац p_0009, якорь — «пещеры», свойства фигуры не переносятся."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    cave = _element(result, "Пещера")

    source = [c for c in cave.claims if c.provenance == ProvenanceCategory.SOURCE]
    assert len(source) == 1
    assert source[0].text == book_paragraphs["p_0009"]["text"], "SOURCE должен быть буквальным абзацем"
    assert source[0].source_ref == "book:chapter_ch_01:p_0009"
    assert source[0].evidence_span == "пещеры"
    assert source[0].verification_status == VerificationStatus.SUPPORTED

    spans = {c.evidence_span for c in cave.claims}
    assert "безмятежна" not in spans
    assert "величественна" not in spans
    assert "фигура" not in spans

    scope = source[0].evidence_scope
    assert "Не подтверждает" in scope
    assert "Не переносит на элемент утверждения" in scope


# ── Сценарий 2. Безмятежность ──────────────────────────────────────


def test_scenario2_property_has_own_anchor(scene: str):
    """Свойство подтверждено своим фрагментом, а не соседним объектом."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    calm = _element(result, "Безмятежность")
    source = [c for c in calm.claims if c.provenance == ProvenanceCategory.SOURCE]
    assert len(source) == 1
    assert source[0].evidence_span == "безмятежна"
    assert source[0].source_ref == "book:chapter_ch_01:p_0009"
    assert source[0].verification_status == VerificationStatus.SUPPORTED


# ── Сценарий 3. Пространство ───────────────────────────────────────


def test_scenario3_second_paragraph_own_evidence(book_paragraphs: dict, scene: str):
    """Элемент второго абзаца подтверждён именно своим абзацем."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    space = _element(result, "Пространство")
    source = [c for c in space.claims if c.provenance == ProvenanceCategory.SOURCE]
    assert len(source) == 1
    assert source[0].source_ref == "book:chapter_ch_01:p_0010"
    assert source[0].text == book_paragraphs["p_0010"]["text"]
    assert source[0].evidence_span == "пространства"


# ── Сценарий 4. Составной образ ────────────────────────────────────


def test_scenario4_compound_image_anchor_is_whole_phrase(book_paragraphs: dict):
    """«Каменное изваяние» подтверждено всей фразой, а не одним словом."""
    result = extract_from_scene(book_paragraphs["p_0009"]["text"])
    image = _element(result, "Каменное изваяние")
    source = [c for c in image.claims if c.provenance == ProvenanceCategory.SOURCE]
    assert len(source) == 1
    assert source[0].evidence_span == "каменное изваяние"
    assert source[0].evidence_span in book_paragraphs["p_0009"]["text"].lower()


# ── Сценарий 5. Короткая основа ────────────────────────────────────


def test_scenario5_short_root_not_silently_matched(book_paragraphs: dict):
    """Короткая основа «мир» не объединяется с «мира» — ложного подтверждения нет."""
    genitive = book_paragraphs["p_0346"]["text"]
    assert "мира" in genitive
    result = extract_from_scene(genitive)
    assert "Мир" not in _names(result), "форма «мира» не должна давать элемент «Мир»"

    nominative = book_paragraphs["p_0147"]["text"]
    result2 = extract_from_scene(nominative)
    assert "мир" in _names(result2), "точная форма «мир» должна извлекаться"


# ── Сценарий 6. Ложное совпадение по корню ─────────────────────────


def test_scenario6_adjective_yuzhny_not_place_yug(book_paragraphs: dict):
    """«Южного города» — прилагательное, а не название места «Юг»."""
    for pid in ("p_0093", "p_0421", "p_0556", "p_0561"):
        result = extract_from_scene(book_paragraphs[pid]["text"])
        assert "Юг" not in _names(result), f"в {pid} прилагательное «южный» создало элемент «Юг»"


def test_scenario6_real_epoch_name_still_extracted(book_paragraphs: dict):
    """Настоящие имена эпох «Кали Юги» и «Сати Юги» продолжают извлекаться."""
    cases = [
        ("p_0528", "сати юги"),
        ("p_0529", "кали юги"),
        ("p_0806", "кали юги"),
    ]
    for pid, expected in cases:
        result = extract_from_scene(book_paragraphs[pid]["text"])
        assert expected in _names(result), f"в {pid} потеряно имя «{expected}»"


# ── Сценарий 7. Слово присутствует, смысл не доказан ─────────────


def test_scenario7_word_present_but_meaning_unproven(book_paragraphs: dict):
    """Общее слово даёт элемент, но граница подтверждения это фиксирует."""
    result = extract_from_scene(book_paragraphs["p_0495"]["text"])
    town = _element(result, "Город")
    source = [c for c in town.claims if c.provenance == ProvenanceCategory.SOURCE]
    assert len(source) == 1
    assert source[0].evidence_span == "город"
    scope = source[0].evidence_scope
    assert "Не подтверждает" in scope
    assert "Не переносит на элемент утверждения" in scope


def test_scenario7_comparison_via_kak_is_tentative(book_paragraphs: dict):
    """Сравнение по неоднозначному маркеру «как» не получает подтверждения."""
    result = extract_from_scene(book_paragraphs["p_0197"]["text"])
    images = result.images
    assert images, "настоящее сравнение «как газы отравляют землю» должно извлекаться"
    for image in images:
        for c in image.claims:
            if c.provenance == ProvenanceCategory.SOURCE:
                assert c.verification_status == VerificationStatus.PARTIAL
                assert "не подтверждён" in (c.evidence_scope or "")


def test_scenario7_unambiguous_comparison_is_supported(book_paragraphs: dict):
    """Сравнение по однозначному маркеру «словно» подтверждается полностью."""
    result = extract_from_scene(book_paragraphs["p_0009"]["text"])
    image = _element(result, "Каменное изваяние")
    source = [c for c in image.claims if c.provenance == ProvenanceCategory.SOURCE]
    assert source[0].verification_status == VerificationStatus.SUPPORTED


# ── Сценарий 8. Нет подтверждения ─────────────────────────────────


def test_scenario8_no_false_source_for_paraphrase():
    paraphrase = "Давным-давно он покинул обычный мир и укрылся в тихом месте, где ничто не тревожило его покой."
    result = extract_from_scene(paraphrase)
    assert _source_claims(result) == []
    for element in result.all_elements():
        for c in element.claims:
            assert c.verification_status == VerificationStatus.UNVERIFIED
            assert "не подтверждено" in (c.notes or "") or "не совпадает" in (c.notes or "")


def test_scenario8_element_absent_from_paragraph_is_unverified(book_paragraphs: dict):
    """Элемент, чей якорь отсутствует в найденном абзаце, не получает SOURCE."""
    scene = book_paragraphs["p_0009"]["text"] + " " + book_paragraphs["p_0010"]["text"]
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    for element in result.all_elements():
        for c in element.claims:
            if c.provenance == ProvenanceCategory.SOURCE:
                assert c.evidence_span
                assert c.evidence_span.lower() in c.text.lower()


# ── Сценарий 9. Разделение происхождения ──────────────────────────


def test_scenario9_provenance_levels_are_distinct(scene: str):
    """SOURCE, INFERRED и DEVELOPED различимы по происхождению и статусу."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    cave = _element(result, "Пещера")

    provenances = {c.provenance for c in cave.claims}
    assert ProvenanceCategory.SOURCE in provenances
    assert ProvenanceCategory.INFERRED in provenances

    source = [c for c in cave.claims if c.provenance == ProvenanceCategory.SOURCE]
    inferred = [c for c in cave.claims if c.provenance == ProvenanceCategory.INFERRED]
    assert source[0].verification_status == VerificationStatus.SUPPORTED
    assert inferred[0].verification_status == VerificationStatus.PARTIAL
    assert "не цитата книги" in (inferred[0].evidence_scope or "")

    developed = type(cave)(
        type="CONCEPT",
        name="Проверка",
        source_scene=cave.source_scene,
    )
    developed.add_claim(
        type(cave.claims[0])(
            text="Предложение системы",
            provenance=ProvenanceCategory.DEVELOPED,
            source_ref="system:creative_proposal",
            evidence_scope="Творческое предложение.",
            verification_status=VerificationStatus.NOT_APPLICABLE,
        )
    )
    assert developed.claims_by_provenance(ProvenanceCategory.DEVELOPED)


# ── Сценарий 10. Persistence и сохранность связи ──────────────────


def test_scenario10_anchor_and_link_survive_reload(scene: str, tmp_path: Path):
    """Якорь, статус и ссылка на намерение переживают пересоздание хранилища."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    cave = _element(result, "Пещера")
    cave.add_author_constraint(ai.make_ref(INTENT_ID))

    store = WorldDevelopmentStore(data_dir=tmp_path)
    store.propose_element(cave)

    reloaded = WorldDevelopmentStore(data_dir=tmp_path).get_element(cave.id)
    assert reloaded is not None
    assert reloaded.author_constraints == [f"author_intent:{INTENT_ID}"]
    source = [c for c in reloaded.claims if c.provenance == ProvenanceCategory.SOURCE]
    assert len(source) == 1
    assert source[0].evidence_span == "пещеры"
    assert source[0].verification_status == VerificationStatus.SUPPORTED
    assert source[0].evidence_scope
    assert len(reloaded.claims) == len(cave.claims)


# ── Регрессии этапа D ──────────────────────────────────────────────


def test_exact_single_paragraph_gives_source(book_paragraphs: dict):
    result = extract_from_scene(book_paragraphs["p_0010"]["text"], chapter="ch_01", paragraph="p_0010")
    refs = {c.source_ref for c in _source_claims(result)}
    assert "book:chapter_ch_01:p_0010" in refs


def test_composite_scene_covers_both_paragraphs(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    refs = {c.source_ref for c in _source_claims(result)}
    assert refs == {"book:chapter_ch_01:p_0009", "book:chapter_ch_01:p_0010"}


def test_source_attached_only_to_confirming_elements(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    by_name = {e.name: e for e in result.all_elements()}

    assert _source_refs_of(by_name["Пещера"]) == {"book:chapter_ch_01:p_0009"}
    assert _source_refs_of(by_name["Пространство"]) == {"book:chapter_ch_01:p_0010"}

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
    assert _source_claims(extract_from_scene(paraphrase)) == []


def test_changed_character_gets_no_source(book_paragraphs: dict):
    changed = book_paragraphs["p_0010"]["text"].replace("приют", "приютх", 1)
    assert _find_book_source(changed) == []
    assert _source_claims(extract_from_scene(changed)) == []


def test_orthography_difference_still_matches(book_paragraphs: dict):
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
        assert element.claims_by_provenance(ProvenanceCategory.INFERRED)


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
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    assert len(result.all_elements()) <= 12


def test_other_chapters_keep_real_entities(book_paragraphs: dict):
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
    result = extract_from_scene(book_paragraphs["p_0009"]["text"])
    image_names = {e.name.lower() for e in result.images}
    assert image_names == {"каменное изваяние"}
    assert "каменный" not in _names(result)


def test_conjunction_kak_does_not_create_image(book_paragraphs: dict):
    """Союз «как» сам по себе образом не является."""
    for pid in ("p_0037", "p_0020", "p_0034", "p_0611"):
        result = extract_from_scene(book_paragraphs[pid]["text"])
        assert result.images == [], f"в {pid} союз «как» создал ложный образ"


def test_real_comparisons_still_extracted(book_paragraphs: dict):
    """Настоящие сравнения продолжают извлекаться."""
    assert extract_from_scene(book_paragraphs["p_0009"]["text"]).images
    assert extract_from_scene(book_paragraphs["p_0408"]["text"]).images
    assert extract_from_scene(book_paragraphs["p_0197"]["text"]).images
    assert extract_from_scene(book_paragraphs["p_0664"]["text"]).images


# ── AUTHOR_INTENT ──────────────────────────────────────────────────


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
    result = extract_from_scene("Пещера была полна золота.")
    for element in result.all_elements():
        assert element.claims_by_provenance(ProvenanceCategory.AUTHOR_INTENT) == []


def test_element_stores_link_not_text(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    cave = _element(result, "Пещера")
    cave.add_author_constraint(ai.make_ref(INTENT_ID))
    assert cave.author_constraints == [f"author_intent:{INTENT_ID}"]
    intent_text = ai.get_intent(INTENT_ID)["text"]
    assert intent_text not in cave.author_constraints, "текст намерения не должен дублироваться"


def test_link_resolves_to_source_record(scene: str):
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    cave = _element(result, "Пещера")
    cave.add_author_constraint(ai.make_ref(INTENT_ID))
    resolved = ai.resolve_ref(cave.author_constraints[0])
    assert resolved is not None
    assert resolved["id"] == INTENT_ID
    assert ai.resolve_texts(cave.author_constraints) == [ai.get_intent(INTENT_ID)["text"]]


def test_intents_for_scene_by_book_paragraph(scene: str):
    found = [i["id"] for i in ai.intents_for_scene(scene)]
    assert INTENT_ID in found


# ── Вспомогательное ───────────────────────────────────────────────


def test_mentions_entity_filters_irrelevant_book_quotes():
    assert mentions_entity("Покинувший пещеру Учитель неподвижно сидел", "Пещера")
    assert not mentions_entity("Судороги планеты учащаются", "Пещера")
    assert not mentions_entity("Покинувший пещеру Учитель неподвижно сидел", "Гиперборея")


# ── Семантическая защита авторского намерения ────────────────────


def test_priest_substitution_is_detected():
    intent_text = ai.get_intent(INTENT_ID)["text"]
    assert _semantic_conflict("Пещера — место жреческой деятельности", intent_text)
    assert not _semantic_conflict("Назначение места: место уединения и раздумий", intent_text)


# ── Три уровня знания: SOURCE / ATTRIBUTE-RELATION / INFERRED ──────


def test_claim_kind_separates_attribute_from_entity(scene: str):
    """Признак помечен как характеристика, самостоятельный объект — как сущность."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    by_name = {e.name: e for e in result.all_elements()}

    figure = by_name["Фигура"]
    assert figure.claims
    assert all(c.kind == ClaimKind.ENTITY for c in figure.claims)

    calm = by_name["Безмятежность"]
    assert calm.claims
    assert all(c.kind == ClaimKind.ATTRIBUTE for c in calm.claims)


def test_attribute_scope_does_not_claim_ownership(scene: str):
    """Слово в книге не доказывает, что признак принадлежит конкретному объекту."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    calm = _element(result, "Безмятежность")
    for c in calm.claims:
        scope = c.evidence_scope or ""
        assert "характеристика, а не самостоятельный объект мира" in scope
        assert "Не подтверждает" in scope


def test_element_nature_reflects_claim_kinds(scene: str):
    """Природа элемента выводится из его утверждений."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    by_name = {e.name: e for e in result.all_elements()}
    assert by_name["Безмятежность"].nature() == ClaimKind.ATTRIBUTE
    assert by_name["Фигура"].nature() == ClaimKind.ENTITY
    assert result.images, "ожидался художественный образ"
    assert result.images[0].nature() == ClaimKind.ENTITY


def test_inferred_claim_states_explicit_basis(scene: str):
    """У каждого INFERRED-вывода есть явное основание."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    for element in result.all_elements():
        for c in element.claims:
            if c.provenance == ProvenanceCategory.INFERRED:
                assert c.evidence_basis, f"у «{element.name}» нет основания вывода"


def test_inferred_without_book_match_has_no_established_basis():
    """Ссылка на сцену сама по себе основанием не является."""
    result = extract_from_scene("Пещера была полна золота и жрецы приносили дары.")
    for element in result.all_elements():
        for c in element.claims:
            if c.provenance == ProvenanceCategory.INFERRED:
                assert "не установлено" in (c.evidence_basis or "")
                assert c.verification_status == VerificationStatus.UNVERIFIED


def test_source_claim_keeps_universal_limit(scene: str):
    """Подтверждение одного слова не переносится на другие слова абзаца."""
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    for element in result.all_elements():
        for c in element.claims:
            if c.provenance == ProvenanceCategory.SOURCE:
                assert "Не переносит на элемент утверждения" in (c.evidence_scope or "")


# ── Составной адрес утверждения (element_id, claim_id) ───────────


def test_claim_ref_is_composite_and_unique_per_element():
    """Один и тот же claim_id в разных элементах даёт разные адреса."""
    from core.routes.world_development import _claim_payload

    claim = Claim(text="Текст утверждения", provenance=ProvenanceCategory.SOURCE)
    first = _claim_payload("wd_aaaaaaaaaaaa", claim)
    second = _claim_payload("wd_bbbbbbbbbbbb", claim)

    assert first["claim_ref"] == f"wd_aaaaaaaaaaaa:{claim.id}"
    assert second["claim_ref"] == f"wd_bbbbbbbbbbbb:{claim.id}"
    assert first["claim_ref"] != second["claim_ref"]
    assert first["element_id"] == "wd_aaaaaaaaaaaa"
    assert second["element_id"] == "wd_bbbbbbbbbbbb"


# ── API: уровни, адреса и основание вывода ────────────────────────


@pytest.fixture
def wd_client(tmp_path, monkeypatch):
    """Клиент API World Development на временном хранилище."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from auth import rbac
    from core.routes import world_development as wd_route

    store = WorldDevelopmentStore(data_dir=tmp_path)
    monkeypatch.setattr(wd_route, "_get_store", lambda: store)

    app = FastAPI()
    app.include_router(wd_route.router)

    async def fixed_user() -> dict:
        return {"user_id": "wd-test", "role": "admin", "provider": "test"}

    app.dependency_overrides[rbac.get_current_user] = fixed_user
    return TestClient(app), store


def test_api_returns_kind_nature_and_composite_address(wd_client, scene):
    """Карточка отдаёт природу утверждения и составной адрес."""
    client, store = wd_client
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    element = _element(result, "Пещера")
    store.propose_element(element)

    resp = client.get(f"/book/world-development/elements/{element.id}")
    assert resp.status_code == 200
    data = resp.json()["data"]

    assert data["nature"] == "ENTITY"
    assert data["claims"]
    for c in data["claims"]:
        assert c["element_id"] == element.id
        assert c["claim_ref"] == f"{element.id}:{c['id']}"
        assert c["kind"] in {"ENTITY", "ATTRIBUTE", "RELATION"}


def test_api_history_returns_same_composite_address(wd_client, scene):
    """История отдаёт тот же составной адрес, что и карточка."""
    client, store = wd_client
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    element = _element(result, "Пещера")
    store.propose_element(element)

    resp = client.get(f"/book/world-development/elements/{element.id}/history")
    assert resp.status_code == 200
    for c in resp.json()["data"]["claims"]:
        assert c["claim_ref"] == f"{element.id}:{c['id']}"
        assert c["element_id"] == element.id


def test_api_inferred_without_basis_stays_unverified(wd_client, scene):
    """Вывод без явного основания сохраняется как неподтверждённый."""
    client, store = wd_client
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    element = _element(result, "Пещера")
    store.propose_element(element)

    resp = client.post(
        f"/book/world-development/elements/{element.id}/claims",
        json={
            "text": "Пещера — место уединения Учителя",
            "provenance": "INFERRED",
            "confidence": 0.6,
            "source_ref": "scene:ch_01:p_0009",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert any("основание" in w.lower() for w in body["warnings"])

    stored = store.get_element(element.id)
    last = stored.claims[-1]
    assert last.verification_status == VerificationStatus.UNVERIFIED
    assert last.kind == ClaimKind.ENTITY


def test_api_inferred_with_basis_is_accepted_as_partial(wd_client, scene):
    """Явное основание вывода принимается и сохраняется."""
    client, store = wd_client
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    element = _element(result, "Пещера")
    store.propose_element(element)

    resp = client.post(
        f"/book/world-development/elements/{element.id}/claims",
        json={
            "text": "Фигура находится в пещере",
            "provenance": "INFERRED",
            "kind": "RELATION",
            "confidence": 0.6,
            "source_ref": "scene:ch_01:p_0009",
            "evidence_basis": "В абзаце p_0009 «пещеры» и «фигура» упомянуты вместе.",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["warnings"] == []

    stored = store.get_element(element.id)
    last = stored.claims[-1]
    assert last.kind == ClaimKind.RELATION
    assert last.evidence_basis
    assert last.verification_status == VerificationStatus.PARTIAL


def test_api_rejects_unknown_claim_kind(wd_client, scene):
    """Неизвестная природа утверждения — понятная ошибка, а не молчаливое принятие."""
    client, store = wd_client
    result = extract_from_scene(scene, chapter="ch_01", paragraph="p_0009")
    element = _element(result, "Пещера")
    store.propose_element(element)

    resp = client.post(
        f"/book/world-development/elements/{element.id}/claims",
        json={"text": "Что-то", "provenance": "DEVELOPED", "kind": "НЕИЗВЕСТНО"},
    )
    assert resp.status_code == 400
    assert "природ" in resp.json()["detail"].lower()
