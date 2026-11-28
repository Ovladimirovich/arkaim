"""Единая модель происхождения и доказательств Arkaim.

Шесть **независимых** осей. Ни одна не выводится из другой автоматически,
и словари разных подсистем не сливаются в один список значений.

Оси
---
1. ``origin`` — происхождение: откуда утверждение взялось.
2. ``nature`` — природа: что именно утверждается (сущность, характеристика
   или связь). Это не категория происхождения.
3. ``evidence`` — наличие доказательства: якорь, граница, основание вывода.
4. ``verification`` — состояние проверки конкретного утверждения.
5. ``confidence`` — оценка уверенности. Не заменяет доказательство.
6. ``admissibility`` — можно ли опираться на утверждение как на
   подтверждённое знание.

Правила (зафиксированы владельцем 2026-11-12)
---------------------------------------------
1. ``SOURCE`` — утверждение подтверждается конкретным фрагментом
   первоисточника.
2. ``AUTHOR_INTENT`` — авторское намерение хранится отдельно и не подменяет
   текст книги.
3. ``INFERRED`` / ``DERIVED`` — вывод, для которого требуется явное основание.
4. ``HYPOTHESIS`` — предположение, не подтверждённое источником.
5. ``DEVELOPED`` — творческое развитие, не становящееся каноном автоматически.
6. ``ATTRIBUTE`` — природа утверждения, а не категория происхождения.
7. ``verification`` — состояние проверки, независимое от происхождения.
8. ``confidence`` — оценка уверенности, не замена доказательству.

Соответствие словарей
---------------------
Два словаря проекта (``world_development`` и ``narrative_engine``) **не
сливаются**. Таблица ниже фиксирует, какие значения legacy-системы могут
соответствовать значению нашей оси и — обязательно — чем они различаются.
Один и тот же факт может иметь разное происхождение и разную надёжность.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from pydantic import BaseModel


class OriginAxis(str, Enum):
    """Ось 1. Происхождение утверждения — откуда оно взялось."""

    SOURCE = "SOURCE"
    """Подтверждается конкретным фрагментом первоисточника."""

    AUTHOR_INTENT = "AUTHOR_INTENT"
    """Авторское намерение. Хранится отдельно и не подменяет текст книги."""

    INFERRED = "INFERRED"
    """Вывод, для которого требуется явное основание."""

    HYPOTHESIS = "HYPOTHESIS"
    """Предположение, не подтверждённое источником."""

    DEVELOPED = "DEVELOPED"
    """Творческое развитие; не становится каноном автоматически."""


class NatureAxis(str, Enum):
    """Ось 2. Природа утверждения — что именно утверждается.

    Это не категория происхождения: `ATTRIBUTE` нельзя положить в ось
    происхождения.
    """

    ENTITY = "ENTITY"
    """Утверждение называет самостоятельный объект."""

    ATTRIBUTE = "ATTRIBUTE"
    """Утверждение фиксирует характеристику объекта."""

    RELATION = "RELATION"
    """Утверждение фиксирует связь между объектами."""


class VerificationAxis(str, Enum):
    """Ось 4. Состояние проверки конкретного утверждения.

    Независимо от происхождения и от надёжности источника.
    """

    SUPPORTED = "SUPPORTED"
    PARTIAL = "PARTIAL"
    UNVERIFIED = "UNVERIFIED"
    CONFLICT = "CONFLICT"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class AdmissibilityAxis(str, Enum):
    """Ось 6. Допустимость использовать утверждение как подтверждённое знание.

    Отдельная ось: неподтверждённое утверждение не удаляется и не скрывается —
    оно просто не может выдаваться за подтверждение.
    """

    ADMISSIBLE = "ADMISSIBLE"
    """Можно опираться как на подтверждённое знание."""

    CONDITIONAL = "CONDITIONAL"
    """Можно использовать с оговоркой."""

    NOT_ADMISSIBLE = "NOT_ADMISSIBLE"
    """Нельзя использовать как подтверждение."""


@dataclass(frozen=True)
class Correspondence:
    """Соответствие значения нашей оси значениям legacy-словарей.

    ``difference`` обязателен: соответствие — не тождество.
    """

    origin: OriginAxis
    legacy_categories: tuple[str, ...]
    legacy_levels: tuple[str, ...]
    difference: str


CORRESPONDENCE: tuple[Correspondence, ...] = (
    Correspondence(
        OriginAxis.SOURCE,
        ("AUTHOR_CANON",),
        ("CANON",),
        "Не тождество: SOURCE означает проверяемую дословную цитату "
        "первоисточника; AUTHOR_CANON — авторский канон, у которого цитаты "
        "может не быть вовсе.",
    ),
    Correspondence(
        OriginAxis.AUTHOR_INTENT,
        ("AUTHOR_CANON", "AUTHOR_INTERPRETATION"),
        ("AUTHOR_INTERPRETATION",),
        "Не тождество: намерение — указание о том, как понимать, а не "
        "утверждение о мире; в legacy-модели такой роли нет вовсе.",
    ),
    Correspondence(
        OriginAxis.INFERRED,
        ("DERIVED",),
        ("SYSTEM_INTERPRETATION",),
        "Не тождество: DERIVED означает «выведено» и не требует явного "
        "основания; INFERRED требует его. Перевод «выведено» в «выведено с "
        "основанием» — это решение человека, а не словаря.",
    ),
    Correspondence(
        OriginAxis.HYPOTHESIS,
        ("HYPOTHESIS",),
        ("USER_HYPOTHESIS",),
        "Ближайшее соответствие, но не тождество: USER_HYPOTHESIS — гипотеза "
        "пользователя, а не автора.",
    ),
    Correspondence(
        OriginAxis.DEVELOPED,
        ("ARTISTIC_MODEL",),
        ("AUTHOR_INTERPRETATION",),
        "Не тождество: творческое развитие может быть записано как "
        "авторская интерпретация, но автоматически не становится ею.",
    ),
)

#: Отдельно фиксируем различие шкал, которые часто смешивают:
#: `SourceLevel` — надёжность **источника**; `verification` — состояние
#: проверки **конкретного утверждения**. Подменять друг друга нельзя.
SCALE_NOTES = (
    (
        "SourceLevel",
        "надёжность источника (CANON 1.0 … USER_HYPOTHESIS 0.3)",
        "verification",
        "состояние проверки конкретного утверждения",
    ),
    (
        "confidence",
        "оценка уверенности в конкретном утверждении",
        "evidence",
        "наличие якоря, границы и основания",
    ),
)


class StandardClaim(BaseModel):
    """Утверждение в единой модели.

    Это **представление**, а не новое хранилище: существующие записи
    проецируются в эту форму, но не переписываются.
    """

    id: str
    text: str = ""
    origin: Optional[OriginAxis] = None
    """Не определено — если источник происхождения не установлен.

    Отсутствие значения означает «человек ещё не решил», а не «источника нет».
    """
    nature: Optional[NatureAxis] = None
    verification: VerificationAxis = VerificationAxis.NOT_APPLICABLE
    admissibility: AdmissibilityAxis = AdmissibilityAxis.NOT_ADMISSIBLE
    confidence: float = 0.0
    evidence_span: Optional[str] = None
    evidence_scope: Optional[str] = None
    evidence_basis: Optional[str] = None
    source_ref: str = ""
    legacy_category: Optional[str] = None
    """Значение ProvenanceCategory из narrative_engine, если утверждение пришло оттуда."""
    legacy_level: Optional[str] = None
    """Значение SourceLevel из narrative_engine, если утверждение пришло оттуда."""
    subject: str = ""
    """Идентификатор носителя (элемента, записи мира, карточки)."""

    def correspondence(self) -> Optional[Correspondence]:
        """Соответствие значениям legacy-словарей (если origin установлен)."""
        for item in CORRESPONDENCE:
            if item.origin is self.origin:
                return item
        return None


class AxesView(BaseModel):
    """Проекция утверждения на шесть осей — **без повтора** его собственных полей.

    Используется там, где исходная запись уже хранит текст, ссылку на
    источник и идентификатор (например, утверждение карточки знаний):
    представление несёт только оси и значения legacy-словаря, чтобы
    не дублировать данные и не заводить третьего словаря происхождения.

    Пустые значения — честные: отсутствие якоря означает «якоря нет», а не
    «якорь не нужен».
    """

    origin: Optional[OriginAxis] = None
    """Не определено — если источник происхождения не установлен однозначно."""
    nature: Optional[NatureAxis] = None
    """Не определено — если природа утверждения в записи не различается."""
    verification: VerificationAxis = VerificationAxis.NOT_APPLICABLE
    """Состояние проверки. NOT_APPLICABLE — проверка не производилась."""
    admissibility: AdmissibilityAxis = AdmissibilityAxis.NOT_ADMISSIBLE
    """Можно ли опираться на утверждение как на подтверждённое знание."""
    confidence: float = 0.0
    """Оценка уверенности. Не заменяет доказательство."""
    evidence_span: Optional[str] = None
    """Точный опорный фрагмент. None — якоря нет."""
    evidence_scope: Optional[str] = None
    """Граница подтверждения. None — границы не установлено."""
    evidence_basis: Optional[str] = None
    """Основание вывода. None — основание не указано."""
    legacy_category: Optional[str] = None
    """Значение ProvenanceCategory из narrative_engine — как есть."""
    legacy_level: Optional[str] = None
    """Значение SourceLevel из narrative_engine — как есть."""
    notes: str = ""
    """Пояснение проекции: почему ось осталась неопределённой."""

    def correspondence(self) -> Optional[Correspondence]:
        """Соответствие значениям legacy-словарей (если origin установлен)."""
        for item in CORRESPONDENCE:
            if item.origin is self.origin:
                return item
        return None


def missing_supporting_evidence(
    *,
    origin: Optional[OriginAxis] = None,
    evidence_span: Optional[str] = None,
    evidence_basis: Optional[str] = None,
) -> Optional[str]:
    """Какое подтверждающие данные обязательны и при этом отсутствуют.

    ``None`` — достаточные подтверждающие данные присутствуют.

    Обязательное поле зависит от происхождения: прямое утверждение
    (``SOURCE``) опирается на якорь ``evidence_span``; вывод (``INFERRED``) —
    на явное основание ``evidence_basis``. Когда происхождение не
    установлено, достаточно любого из них.

    Это **единственный** источник правила «что считается подтверждением»:
    им пользуются и адаптеры, и валидатор, чтобы не расходиться. Ничто другое
    доказательством истинности не является: ``origin`` и ``nature`` отвечают
    на вопросы «откуда» и «что именно утверждается», ``confidence`` — на
    «насколько уверенно», ``source_ref`` — на «где искать». Уверенность или
    заполненные классификационные оси не подменяют подтверждение.
    """
    span = str(evidence_span or "").strip()
    basis = str(evidence_basis or "").strip()
    if origin is OriginAxis.SOURCE:
        return None if span else "evidence_span"
    if origin is OriginAxis.INFERRED:
        return None if basis else "evidence_basis"
    return None if (span or basis) else "evidence_span или evidence_basis"


def has_supporting_evidence(
    *,
    origin: Optional[OriginAxis] = None,
    evidence_span: Optional[str] = None,
    evidence_basis: Optional[str] = None,
) -> bool:
    """Есть ли подтверждающие данные, достаточные для допуска (см. ``missing_supporting_evidence``)."""
    return (
        missing_supporting_evidence(
            origin=origin, evidence_span=evidence_span, evidence_basis=evidence_basis
        )
        is None
    )


__all__ = [
    "AdmissibilityAxis",
    "AxesView",
    "CORRESPONDENCE",
    "Correspondence",
    "NatureAxis",
    "OriginAxis",
    "SCALE_NOTES",
    "StandardClaim",
    "VerificationAxis",
    "has_supporting_evidence",
    "missing_supporting_evidence",
]
