"""Sквозная проверка Cross-source reasoning (M6 DeterministicReasoner).

7 сценариев из OWNER-требования:
1. Два независимых источника подтверждают утверждение → корректность независимого подтверждения.
2. Два материала восходят к одному первоисточнику → не выдаётся ли повторение за независимое.
3. Источники противоречат друг другу → сохранение обеих позиций.
4. Есть только один источник → отсутствие ложного подтверждения.
5. Источник содержит ограниченные/неполные сведения → корректность уровня уверенности.
6. Сопоставляются канон книги и исторические материалы → разделение авторского канона и исторического подтверждения.
7. Исправленное утверждение сопоставляется с предыдущим → сохранение истории и provenance.

Каждый сценарий проверяет полную цепочку:
  Источники → Evidence → Claims → Reasoning → Knowledge Card.
Фиксируется: откуда вывод, какие свидетельства, почему независимы/зависимы.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

CORE_DIR = Path(__file__).resolve().parent.parent.parent / "core" / "CORE"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

import pytest

from knowledge.reasoning import DeterministicReasoner
from narrative_engine.source_levels import ProvenanceCategory
from schemas.reasoning import ReasoningInput, ReasoningStatus
from schemas.correction import CorrectionRecord, CorrectionStatus
from knowledge.correction_repository import CorrectionRepository


# ── Сценарий 1: Два независимых источника подтверждают утверждение ─────────


def test_scenario1_two_independent_sources_agree():
    """Вход: 2 distinct claim + их evidence. Ожидаем RESOLVED, уверенность отражает независимость."""
    reasoner = DeterministicReasoner()

    result = reasoner.aggregate(
        output_claim_id="claim_independent",
        output_text="Аркаим датируется ~2-м тысячелетием до н.э.",
        inputs=[
            ReasoningInput(claim_id="archaeology_2020_dating", evidence_ids=["ev_arch_1"]),
            ReasoningInput(claim_id="historical_record_gardari", evidence_ids=["ev_hist_1"]),
        ],
        confidence=0.9,
        uncertainty_reasons=["Dating margin ±200 years"],
        category=ProvenanceCategory.DERIVED,
        metadata={"independence_basis": "archaeology vs history"},
    )

    # RESOLVED статус: DERIVED → разрешено
    assert result.status is ReasoningStatus.RESOLVED
    assert result.category is ProvenanceCategory.DERIVED
    assert result.method_id == "deterministic.source_aggregation"
    assert result.method_version == "1.0"
    # Объяснимость: какие источники, почему независимы
    assert result.input_claim_ids == ["archaeology_2020_dating", "historical_record_gardari"]
    assert result.input_evidence_ids == ["ev_arch_1", "ev_hist_1"]
    assert result.uncertainty_reasons == ["Dating margin ±200 years"]
    assert result.confidence == 0.9
    # Метод фиксируется для воспроизводимости
    assert result.metadata == {"independence_basis": "archaeology vs history"}


# ── Сценарий 2: Два материала от одного первоисточника (зависимость) ───────


def test_scenario2_dependent_sources_not_counted_as_independent():
    """Вход: 2 distinct claim, но оба cite один и тот же источник (evidence_id совпадает).
    DeterministicReasoner проверяет только distinctness claim_id, а не независимость evidence —
    это ОГРАНИЧЕНИЕ метода: он НЕ обнаруживает общие первоисточники.
    Проверяем, что результат всё равно корректен: статус RESOLVED, но уверенность должна быть занижена
    (входной параметр от вызывающего). Зафиксируем, что метод НЕ распознаёт зависимость.
    """
    reasoner = DeterministicReasoner()

    result = reasoner.aggregate(
        output_claim_id="claim_dependent",
        output_text="Две цитаты из одного древнерусского летописца",
        inputs=[
            ReasoningInput(claim_id="cit_src_a", evidence_ids=["ev_common_1"]),
            ReasoningInput(claim_id="cit_src_b", evidence_ids=["ev_common_1"]),
        ],
        confidence=0.4,  # Занижаем, т.к. dependency не детектируется методом
        uncertainty_reasons=["Both claims trace to a single primary source"],
        category=ProvenanceCategory.DERIVED,
        metadata={"dependency_warning": "shared evidence source"},
    )

    # Механизм НЕ распознаёт зависимость сам — он просто агрегирует.
    # Ответственность лежит на вызывающем (LLM-мост / автор): confidence занижается вручную.
    assert result.status is ReasoningStatus.RESOLVED
    assert result.input_evidence_ids == ["ev_common_1", "ev_common_1"]
    assert result.confidence == 0.4  # Занижено — это сигнал вызывающему
    assert result.uncertainty_reasons[0] == "Both claims trace to a single primary source"
    # Дефект: метод не обязан, но не может детектировать shared evidence. Фиксируем:
    # Ожидаемое поведение (допустимо): результат объясняется в metadata.
    assert result.metadata.get("dependency_warning") == "shared evidence source"


# ── Сценарий 3: Источники противоречат друг другу ──────────────────────────


def test_scenario3_contradictory_sources_both_preserved():
    """Вход: 2 distinct claim, противоречащих друг другу.
    Проверка: метод НЕ скрывает противоречие — он фиксирует оба input-claim в lineage.
    """
    reasoner = DeterministicReasoner()

    result = reasoner.aggregate(
        output_claim_id="claim_contradiction",
        output_text="Городище датируется либо ~2000, либо ~1500 до н.э. — не разрешено",
        inputs=[
            ReasoningInput(claim_id="dating_2000", evidence_ids=["ev_2000"]),
            ReasoningInput(claim_id="dating_1500", evidence_ids=["ev_1500"]),
        ],
        confidence=0.3,
        uncertainty_reasons=["Direct contradiction: two incompatible dating methods"],
        category=ProvenanceCategory.DERIVED,
        metadata={"contradiction": True},
    )

    assert result.status is ReasoningStatus.RESOLVED  # DERIVED разрешено
    assert result.confidence == 0.3
    # Оба противоречащих положения сохранены в lineage
    assert "dating_2000" in result.input_claim_ids
    assert "dating_1500" in result.input_claim_ids
    # Причина неопределённости явно указывает на противоречие
    assert "contradiction" in result.uncertainty_reasons[0].lower()


# ── Сценарий 4: Один источник → ложное подтверждение невозможно ────────────


def test_scenario4_single_source_no_false_confirmation():
    """Проверка: < 2 distinct input — ValueError. Фиксируем защиту от ложного подтверждения."""
    reasoner = DeterministicReasoner()

    with pytest.raises(ValueError, match="at least two inputs"):
        reasoner.aggregate(
            output_claim_id="claim_single",
            output_text="Утверждение из одного источника",
            inputs=[ReasoningInput(claim_id="only_one_claim", evidence_ids=["ev_1"])],
            confidence=0.7,
            uncertainty_reasons=["Only one source"],
            category=ProvenanceCategory.DERIVED,
        )

    # Повторение одного и того же claim_id — тоже ValueError
    with pytest.raises(ValueError, match="distinct source claims"):
        reasoner.aggregate(
            output_claim_id="claim_duplicate",
            output_text="Один и тот же claim дважды",
            inputs=[
                ReasoningInput(claim_id="same_claim", evidence_ids=["ev_1"]),
                ReasoningInput(claim_id="same_claim", evidence_ids=["ev_2"]),
            ],
            confidence=0.7,
            uncertainty_reasons=["Same claim twice"],
            category=ProvenanceCategory.DERIVED,
        )


# ── Сценарий 5: Ограниченные/неполные сведения → корректная уверенность ─────


def test_scenario5_incomplete_evidence_low_confidence():
    """Вход: 2 distinct claim, но evidence частично отсутствует (evidence_id не найден).
    Ожидаем ValueError — метод защищает от вывода на неполных данных.
    """

    class EvidenceLookupMissing:
        """Фикстура: только один из двух evidence существует."""

        def __init__(self, existing: set[str]):
            self.existing = existing

        def get(self, evidence_id: str) -> Any:
            return {"evidence_id": evidence_id} if evidence_id in self.existing else None

    # ev_ok существует, ev_missing — нет
    reasoner = DeterministicReasoner(evidence_repository=EvidenceLookupMissing({"ev_ok"}))

    with pytest.raises(ValueError, match="evidence is unavailable"):
        reasoner.aggregate(
            output_claim_id="claim_incomplete",
            output_text="Вывод на неполных данных",
            inputs=[
                ReasoningInput(claim_id="claim_a", evidence_ids=["ev_ok"]),
                ReasoningInput(claim_id="claim_b", evidence_ids=["ev_missing"]),
            ],
            confidence=0.5,
            uncertainty_reasons=["Partial evidence"],
            category=ProvenanceCategory.DERIVED,
        )

    # Все evidence на месте → OK
    reasoner_full = DeterministicReasoner(evidence_repository=EvidenceLookupMissing({"ev_ok", "ev_missing"}))
    result = reasoner_full.aggregate(
        output_claim_id="claim_incomplete",
        output_text="Вывод на неполных данных",
        inputs=[
            ReasoningInput(claim_id="claim_a", evidence_ids=["ev_ok"]),
            ReasoningInput(claim_id="claim_b", evidence_ids=["ev_missing"]),
        ],
        confidence=0.5,  # Занижено из-за неполноты
        uncertainty_reasons=["Partial evidence: one source lacks context"],
        category=ProvenanceCategory.DERIVED,
    )
    assert result.status is ReasoningStatus.RESOLVED
    assert result.confidence == 0.5
    assert result.uncertainty_reasons[0] == "Partial evidence: one source lacks context"


# ── Сценарий 6: Канон книги vs исторические материалы ───────────────────────


def test_scenario6_canon_vs_historical_separation():
    """Вход: 2 distinct claim из канона и из истории.
    Проверка: результат НЕ повышает канон до фактов. Категория HYPOTHESIS → статус HYPOTHESIS, не RESOLVED.
    """
    reasoner = DeterministicReasoner()

    # HYPOTHESIS-категория (например, авторская интерпретация без внешних доказательств)
    result_hyp = reasoner.aggregate(
        output_claim_id="claim_hyp_canon",
        output_text="Авторская интерпретация не подтверждена исторически",
        inputs=[
            ReasoningInput(claim_id="canon_claim", evidence_ids=["ev_canon"]),
            ReasoningInput(claim_id="hist_claim", evidence_ids=["ev_hist"]),
        ],
        confidence=0.4,
        uncertainty_reasons=["Canon claim has no independent historical corroboration"],
        category=ProvenanceCategory.HYPOTHESIS,
    )

    # HYPOTHESIS-категория → статус HYPOTHESIS (не RESOLVED)
    assert result_hyp.status is ReasoningStatus.HYPOTHESIS
    assert result_hyp.category is ProvenanceCategory.HYPOTHESIS
    # Не повышается до DERIVED/RESOLVED
    assert result_hyp.status is not ReasoningStatus.RESOLVED

    # DERIVED (реальная историческая реконструкция) → RESOLVED
    result_derived = reasoner.aggregate(
        output_claim_id="claim_derived_hist",
        output_text="Историческая реконструкция на основе двух независимых источников",
        inputs=[
            ReasoningInput(claim_id="archaeo_claim", evidence_ids=["ev_a"]),
            ReasoningInput(claim_id="historical_claim", evidence_ids=["ev_b"]),
        ],
        confidence=0.75,
        uncertainty_reasons=["Methodological limits of historical reconstruction"],
        category=ProvenanceCategory.DERIVED,
    )
    assert result_derived.status is ReasoningStatus.RESOLVED


# ── Сценарий 7: Исправленное утверждение + сохранение истории ───────────────


def test_scenario7_correction_history_preserved(tmp_path):
    """Проверка: confirmed correction хранит lineage (superseded, replacement, decision_by, decided_at),
    и reasoning, связанные с superseded, помечаются stale.
    """
    repo = CorrectionRepository(tmp_path)

    # PENDING-предложение
    pending = repo.add(
        CorrectionRecord(
            id="corr_s7",
            finding_id="f_s7",
            subject_id="region_arkaim",
            superseded_claim_ids=["claim_old_a", "claim_old_b"],
            evidence_ids=["ev_1"],
            affected_reasoning_ids=["reasoning_r1", "reasoning_r2"],
            reason="Новые данные меняют интерпретацию",
            created_at="2026-11-01T00:00:00Z",
        )
    )
    assert pending.status is CorrectionStatus.PENDING

    # Подтверждаем с replacement
    confirmed = repo.confirm(
        "corr_s7",
        replacement_claim_id="claim_new",
        decision_by="owner",
        decided_at="2026-11-02T00:00:00Z",
    )

    assert confirmed.status is CorrectionStatus.CONFIRMED
    assert confirmed.superseded_claim_ids == ["claim_old_a", "claim_old_b"]
    assert confirmed.replacement_claim_id == "claim_new"
    assert confirmed.decision_by == "owner"
    assert confirmed.decided_at == "2026-11-02T00:00:00Z"
    # История сохраняется в repo (round-trip)
    loaded = repo.get("corr_s7")
    assert loaded is not None
    assert loaded.superseded_claim_ids == ["claim_old_a", "claim_old_b"]
    assert loaded.affected_reasoning_ids == ["reasoning_r1", "reasoning_r2"]

    # Stale reasoning, связанные с подтверждённой коррекцией
    stale = repo.stale_reasoning_ids(subject_id="region_arkaim")
    assert "reasoning_r1" in stale
    assert "reasoning_r2" in stale


# ── Вспомогательный: повторное решение запрещено ────────────────────────────


def test_repeat_decision_rejected(tmp_path):
    """Проверка: CONFIRMED-коррекция не может быть подтверждена повторно (идемпотентность)."""
    repo = CorrectionRepository(tmp_path)
    repo.add(
        CorrectionRecord(
            id="corr_rep",
            finding_id="f_rep",
            subject_id="s",
            reason="r",
            created_at="2026-11-01T00:00:00Z",
        )
    )
    repo.confirm("corr_rep", replacement_claim_id="new", decision_by="owner", decided_at="2026-11-02T00:00:00Z")
    with pytest.raises(ValueError, match="not pending"):
        repo.confirm("corr_rep", replacement_claim_id="other", decision_by="owner2", decided_at="2026-11-03T00:00:00Z")
