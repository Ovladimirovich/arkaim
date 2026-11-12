"""Единый контур хранения черновиков World Development.

Использует паттерн JsonLifecycleStore (уже применяемый HypothesisStore и
ScenarioStore) — по одной JSON-записи на элемент в
core/OS_DATA/world_development/.

Минимально сложный вариант: не создаёт новую систему хранения, а переиспользует
проверенный механизм suggest-only персистентности с идемпотентностью по
отпечатку (fingerprint) и историей решений.

Черновики НЕ меняют исходную книгу, канон или World Model.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from narrative_engine.lifecycle_store import (
    ACTIVE_STATUSES,
    JsonLifecycleStore,
    LifecycleDecision,
    LifecycleRecord,
    STATUS_ACCEPTED,
    STATUS_PROPOSED,
    STATUS_REJECTED,
    STATUS_SUPERSEDED,
)

from .models import (
    WorldDevelopmentElement,
    Claim,
    ClaimKind,
    SourceScene,
    AuthorDecision,
    ProvenanceCategory,
    ElementType,
)


class WorldDevelopmentStore(JsonLifecycleStore):
    """Хранилище черновиков элементов мира.

    Каждый элемент — одна запись в {data_dir}/world_development/<id>.json.
    Поддерживает propose (создать черновик), accept/reject (решение автора),
    supersede (замена новой версией), get_element / list_elements.
    """

    def __init__(self, data_dir: Optional[Path] = None):
        super().__init__("world_development", data_dir)

    # ── Запись элемента ──────────────────────────────────────────

    def propose_element(
        self,
        element: WorldDevelopmentElement,
        *,
        fingerprint: Optional[str] = None,
    ) -> LifecycleRecord:
        """Положить черновик элемента в хранилище. Решение не принимается.

        Идемпотентность:
          - запись с тем же fingerprint уже есть → возвращаем её;
          - если она ещё proposed, обновляем payload;
          - принятое/отклонённое/заменённое не перезаписывается.
        """
        fp = fingerprint or element.id
        return self.propose(
            record_id=element.id,
            payload=element.model_dump(mode="json"),
            fingerprint=fp,
        )

    # ── Чтение ───────────────────────────────────────────────────

    def get_element(self, record_id: str) -> Optional[WorldDevelopmentElement]:
        record = self.get(record_id)
        if record is None:
            return None
        try:
            return WorldDevelopmentElement(**record.payload)
        except Exception as exc:  # pragma: no cover - защитное чтение
            import logging

            log = logging.getLogger("hermes.world_development.store")
            log.error("wd_element_payload_invalid id=%s error=%s", record_id, exc)
            return None

    def list_elements(
        self,
        status: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[WorldDevelopmentElement]:
        """Список элементов, опционально по статусу."""
        records = self.list(status=status)
        elements: list[WorldDevelopmentElement] = []
        for record in records:
            try:
                elements.append(WorldDevelopmentElement(**record.payload))
            except Exception:
                continue
        if limit is not None:
            elements = elements[:limit]
        return elements

    def list_proposed(self, limit: Optional[int] = None) -> list[WorldDevelopmentElement]:
        return self.list_elements(status=STATUS_PROPOSED, limit=limit)

    def list_accepted(self, limit: Optional[int] = None) -> list[WorldDevelopmentElement]:
        return self.list_elements(status=STATUS_ACCEPTED, limit=limit)

    # ── Решения автора ───────────────────────────────────────────

    def accept_element(
        self,
        record_id: str,
        *,
        by: str = "author",
        note: str = "",
    ) -> LifecycleDecision:
        """Принять элемент в расширенный мир (решение автора).

        Не меняет World Model — только статус в контуре WD.
        Перенос в World Model требует отдельного OWNER-GO.

        Если элемент уже принят — возвращаем информативную ошибку вместо
        скрытого отказа жизненного цикла.
        """
        element = self.get_element(record_id)
        if element and element.status == STATUS_ACCEPTED:
            return LifecycleDecision(ok=False, reason="already_accepted")
        decision = self.accept(record_id, note=note)
        if decision.ok:
            self._apply_decision_to_payload(record_id, "accept", by, note)
        return decision

    def reject_element(
        self,
        record_id: str,
        *,
        by: str = "author",
        note: str = "",
    ) -> LifecycleDecision:
        """Отклонить элемент, сохранив как историю.

        Если элемент уже отклонён — возвращаем информативную ошибку.
        """
        element = self.get_element(record_id)
        if element and element.status == STATUS_REJECTED:
            return LifecycleDecision(ok=False, reason="already_rejected")
        decision = self.reject(record_id, reason=note or "rejected_by_human")
        if decision.ok:
            self._apply_decision_to_payload(record_id, "reject", by, note)
        return decision

    def modify_element(
        self,
        record_id: str,
        *,
        by: str = "author",
        note: str = "",
    ) -> LifecycleDecision:
        """Пометить элемент изменённым (новая версия черновика).

        Статус на уровне store остаётся proposed; изменения фиксируются
        внутри payload (версия, история решений).
        """
        self._apply_decision_to_payload(record_id, "modify", by, note)
        return LifecycleDecision(ok=True, reason="modified")

    def supersede_element(
        self,
        record_id: str,
        *,
        superseded_by: str,
        by: str = "author",
        note: str = "",
    ) -> LifecycleDecision:
        """Заменить элемент новой версией, исходная сохраняется как история."""
        return self.supersede(
            record_id,
            superseded_by=superseded_by,
            reason=note or "superseded",
        )

    # ── Внутреннее ───────────────────────────────────────────────

    def _apply_decision_to_payload(
        self,
        record_id: str,
        action: str,
        by: str,
        note: str,
    ) -> None:
        """Обновить payload элемента: добавить AuthorDecision, инкрементировать версию.

        Пишет напрямую в файл (миную propose), потому что propose не
        перезаписывает уже принятые/отклонённые записи (идемпотентность).
        """
        element = self.get_element(record_id)
        if element is None:
            return
        element.record_decision(action=action, by=by, note=note)
        existing = self.get(record_id)
        if existing is not None:
            existing.payload = element.model_dump(mode="json")
            self._write(existing)

    def count(self, status: Optional[str] = None) -> int:
        return len(self.list_elements(status=status))

    def assign_claim_owner(
        self,
        element_id: str,
        claim_id: str,
        *,
        owner_element_id: Optional[str] = None,
        basis: str = "",
        by: str = "owner",
    ) -> WorldDevelopmentElement:
        """Назначить владельца признака.

        Назначение — отдельный слой: поля доказательства (якорь, граница,
        основание вывода, статус проверки) не меняются. Решение попадает в
        историю элемента.
        """
        from datetime import datetime, timezone

        element = self.get_element(element_id)
        if element is None:
            raise KeyError(f"Элемент не найден: {element_id}")
        claim = next((c for c in element.claims if c.id == claim_id), None)
        if claim is None:
            raise KeyError(f"Утверждение не найдено: ({element_id}, {claim_id})")
        if claim.kind != ClaimKind.ATTRIBUTE:
            raise ValueError(
                "Владелец назначается только признаку (kind=ATTRIBUTE)"
            )
        claim.owner_element_id = owner_element_id or None
        claim.owner_basis = basis or None
        claim.owner_decided_at = datetime.now(tz=timezone.utc).isoformat()
        claim.owner_decided_by = by
        element.record_decision(
            "modify",
            by=by,
            note=(
                f"Назначен владелец признака: {owner_element_id or 'оставлено без владельца'}"
                + (f" (основание: {basis})" if basis else "")
            ),
        )
        self.propose_element(element)
        return element

    def clear_claim_owner(
        self,
        element_id: str,
        claim_id: str,
        *,
        by: str = "owner",
    ) -> WorldDevelopmentElement:
        """Отменить назначение владельца: признак снова без владельца."""
        return self.assign_claim_owner(
            element_id, claim_id, owner_element_id=None, basis="", by=by
        )

    def record_status(self, record_id: str) -> Optional[str]:
        """Состояние жизненного цикла записи.

        Состояние записи и поле ``status`` внутри payload — разные вещи:
        запись может быть выведена из активного контура (``rejected``,
        ``superseded``), при этом её содержимое сохранено без изменений.
        """
        record = self.get(record_id)
        return record.status if record is not None else None

    def list_active_elements(self, limit: Optional[int] = None) -> list[WorldDevelopmentElement]:
        """Элементы активного контура (proposed, accepted).

        Выведенные из оборота записи (``rejected``, ``superseded``) в список
        не попадают, но остаются на диске вместе с историей.
        """
        records = [r for r in self.list() if r.status in ACTIVE_STATUSES]
        elements: list[WorldDevelopmentElement] = []
        for record in records:
            try:
                elements.append(WorldDevelopmentElement(**record.payload))
            except Exception:
                continue
        if limit is not None:
            elements = elements[:limit]
        return elements

    def record_path(self, record_id: str) -> Path:
        """Путь к файлу записи.

        Нужен для безопасной записи: скрипт исправлений делает резервную
        копию файла и заменяет его атомарно, поэтому должен знать точный путь.
        """
        return self._dir / f"{record_id}.json"


__all__ = [
    "WorldDevelopmentStore",
    "WorldDevelopmentElement",
    "Claim",
    "SourceScene",
    "AuthorDecision",
    "ProvenanceCategory",
    "ElementType",
    "STATUS_PROPOSED",
    "STATUS_ACCEPTED",
    "STATUS_REJECTED",
    "STATUS_SUPERSEDED",
    "ACTIVE_STATUSES",
    "LifecycleDecision",
]
