# -*- coding: utf-8 -*-
"""Проверки безопасного пилота Stage 3 (``scripts/world_model_provenance_pilot.py``).

Все сценарии выполняются на **копии** данных во временном каталоге: основной
``core/CORE/WORLD_MODEL`` не затрагивается, ``--apply`` на нём не запускается.

Проверяется:
- dry-run по умолчанию и отсутствие записи без ``--apply``;
- аддитивность: исходные поля и ``confidence`` сохраняются;
- ``provenance_history`` дополняется, а не перезаписывается;
- повторное применение идемпотентно (файл не переписывается, история не растёт);
- формат JSON: LF, отступ 2, незакрытая кириллица, завершающий перевод строки;
- допустимость берётся из адаптера, а не из копии правила;
- чужие записи файла не затронуты;
- ошибки ввода не приводят к записи.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS = REPO_ROOT / "scripts"
for candidate in (str(SCRIPTS), str(REPO_ROOT / "core" / "CORE")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

import world_model_provenance_pilot as pilot  # noqa: E402


@pytest.fixture
def wm_dir(tmp_path, monkeypatch):
    """Копия World Model: две записи, вторая — «чужая», для проверки неизменности."""
    directory = tmp_path / "WORLD_MODEL"
    directory.mkdir()
    records = [
        {
            "id": "arkaim_settlement",
            "name": "Arkaim",
            "description": "Круговое укреплённое поселение",
            "confidence": 0.8,
            "provenance_category": "EXTERNAL_SOURCE",
            "source_level": "HISTORICAL",
        },
        {
            "id": "hyperborea_palace",
            "name": "Дворец",
            "description": "Другая запись",
            "confidence": 0.5,
        },
    ]
    path = directory / "ARCHITECTURE.json"
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    monkeypatch.setattr(pilot, "WORLD_MODEL_DIR", directory)
    return directory


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _records(path: Path) -> list:
    return json.loads(_read(path))


def test_dry_run_leaves_file_byte_identical(wm_dir):
    """Без ``--apply`` файл не меняется ни на байт."""
    path = wm_dir / "ARCHITECTURE.json"
    before = path.read_bytes()

    assert pilot.main([]) == 0
    assert path.read_bytes() == before


def test_apply_adds_axes_and_preserves_original_fields(wm_dir):
    """Пилот добавляет оси, не удаляя и не меняя существующие поля."""
    path = wm_dir / "ARCHITECTURE.json"
    before = _records(path)[0]

    assert pilot.main(["--apply"]) == 0

    after = _records(path)[0]
    for key, value in before.items():
        assert after.get(key) == value, f"исходное поле {key!r} изменено или потеряно"
    assert after["confidence"] == 0.8, "confidence пилот не трогает"
    assert set(pilot.AXIS_FIELDS) <= set(after), "поля осей добавлены"
    assert after["origin"] is None
    assert after["nature"] == "ENTITY"
    assert after["verification_status"] == "UNVERIFIED"


def test_apply_does_not_leak_rationale_into_record(wm_dir):
    """Служебное обоснование уходит в историю, но не в поля записи."""
    path = wm_dir / "ARCHITECTURE.json"
    pilot.main(["--apply"])
    record = _records(path)[0]

    assert "rationale" not in record
    assert record["provenance_history"][-1]["rationale"]


def test_history_is_appended_not_overwritten(wm_dir):
    """Существовавшая ранее история сохраняется, новая получает следующий номер."""
    path = wm_dir / "ARCHITECTURE.json"
    records = _records(path)
    records[0]["provenance_history"] = [
        {
            "version": 1,
            "at": "2026-11-12T00:00:00Z",
            "decision_origin": "owner",
            "action": "owner_marked_provenance",
            "rationale": "прежнее решение владельца",
            "axes": {"origin": "SOURCE", "nature": "ENTITY", "verification": "PARTIAL", "admissibility": "CONDITIONAL", "confidence": 0.7},
        }
    ]
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    assert pilot.main(["--apply"]) == 0

    history = _records(path)[0]["provenance_history"]
    assert len(history) == 2, "предыдущая запись истории не стёрта"
    assert history[0]["decision_origin"] == "owner"
    assert history[1]["version"] == 2
    assert history[1]["action"] == pilot.HISTORY_ACTION


def test_repeat_apply_is_idempotent(wm_dir):
    """Повторный ``--apply`` не дописывает историю и не переписывает файл."""
    path = wm_dir / "ARCHITECTURE.json"
    pilot.main(["--apply"])
    after_first = path.read_bytes()

    assert pilot.main(["--apply"]) == 0

    assert path.read_bytes() == after_first, "файл переписан без изменений"
    assert len(_records(path)[0]["provenance_history"]) == 1, "история размножена"


def test_output_format_is_lf_indented_and_terminated(wm_dir):
    """Формат записи: LF, отступ 2, живая кириллица, завершающий перевод строки."""
    path = wm_dir / "ARCHITECTURE.json"
    pilot.main(["--apply"])
    raw = path.read_bytes()
    text = raw.decode("utf-8")

    assert b"\r\n" not in raw, "CRLF в JSON противоречит .gitattributes (*.json eol=lf)"
    assert text.endswith("\n"), "нет завершающего перевода строки — шумный diff"
    assert not text.endswith("\n\n")
    assert "\\u" not in text, "кириллица экранируется — файл нечитаем глазами"
    assert '\n  {\n    "id": "arkaim_settlement",' in text, "отступ не соответствует indent=2"


def test_no_temp_file_left_behind(wm_dir):
    """Атомарная запись не оставляет временный файл."""
    path = wm_dir / "ARCHITECTURE.json"
    pilot.main(["--apply"])

    assert not (wm_dir / (path.name + ".tmp")).exists()


def test_other_records_untouched(wm_dir):
    """Чужая запись того же файла остаётся байт-в-байт прежней."""
    path = wm_dir / "ARCHITECTURE.json"
    before_other = _records(path)[1]

    pilot.main(["--apply"])

    assert _records(path)[1] == before_other
    assert len(_records(path)) == 2


def test_admissibility_comes_from_adapter_not_a_copy_of_the_rule(wm_dir, monkeypatch):
    """Заявка ``SUPPORTED`` без evidence не получает допуск даже в пилоте.

    Значение ``admissibility`` в истории снимается через ``from_world_model_record``,
    поэтому защитное правило адаптера действует и здесь — отдельной копии правила
    в скрипте больше нет.
    """
    path = wm_dir / "ARCHITECTURE.json"
    monkeypatch.setitem(
        pilot.PILOT_AXES,
        "arkaim_settlement",
        {
            "origin": None,
            "nature": "ENTITY",
            "verification_status": "SUPPORTED",
            "evidence_span": None,
            "evidence_scope": None,
            "evidence_basis": None,
            "confidence": 0.8,
            "rationale": "проверка согласованности",
        },
    )

    assert pilot.main(["--apply"]) == 0

    record = _records(path)[0]
    assert record["verification_status"] == "SUPPORTED", "декларация записи сохранена как есть"
    history_axes = record["provenance_history"][-1]["axes"]
    assert history_axes["admissibility"] == "CONDITIONAL", "допуск по одной декларации не выдан"


def test_unknown_entity_does_not_write(wm_dir):
    """Неизвестный id — код возврата и отсутствие записи."""
    path = wm_dir / "ARCHITECTURE.json"
    before = path.read_bytes()

    assert pilot.main(["--entity-id", "no_such_record", "--apply"]) == 2
    assert path.read_bytes() == before


def test_broken_json_reports_error_without_writing(wm_dir):
    """Нечитаемый JSON: понятная ошибка, файл не перезаписан."""
    path = wm_dir / "ARCHITECTURE.json"
    path.write_text("{ не json", encoding="utf-8")
    before = path.read_bytes()

    assert pilot.main(["--apply"]) == 3
    assert path.read_bytes() == before


def test_single_object_file_supported(tmp_path, monkeypatch):
    """Файл с одним объектом (не массивом) тоже обрабатывается аддитивно."""
    directory = tmp_path / "WORLD_MODEL"
    directory.mkdir()
    path = directory / "SINGLE.json"
    path.write_text(
        json.dumps({"id": "arkaim_settlement", "description": "запись", "confidence": 0.8}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    monkeypatch.setattr(pilot, "WORLD_MODEL_DIR", directory)

    assert pilot.main(["--apply"]) == 0

    record = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(record, dict)
    assert record["verification_status"] == "UNVERIFIED"
    assert record["confidence"] == 0.8
    assert record["provenance_history"][0]["axes"]["admissibility"] == "NOT_ADMISSIBLE"
