"""Авторская разметка владельцев характеристик.

Разметка — это **решение автора**, а не вывод машины. Механизм различает:

- **подсказки** — кандидаты, найденные в тексте рядом с признаком; они
  показываются автору и никогда не сохраняются как решение;
- **решение** — что автор выбрал (или оставил без владельца), с основанием,
  датой и именем принявшего решение.

Правило, которое механизм обязан соблюдать: назначение владельца **не
меняет** доказательство. Якорь, граница, основание вывода и статус проверки
остаются ровно теми, какими были.

Пилот хранится в ``core/CORE/world_development/pilot/owners.json`` — рядом с
кодом и под Git: размеченный набор должен быть версионируемым, чтобы его
можно было проверить и измерить.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

PILOT_DIR = Path(__file__).resolve().parent / "pilot"
PILOT_FILE = PILOT_DIR / "owners.json"


class OwnerDecision(BaseModel):
    """Решение автора по владельцу характеристики."""

    owner_element_id: Optional[str] = None
    """Назначенный владелец; ``None`` — решение «оставить без владельца»."""
    basis: str = ""
    """Основание решения: почему этот элемент (или отсутствие владельца)."""
    decided_at: Optional[str] = None
    """Когда принято решение (ISO 8601)."""
    decided_by: str = "owner"
    """Кем принято решение."""
    decided: bool = False
    """Было ли решение принято вовсе."""

    def describe(self) -> str:
        if not self.decided:
            return "решение не принято"
        if not self.owner_element_id:
            return "оставлено без владельца"
        return f"владелец: {self.owner_element_id}"


class OwnerItem(BaseModel):
    """Одна характеристика пилота: фрагмент, граница, подсказки, решение."""

    id: str
    characteristic: str
    """Название характеристики."""
    anchor: str
    """Точный фрагмент книги, на котором держится характеристика."""
    paragraph_ref: str
    paragraph_id: str
    chapter_id: str = ""
    sentence: str = ""
    """Предложение книги, в котором употреблён фрагмент."""
    evidence_scope: str = ""
    """Граница доказательства: что подтверждает и чего не подтверждает."""
    suggestions: list[str] = Field(default_factory=list)
    """Подсказки — элементы, найденные рядом. Не решения."""
    suggestion_note: str = ""
    """Почему подсказки такие (или почему их нет)."""
    decision: OwnerDecision = Field(default_factory=OwnerDecision)


class PilotStore:
    """Хранилище пилота разметки."""

    def __init__(self, path: Optional[Path] = None):
        self.path = path or PILOT_FILE

    def load(self) -> list[OwnerItem]:
        if not self.path.exists():
            return []
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        items = raw.get("items", raw) if isinstance(raw, dict) else raw
        return [OwnerItem(**item) for item in items]

    def save(self, items: list[OwnerItem]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "updated_at": datetime.now(tz=timezone.utc).isoformat(),
            "items": [item.model_dump(mode="json") for item in items],
        }
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def item(self, item_id: str) -> Optional[OwnerItem]:
        for item in self.load():
            if item.id == item_id:
                return item
        return None

    def decide(
        self,
        item_id: str,
        *,
        owner_element_id: Optional[str] = None,
        basis: str = "",
        decided_by: str = "owner",
    ) -> OwnerItem:
        """Сохранить решение автора по одному пункту пилота."""
        items = self.load()
        for item in items:
            if item.id != item_id:
                continue
            item.decision = OwnerDecision(
                owner_element_id=owner_element_id or None,
                basis=basis or "",
                decided_at=datetime.now(tz=timezone.utc).isoformat(),
                decided_by=decided_by,
                decided=True,
            )
            self.save(items)
            return item
        raise KeyError(f"Пункт пилота не найден: {item_id}")

    def cancel(self, item_id: str) -> OwnerItem:
        """Отменить решение: пункт снова без владельца."""
        return self.decide(item_id, owner_element_id=None, basis="")


__all__ = ["OwnerDecision", "OwnerItem", "PILOT_FILE", "PilotStore"]
