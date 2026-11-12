"""Модели данных World Development.

Единая запись на элемент мира с полным происхождением и историей решений.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class ProvenanceCategory(str, Enum):
    """Уровень происхождения отдельного утверждения внутри элемента.

    SOURCE — прямое содержание книги.
    AUTHOR_INTENT — авторская смысловая основа, указание или ограничение.
    Это не цитата из книги и не автоматически SOURCE. Имеет собственное
    происхождение и историю авторского задания.
    INFERRED — обоснованный вывод из имеющихся источников.
    HYPOTHESIS — предположение, требующее проверки.
    DEVELOPED — новое творческое содержание, созданное в процессе развития мира.

    AUTHOR-APPROVED — не категория provenance, а статус авторского решения
    (хранится в AuthorDecision.action).
    """

    SOURCE = "SOURCE"
    AUTHOR_INTENT = "AUTHOR_INTENT"
    INFERRED = "INFERRED"
    HYPOTHESIS = "HYPOTHESIS"
    DEVELOPED = "DEVELOPED"


class ElementType(str, Enum):
    """Тип элемента мира."""

    PERSON = "PERSON"
    PLACE = "PLACE"
    EVENT = "EVENT"
    ARTIFACT = "ARTIFACT"
    IMAGE = "IMAGE"
    CONCEPT = "CONCEPT"


class VerificationStatus(str, Enum):
    """Честное состояние подтверждения утверждения.

    Отличается от ProvenanceCategory: provenance отвечает на вопрос
    «откуда взялось утверждение», verification_status — на вопрос
    «подтверждено ли оно источником».

    SUPPORTED — установлено подтверждение конкретного утверждения.
    PARTIAL — подтверждена только часть утверждения.
    UNVERIFIED — достаточного подтверждения нет.
    CONFLICT — найдено противоречие.
    NOT_APPLICABLE — проверка неприменима к этому утверждению.
    """

    SUPPORTED = "SUPPORTED"
    PARTIAL = "PARTIAL"
    UNVERIFIED = "UNVERIFIED"
    CONFLICT = "CONFLICT"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class ClaimKind(str, Enum):
    """Природа утверждения — не смешивать с происхождением.

    ENTITY — утверждение называет самостоятельный объект мира.
    ATTRIBUTE — утверждение фиксирует характеристику объекта
    (например, «безмятежна» — признак фигуры, а не отдельная сущность).
    RELATION — утверждение фиксирует связь между объектами.

    Provenance отвечает на вопрос «откуда взялось», ClaimKind — на вопрос
    «что именно утверждается». Признак, упомянутый в абзаце книги, не
    становится самостоятельным элементом мира только потому, что слово
    найдено в тексте.
    """

    ENTITY = "ENTITY"
    ATTRIBUTE = "ATTRIBUTE"
    RELATION = "RELATION"


class Claim(BaseModel):
    """Одно утверждение внутри элемента мира с собственным происхождением.

    Каждое утверждение несёт свою категорию provenance — это позволяет
    различать, что подтверждено книгой, что выведено, что гипотетично и
    что создано творчески, даже в рамках одного элемента.
    """

    id: str = Field(default_factory=lambda: f"claim_{uuid4().hex[:8]}")
    text: str
    provenance: ProvenanceCategory
    kind: ClaimKind = ClaimKind.ENTITY
    """Природа утверждения: сущность, характеристика или связь."""
    confidence: float = Field(ge=0.0, le=1.0, default=0.7)
    source_ref: str = ""
    """Ссылка на источник: «scene:chapter_1:paragraph_3», «book:entity:hero» и т.д."""
    notes: Optional[str] = None
    evidence_span: Optional[str] = None
    """Точный опорный фрагмент (слово или выражение), на котором держится связь.

    Для SOURCE — дословный фрагмент абзаца книги. Для INFERRED — фрагмент
    сцены, из которой сделан вывод. Хранится отдельно от notes, чтобы
    связь можно было восстановить машинно, а не разбором текста."""
    evidence_scope: Optional[str] = None
    """Что именно подтверждает опорный фрагмент и чего он не подтверждает."""
    evidence_basis: Optional[str] = None
    """Явное основание вывода для INFERRED — что именно выведено из материала.

    Ссылка на сцену сама по себе основанием не является: основание —
    это конкретный аргумент, по которому утверждение следует из материала."""
    verification_status: VerificationStatus = VerificationStatus.NOT_APPLICABLE
    """Состояние подтверждения утверждения (см. VerificationStatus)."""
    owner_element_id: Optional[str] = None
    """Назначенный автором владелец — только для утверждений ATTRIBUTE.

    Это отдельный слой, а не часть доказательства: назначение владельца
    **не меняет** ни якорь, ни границу, ни статус проверки. Принадлежность
    признака к объекту остаётся авторским решением и не становится
    утверждением книги.
    """
    owner_basis: Optional[str] = None
    """Почему автор считает владельцем именно этот элемент."""
    owner_decided_at: Optional[str] = None
    """Когда владелец был назначен (ISO 8601)."""
    owner_decided_by: Optional[str] = None
    """Кем назначен."""


class SourceScene(BaseModel):
    """Исходная сцена или фрагмент, из которого элемент был раскрыт."""

    chapter: Optional[str] = None
    paragraph: Optional[str] = None
    text: str
    source: str = "book"
    """Происхождение сцены: «book», «screenplay», «user_input» и т.д."""


class AuthorDecision(BaseModel):
    """Авторское решение об элементе (редактирование / принятие / отклонение)."""

    version: int
    action: str
    """«propose», «edit», «accept», «reject», «modify»."""
    by: str = "author"
    at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    note: Optional[str] = None


class WorldDevelopmentElement(BaseModel):
    """Одна запись разработанного элемента мира — единый источник Truth для WD.

    Хранится в изолированном контуре core/OS_DATA/world_development/.
    Не меняет исходную книгу, канон или World Model.
    """

    id: str = Field(default_factory=lambda: f"wd_{uuid4().hex[:12]}")
    type: ElementType
    name: str
    source_scene: SourceScene
    author_constraints: list[str] = Field(default_factory=list)
    """Ссылки на авторские намерения (author_intent:<id>).

    Текст намерения хранится только в AUTHOR_INTENT.json — здесь только связь,
    чтобы не создавать второй источник истины. Например:
    ``author_intent:ai_peshera_uedinenie_001``."""
    claims: list[Claim] = Field(default_factory=list)
    """Утверждения элемента, каждое с собственным provenance."""
    links: list[dict] = Field(default_factory=list)
    """Связи с другими элементами мира: [{element_id, relation, notes}]."""
    version: int = 1
    status: str = "proposed"
    """«proposed», «accepted», «rejected», «modified»."""
    decisions: list[AuthorDecision] = Field(default_factory=list)
    """История авторских решений и версий."""
    usage_in_works: list[dict] = Field(default_factory=list)
    """Произведения и истории, в которых элемент используется."""
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def add_claim(self, claim: Claim) -> None:
        self.claims.append(claim)
        self._touch()

    def add_author_constraint(self, ref: str) -> None:
        """Добавить ссылку на авторское намерение (author_intent:<id>)."""
        if ref and ref not in self.author_constraints:
            self.author_constraints.append(ref)
            self._touch()

    def add_link(self, element_id: str, relation: str, notes: str = "") -> None:
        self.links.append(
            {"element_id": element_id, "relation": relation, "notes": notes}
        )
        self._touch()

    def record_decision(
        self,
        action: str,
        by: str = "author",
        note: Optional[str] = None,
    ) -> AuthorDecision:
        """Записать авторское решение и инкрементировать версию."""
        self.version += 1
        decision = AuthorDecision(
            version=self.version,
            action=action,
            by=by,
            note=note,
        )
        self.decisions.append(decision)
        self.status = (
            "accepted" if action == "accept" else "rejected" if action == "reject" else "modified"
        )
        self._touch()
        return decision

    def _touch(self) -> None:
        self.updated_at = datetime.now(tz=timezone.utc)

    def claims_by_provenance(self, category: ProvenanceCategory) -> list[Claim]:
        return [c for c in self.claims if c.provenance == category]

    def claims_by_kind(self, kind: ClaimKind) -> list[Claim]:
        return [c for c in self.claims if c.kind == kind]

    def nature(self) -> ClaimKind:
        """Природа элемента: сущность, характеристика или связь.

        Определяется по утверждениям: если все утверждения элемента —
        характеристики, то и элемент является характеристикой, а не
        самостоятельным объектом мира. Смешанный элемент (например, фигура
        с характеристиками) остаётся сущностью.
        """
        if not self.claims:
            return ClaimKind.ENTITY
        kinds = {c.kind for c in self.claims}
        if kinds == {ClaimKind.ATTRIBUTE}:
            return ClaimKind.ATTRIBUTE
        if kinds == {ClaimKind.RELATION}:
            return ClaimKind.RELATION
        return ClaimKind.ENTITY

    def to_summary(self) -> dict:
        return {
            "id": self.id,
            "type": self.type.value,
            "name": self.name,
            "status": self.status,
            "version": self.version,
            "claims_count": len(self.claims),
            "links_count": len(self.links),
            "author_constraints_count": len(self.author_constraints),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
