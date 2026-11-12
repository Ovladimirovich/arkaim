"""Cross-source Knowledge Card aggregation with claim-level provenance."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from narrative_engine.source_levels import (
    SOURCE_CATEGORY_DEFAULT_LEVEL,
    ProvenanceCategory,
    ProvenanceTag,
    SourceLevel,
)

from narrative_engine.provenance.unified_claim import UnifiedClaim

from knowledge_expansion.provenance_gate import item_is_unverified

from provenance_standard.adapters import aggregate_axes, from_card_claim
from provenance_standard.axes import AdmissibilityAxis, VerificationAxis
from provenance_standard.subject_match import SubjectMatch, match_subject
from narrative_engine.provenance.claim import CanonClaim

from .models import (
    KnowledgeCard,
    CardClaim,
    ContradictionNote,
    SourceAggregation,
    CardMetadata,
)

log = logging.getLogger("hermes.knowledge_card")

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent.parent / "KNOWLEDGE"
_NOT_FOUND_NOTE = "Сущность не найдена ни в одной системе"

#: Каноническая карта «категория → уровень источника».
#: Раньше здесь была локальная копия без UNKNOWN/ARTISTIC_MODEL/FUTURE_EXTRAPOLATION —
#: она молча ломалась на этих категориях. Используется общий словарь проекта.
_CATEGORY_TO_LEVEL = SOURCE_CATEGORY_DEFAULT_LEVEL

#: Падежные окончания, отбрасываемые от названия сущности при поиске
#: упоминания: «пещера» → «пещер», «учитель» → «учител», «гиперборея» →
#: «гиперборе». Окончание отбрасывается, только если от названия остаётся
#: не меньше пяти букв: иначе основа неотличима от другого слова.
_MENTION_ENDINGS = (
    "ами", "ями", "ому", "ему", "ыми", "ими", "ого", "его", "ах", "ях",
    "ов", "ев", "ая", "яя", "ое", "ее", "ый", "ий", "ой", "ей", "ом", "ем",
    "ам", "ям", "ь", "а", "я", "ы", "и", "у", "ю", "е", "о",
)

#: Окончания, которыми настоящее слово может продолжать основу.
#: «пещер» + «ы» = «пещеры»; «пещер» + «к» («пещерка») — нет, поэтому
#: «пещерка» не будет принято за упоминание пещеры.
_MENTION_SUFFIXES = (
    "ами", "ями", "ому", "ему", "ыми", "ими", "ого", "его", "ах", "ях",
    "ов", "ев", "ая", "яя", "ое", "ее", "ый", "ий", "ой", "ей", "ом", "ем",
    "ам", "ям", "а", "ы", "и", "у", "ю", "е", "о", "ь", "",
)

#: Минимальная длина основы, при которой отбрасывание окончания безопасно.
_MENTION_MIN_STEM = 5


def _slug(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9а-яА-Я]+", "_", str(value or "").strip().lower()).strip(
        "_"
    )
    return value or "unknown"


def _normal(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _mention_stem(name: str) -> str:
    """Основа названия для поиска упоминания: «пещера» → «пещер»."""
    word = _normal(name)
    if " " in word or len(word) < _MENTION_MIN_STEM:
        return word
    for ending in _MENTION_ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= _MENTION_MIN_STEM:
            return word[: len(word) - len(ending)]
    return word


def _mention_pattern(name: str) -> re.Pattern | None:
    """Регулярное выражение упоминания названия сущности в тексте абзаца.

    Однословные длинные названия ищутся по основе с допустимыми падежными
    окончаниями; короткие — целиком. Совпадение внутри слова («пещерка»
    для «пещеры») не допускается.

    Многословные названия ищутся **по значимым словам**: «Космический
    импульс» в книге звучит и как «импульс», искать только точную фразу
    значило бы терять законные упоминания. Слова короче пяти букв
    значимыми не считаются — иначе совпадение стало бы слишком широким.
    """
    word = _normal(name)
    if not word:
        return None
    if " " in word:
        parts = [part for part in word.split() if len(part) >= _MENTION_MIN_STEM]
        if not parts:
            # Значимых слов нет — ищем название целиком, без рекурсии.
            return re.compile(
                r"(?<![\w])" + re.escape(word) + r"(?![\w])",
                re.IGNORECASE | re.UNICODE,
            )
        alternatives = []
        for part in parts:
            pattern = _mention_pattern(part)
            if pattern:
                alternatives.append(pattern.pattern)
        if not alternatives:
            return None
        return re.compile(
            r"(?:" + "|".join(alternatives) + r")", re.IGNORECASE | re.UNICODE
        )
    if len(word) < _MENTION_MIN_STEM:
        return re.compile(r"(?<![\w])" + re.escape(word), re.IGNORECASE | re.UNICODE)
    stem = _mention_stem(word)
    suffix = "(?:" + "|".join(re.escape(s) for s in _MENTION_SUFFIXES) + ")"
    return re.compile(
        r"(?<![\w])" + re.escape(stem) + suffix + r"(?![\w])",
        re.IGNORECASE | re.UNICODE,
)

def _parse_category(
    value: Any,
    default: ProvenanceCategory = ProvenanceCategory.EXTERNAL_SOURCE,
) -> ProvenanceCategory:
    text = str(value or "").strip().upper()
    try:
        return ProvenanceCategory(text)
    except ValueError:
        return default


def _claim_view(
    value: Any,
    default_category: ProvenanceCategory,
    default_confidence: float,
) -> tuple[str, ProvenanceCategory, float, str]:
    """Нормализовать claim к виду (текст, категория, уверенность, заметки).

    Поддерживаются обе формы:
      - объект с индивидуальным ``provenance_category`` / ``status`` / ``confidence``;
      - «плоская» строка (legacy) — берётся категория и уверенность по умолчанию.

    Форма с индивидуальной категорией приоритетна: статус достоверности claim'а
    не должен зависеть от блоковой метки сайта.
    """
    if isinstance(value, dict):
        text = str(value.get("text") or "")
        category = _parse_category(
            value.get("provenance_category") or value.get("provenance"),
            default_category,
        )
        try:
            confidence = float(value.get("confidence"))
        except (TypeError, ValueError):
            confidence = default_confidence
        return text, category, confidence, str(value.get("notes") or "")
    if isinstance(value, (list, tuple, set)):
        return (
            ", ".join(str(item) for item in value),
            default_category,
            default_confidence,
            "",
        )
    return str(value or ""), default_category, default_confidence, ""


def _tag(
    category: ProvenanceCategory,
    confidence: float = 0.7,
    *,
    source_title: str | None = None,
    notes: str | None = None,
) -> ProvenanceTag:
    return ProvenanceTag(
        source_level=_CATEGORY_TO_LEVEL[category],
        category=category,
        source_title=source_title,
        confidence=max(0.0, min(1.0, float(confidence))),
        notes=notes,
    )


class KnowledgeCardBuilder:
    """Builds a card while preserving each claim's provenance."""

    def __init__(self) -> None:
        self._world_engine: Any = None
        self._retriever: Any = None
        self._retriever_initialized = False

        self._json_cache: dict[str, tuple[float, Any]] = {}

    def _engine(self) -> Any:
        if self._world_engine is None:
            try:
                from narrative_engine.world_engine import get_world_engine

                engine = get_world_engine()
                engine.initialize()
                self._world_engine = engine
            except Exception:
                log.exception("knowledge_card_world_engine_failed")
                self._world_engine = False
        return self._world_engine or None

    def _retriever_or_none(self) -> Any:
        if not self._retriever_initialized:
            self._retriever_initialized = True
            try:
                from intelligence.retriever import BookRetriever

                self._retriever = BookRetriever()
            except Exception:
                log.exception("knowledge_card_retriever_failed")
                self._retriever = None
        return self._retriever

    @staticmethod
    def _iter_list(data: Any, *keys: str) -> Iterable[dict[str, Any]]:
        """Записи знания из контейнера, кроме непроверенных кандидатов.

        LLM-кандидат (``requires_author_review``) не должен попадать в
        карточку как факт: карточка — читательский интерфейс, а кандидат
        ещё не принят автором. Фильтр общий для всех источников карточек.
        """
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and not item_is_unverified(item):
                    yield item
            return
        if not isinstance(data, dict):
            return
        for key in keys:
            items = data.get(key)
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict) and not item_is_unverified(item, data):
                        yield item

    @staticmethod
    def _root_category(data: Any, default: ProvenanceCategory) -> ProvenanceCategory:
        if isinstance(data, dict):
            metadata = data.get("_provenance_metadata")
            if isinstance(metadata, dict):
                return _parse_category(metadata.get("category"), default)
        return default

    def _load_json(self, name: str | Path) -> Any:
        path = Path(name)
        if not path.is_absolute():
            path = KNOWLEDGE_DIR / name
        if not path.is_file():
            return None
        mtime = path.stat().st_mtime
        cached = self._json_cache.get(str(path))
        if cached is not None and cached[0] == mtime:
            return cached[1]
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            log.warning("knowledge_card_json_failed path=%s", path, exc_info=True)
            data = None
        self._json_cache[str(path)] = (mtime, data)
        return data

    def _resolve_entity(self, entity_id: str) -> dict[str, Any] | None:
        query = str(entity_id or "").strip()
        lower = _normal(query)
        if not lower:
            return None

        engine = self._engine()
        if engine is not None:
            try:
                direct = engine.get_entity(query)
                if isinstance(direct, dict):
                    return {
                        "id": direct.get("id", query),
                        "name": direct.get("name", query),
                        "category": direct.get("category", "world_model"),
                        "source": "world_model",
                        "entity": direct,
                    }
            except Exception:
                log.debug(
                    "knowledge_card_entity_lookup_failed entity=%s",
                    query,
                    exc_info=True,
                )

            for item in self._search_engine(engine, query):
                exact_names = {
                    _normal(item.get("id", "")),
                    _normal(item.get("name", "")),
                }
                if lower in exact_names:
                    return {
                        "id": item.get("id", query),
                        "name": item.get("name", query),
                        "category": item.get("category", "world_model"),
                        "source": "world_model",
                        "entity": item,
                    }

        for site in self._iter_list(self._load_json("ARCHAEOLOGY.json"), "sites"):
            names = {
                _normal(site.get("name", "")),
                _normal(site.get("location", "")),
                _normal(site.get("id", "")),
            }
            if lower in names:
                site_id = (
                    site.get("id") or f"archaeology:{_slug(site.get('name', 'site'))}"
                )
                return {
                    "id": site_id,
                    "name": site.get("name", query),
                    "category": "archaeology",
                    "source": "archaeology",
                    "entity": site,
                }

        for character in self._iter_list(
            self._load_json("CHARACTERS.json"), "characters", "items"
        ):
            if lower in {
                _normal(character.get("name", "")),
                _normal(character.get("id", "")),
            }:
                character_id = (
                    character.get("id")
                    or f"character:{_slug(character.get('name', query))}"
                )
                return {
                    "id": character_id,
                    "name": character.get("name", query),
                    "category": character.get("role", "character"),
                    "source": "characters",
                    "entity": character,
                }

        if engine is not None:
            for item in self._search_engine(engine, query):
                haystack = _normal(f"{item.get('name', '')} {item.get('id', '')}")
                if lower in haystack:
                    return {
                        "id": item.get("id", query),
                        "name": item.get("name", query),
                        "category": item.get("category", "world_model"),
                        "source": "world_model",
                        "entity": item,
                    }

        for site in self._iter_list(self._load_json("ARCHAEOLOGY.json"), "sites"):
            site_name = _normal(site.get("name", ""))
            haystack = _normal(
                " ".join(str(site.get(key, "")) for key in ("name", "location", "id"))
            )
            if lower in haystack or site_name in lower:
                site_id = (
                    site.get("id") or f"archaeology:{_slug(site.get('name', query))}"
                )
                return {
                    "id": site_id,
                    "name": site.get("name", query),
                    "category": "archaeology",
                    "source": "archaeology",
                    "entity": site,
                }

        book_os_match = self._book_os_resolve(query)
        if book_os_match is not None:
            return book_os_match

        return None

    @staticmethod
    def _search_engine(engine: Any, query: str) -> list[dict[str, Any]]:
        try:
            raw_matches = engine.search(query)
            matches = (
                raw_matches.get("world_model", [])
                if isinstance(raw_matches, dict)
                else raw_matches
            )
        except Exception:
            log.debug(
                "knowledge_card_engine_search_failed query=%s", query, exc_info=True
            )
            return []
        return (
            [item for item in matches if isinstance(item, dict)]
            if isinstance(matches, list)
            else []
        )

    @staticmethod
    def _claim(
        seen: set[str],
        claims: list[CardClaim],
        text: str | UnifiedClaim,
        category: ProvenanceCategory,
        *,
        source_ref: str | None = None,
        confidence: float = 0.7,
        chunk_id: str | None = None,
        source_title: str | None = None,
        notes: str | None = None,
    ) -> None:
        # UnifiedClaim (P4.3): переносим поля, не повышая эпистемический статус.
        if isinstance(text, UnifiedClaim):
            uc = text
            if not isinstance(category, ProvenanceCategory):
                category = (
                    _parse_category(uc.provenance.category)
                    if uc.provenance.category
                    else category
                )
            text = uc.text or ""
            if source_ref is None:
                source_ref = uc.source_ref or ""
            uc_confidence = uc.provenance.confidence
            if uc_confidence is not None:
                try:
                    confidence = float(uc_confidence)
                except (TypeError, ValueError):
                    pass  # оставляем значение параметра
            uc_notes = uc.provenance.notes
            notes = str(uc_notes) if uc_notes is not None else (notes or "")

        normalized = _normal(text)
        if not normalized or normalized in seen:
            return
        seen.add(normalized)
        claim = CardClaim(
            text=str(text).strip(),
            provenance=_tag(
                category,
                confidence,
                source_title=source_title,
                notes=notes,
            ),
            chunk_id=chunk_id,
            source_ref=source_ref or "",
            notes=notes or "",
        )
        claim.axes = from_card_claim(claim)
        claims.append(claim)

    @staticmethod
    def _approved_rag_aliases(canonical_id: str) -> list[str]:
        """Return owner-approved language aliases for a canonical World Engine ID.

        The B3 crosswalk maps an owner-approved language label (e.g. ``аркаим``)
        to a stable language-agnostic canonical ID (e.g. ``region_arkaim``).
        ``canonical_id`` is the only identity; the returned label is used solely
        as an additional Book/RAG search term and never creates or changes
        WorldModel identity.
        """
        from narrative_engine.world_model import _load_approved_crosswalk

        entity_id = str(canonical_id or "").strip()
        if not entity_id:
            return []
        aliases = [
            str(target_id).strip()
            for target_id, world_engine_ids in _load_approved_crosswalk().items()
            if entity_id in world_engine_ids and str(target_id or "").strip()
        ]
        return list(dict.fromkeys(aliases))

    def _book_paragraphs(self) -> dict[str, str]:
        """Абзацы книги: id → текст. Кэшируется вместе с остальным JSON."""
        cached = self._json_cache.get("__book_paragraphs__")
        if cached is not None:
            return cached[1]
        data = self._load_json("BOOK_DOCUMENT.json")
        paragraphs: dict[str, str] = {}
        try:
            for para in (data or {}).get("content", {}).get("paragraphs", []):
                pid = str(para.get("id") or "")
                if pid:
                    paragraphs[pid] = str(para.get("text") or "")
        except Exception:
            log.debug("knowledge_card_book_paragraphs_failed", exc_info=True)
            paragraphs = {}
        self._json_cache["__book_paragraphs__"] = (0.0, paragraphs)
        return paragraphs

    def _book_chunks(self) -> list[dict[str, Any]]:
        """Корпус обогащённых фрагментов книги — список записей."""
        cached = self._json_cache.get("__book_chunk_list__")
        if cached is not None:
            return cached[1]
        data = self._load_json("enriched_chunks.json")
        items = list(data.values()) if isinstance(data, dict) else list(data or [])
        items = [item for item in items if isinstance(item, dict)]
        self._json_cache["__book_chunk_list__"] = (0.0, items)
        return items

    def _book_chunks_by_paragraph(self) -> dict[str, dict[str, Any]]:
        """Корпус обогащённых фрагментов книги: абзац → фрагмент.

        Фрагмент взят из ``enriched_chunks.json`` — того же корпуса, по
        которому работает поиск, поэтому идентификаторы совпадают.
        """
        cached = self._json_cache.get("__book_chunks__")
        if cached is not None:
            return cached[1]
        data = self._load_json("enriched_chunks.json")
        index: dict[str, dict[str, Any]] = {}
        for chunk in data or []:
            if not isinstance(chunk, dict):
                continue
            pid = str(chunk.get("paragraph_id") or "")
            if pid and pid not in index:
                index[pid] = chunk
        self._json_cache["__book_chunks__"] = (0.0, index)
        return index

    @staticmethod
    def _paragraph_ids(raw: Any) -> list[str]:
        """«p_0009» или «9-10» → список идентификаторов абзацев."""
        text = str(raw or "").strip()
        if not text:
            return []
        if re.fullmatch(r"p_\d+", text):
            return [text]
        if re.fullmatch(r"\d+(?:\s*-\s*\d+)?", text):
            if "-" in text:
                start, end = (int(part) for part in text.split("-"))
            else:
                start = end = int(text)
            if end < start:
                start, end = end, start
            if end - start > 50:
                end = start + 50
            return [f"p_{number:04d}" for number in range(start, end + 1)]
        return []

    def _entity_catalog_chunks(self, names: list[str]) -> dict[str, str]:
        """Фрагменты, которые каталог проекта относит к сущности.

        Каталог (``enriched_catalog.json``) — собственная структурированная
        разметка корпуса: у каждого фрагмента перечислены темы, герои и
        символы. Это машинная классификация, поэтому она **не является
        подтверждением**: она лишь говорит, что фрагмент относится к
        теме, а не что это доказанное знание о сущности.

        Возвращает ``{chunk_id: подтверждающая тема}``.
        """
        cached = self._json_cache.get("__catalog_chunks__")
        if cached is None:
            data = self._load_json("enriched_catalog.json")
            items = list(data.values()) if isinstance(data, dict) else list(data or [])
            cached = (0.0, [item for item in items if isinstance(item, dict)])
            self._json_cache["__catalog_chunks__"] = cached
        catalog = cached[1]

        patterns = [p for p in (_mention_pattern(name) for name in names) if p]
        if not patterns:
            return {}
        result: dict[str, str] = {}
        for chunk in catalog:
            chunk_id = str(chunk.get("id") or "")
            if not chunk_id:
                continue
            for tag in (
                *(chunk.get("themes") or []),
                *(chunk.get("characters") or []),
                *(chunk.get("symbols") or []),
            ):
                label = str(tag)
                if any(p.search(label) for p in patterns):
                    result[chunk_id] = label
                    break
        return result

    def _entity_temporal_chunks(
        self, names: list[str], aliases: list[str] | None = None
    ) -> dict[str, tuple[str, str, SubjectMatch]]:
        """Фрагменты книги, привязанные к событию сущности решением владельца.

        ``claim_temporal_links.json`` — реестр одобренных связей «книжное
        утверждение → событие». Событие опознаётся по названию: если название
        события соответствует сущности, его книжные утверждения относятся к
        ней по решению владельца, а не по похожести текста.

        Возвращает ``{chunk_id: (идентификатор события, название события,
        вид сопоставления)}``. Сопоставление — по правилам
        ``provenance_standard.subject_match``: дословное совпадение, явный
        алиас или полное вхождение. Одно общее слово связи не создаёт.
        """
        cached = self._json_cache.get("__temporal_chunks__")
        if cached is None:
            events: list[dict] = []
            world_model = self._load_world_model()
            if isinstance(world_model, dict):
                events = [
                    item
                    for item in (world_model.get("canonical_events") or [])
                    if isinstance(item, dict)
                ]
            links = self._load_json("claim_temporal_links.json")
            link_items = links.get("links") if isinstance(links, dict) else links
            if isinstance(link_items, dict):
                link_items = list(link_items.values())

            by_claim: dict[str, str] = {}
            for chunk in self._book_chunks():
                claim_id = CanonClaim.make_id(
                    str(chunk.get("text") or ""),
                    source_id="book",
                    location=f"chunk:{chunk.get('id')}",
                )
                by_claim[claim_id] = str(chunk.get("id") or "")

            chunks_by_event: dict[str, list[str]] = {}
            for link in link_items or []:
                if not isinstance(link, dict):
                    continue
                event_id = str(link.get("event_id") or "")
                chunk_id = by_claim.get(str(link.get("claim_id") or ""))
                if event_id and chunk_id:
                    chunks_by_event.setdefault(event_id, []).append(chunk_id)

            events_by_id = {
                str(event.get("id") or ""): event for event in events if event.get("id")
            }
            cached = (0.0, (chunks_by_event, events_by_id))
            self._json_cache["__temporal_chunks__"] = cached
        chunks_by_event, events_by_id = cached[1]

        if not names:
            return {}
        result: dict[str, tuple[str, str, SubjectMatch]] = {}
        for event_id, chunk_ids in chunks_by_event.items():
            event = events_by_id.get(event_id)
            if not event:
                continue
            title = str(event.get("title_ru") or event.get("title") or "")
            match = match_subject(title, names, aliases or [])
            if match is SubjectMatch.NONE:
                continue
            for chunk_id in chunk_ids:
                result[chunk_id] = (event_id, title, match)
        return result

    def _load_world_model(self) -> Any:
        """Модель мира с каноническими событиями."""
        path = Path(__file__).resolve().parent.parent / "narrative_engine" / "data" / "WORLD_MODEL.json"
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except Exception:
            log.debug("knowledge_card_world_model_load_failed", exc_info=True)
            return None

    def _entity_anchor_paragraphs(self, names: list[str]) -> set[str]:
        """Абзацы, где проект уже сам связал сущность с местом в книге.

        Источники привязки — те, что уже есть в проекте и решены человеком:
        элементы World Development и авторские намерения. Ничего нового
        здесь не выводится: используются только существующие решения.
        """
        wanted = {_normal(name) for name in names if _normal(name)}
        if not wanted:
            return set()
        anchors: set[str] = set()

        try:
            from world_development.store import WorldDevelopmentStore

            store = WorldDevelopmentStore()
            for element in store.list_active_elements():
                if _normal(element.name) not in wanted:
                    continue
                anchors.update(self._paragraph_ids(element.source_scene.paragraph))
        except Exception:
            log.debug("knowledge_card_wd_anchors_failed", exc_info=True)

        try:
            from world_development.author_intent import list_intents

            for intent in list_intents():
                related = [
                    _normal(rel.get("name"))
                    for rel in (intent.get("related_elements") or [])
                    if isinstance(rel, dict)
                ]
                if not wanted.intersection(related):
                    continue
                for scene in intent.get("related_scenes") or []:
                    if isinstance(scene, dict):
                        pid = str(scene.get("paragraph_id") or "")
                        if pid:
                            anchors.add(pid)
        except Exception:
            log.debug("knowledge_card_intent_anchors_failed", exc_info=True)

        return anchors

    def _book_claims(
        self,
        queries: str | list[str],
        names: list[str] | None = None,
        aliases: list[str] | None = None,
    ) -> tuple[list[CardClaim], list[CardClaim]]:
        """Книжные фрагменты — раздельно: с подтверждённой привязкой и без неё.

        Возвращает ``(anchored, similar)``:

        - ``anchored`` — абзацы, где проект уже связал сущность с местом в
          книге; именно они попадают в источник ``book``;
        - ``similar`` — абзацы, где сущность лишь упомянута; они попадают в
          источник ``book_similar`` и **не могут** выдаваться за знание о
          сущности.

        Фрагменты, где сущность не упоминается вовсе, отбрасываются: они
        не говорят о сущности ничего, даже если поиск вернул их по сходству.
        """
        claims: list[CardClaim] = []
        similar: list[CardClaim] = []
        # Множества отсечки живут внутри вызова: сборщик — синглтон, и
        # состояние между карточками привело бы к тому, что вторая сборка
        # того же элемента оказывалась пустой.
        seen: set[str] = set()
        book_seen: set[str] = set()
        similar_seen: set[str] = set()
        retriever = self._retriever_or_none()
        if retriever is None:
            return claims, similar
        query_terms = [queries] if isinstance(queries, str) else queries
        results: list[dict[str, Any]] = []
        for query in dict.fromkeys(
            str(query or "").strip()
            for query in query_terms
            if str(query or "").strip()
        ):
            try:
                results.extend(retriever.search(query, n_results=5) or [])
            except Exception:
                log.warning(
                    "knowledge_card_book_search_failed query=%s", query, exc_info=True
                )

        entity_names = [n for n in (names or []) if _normal(n)]
        patterns = [p for p in (_mention_pattern(n) for n in entity_names) if p]
        anchors = self._entity_anchor_paragraphs(entity_names) if entity_names else set()
        catalog_chunks = self._entity_catalog_chunks(entity_names) if entity_names else {}
        temporal_chunks = (
            self._entity_temporal_chunks(entity_names, aliases) if entity_names else {}
        )
        paragraphs = self._book_paragraphs()
        chunks_by_paragraph = self._book_chunks_by_paragraph()

        # 1. Привязанные абзацы берутся напрямую: их связь с сущностью уже
        #    решена в проекте, и поиск о них ничего не знает.
        for paragraph_id in sorted(anchors):
            chunk = chunks_by_paragraph.get(paragraph_id)
            if not chunk:
                continue
            text = str(chunk.get("text") or "").strip()
            chunk_id = str(chunk.get("id") or "") or None
            if not text or not chunk_id:
                continue
            before = len(claims)
            self._claim(
                seen,
                claims,
                text,
                ProvenanceCategory.AUTHOR_CANON,
                source_ref=f"book:{chunk_id}",
                confidence=1.0,
                chunk_id=chunk_id,
                source_title=str(chunk.get("chapter_title") or "Наследие Аркаима"),
                notes=(
                    "абзац привязан к сущности решением проекта "
                    "(элемент мира или авторское намерение)"
                ),
            )
            # Причина статуса должна быть видна и в представлении осей:
            # по одной «PARTIAL» непонятно, чем она подтверждена.
            for claim in claims[before:]:
                if claim.axes is not None:
                    claim.axes.notes = "; ".join(
                        part
                        for part in (
                            claim.axes.notes,
                            "привязка подтверждена решением проекта: элемент мира "
                            "или авторское намерение",
                        )
                        if part
                    )

        # 2. Фрагменты, привязанные к событию сущности решением владельца,
        #    тоже берутся напрямую: поиск о них может и не знать.
        chunks_by_id = {
            str(chunk.get("id") or ""): chunk for chunk in self._book_chunks()
        }
        for chunk_id, (event_id, event_title, subject_match) in sorted(
            temporal_chunks.items()
        ):
            chunk = chunks_by_id.get(chunk_id)
            if not chunk:
                continue
            text = str(chunk.get("text") or "").strip()
            if not text:
                continue
            claim = CardClaim(
                text=text,
                provenance=_tag(
                    ProvenanceCategory.AUTHOR_CANON,
                    1.0,
                    source_title=str(chunk.get("chapter_title") or "Наследие Аркаима"),
                ),
                chunk_id=chunk_id,
                source_ref=f"book:{chunk_id}",
                notes=(
                    f"утверждение одобрено как связь с событием «{event_title}» "
                    "(claim_temporal_links.json)"
                ),
            )
            axes = from_card_claim(claim)
            axes.verification = VerificationAxis.PARTIAL
            axes.notes = (
                "привязка фрагмента подтверждена решением владельца: "
                f"утверждение связано с событием «{event_title}»"
            )
            if subject_match is SubjectMatch.CONTAINED:
                axes.notes += (
                    "; название события сопоставлено с сущностью по вхождению, "
                    "а не дословно — это кандидат, а не тождество"
                )
            elif subject_match is SubjectMatch.ALIAS:
                axes.notes += "; сопоставление — через одобренный алиас"
            claim.axes = axes
            if _normal(text) in book_seen:
                continue
            book_seen.add(_normal(text))
            claims.append(claim)

        # 3. Найденное поиском: привязанное уже учтено, остальное — только
        #    при фактическом упоминании сущности, и с честной пометкой.
        for item in results:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            if str(item.get("source") or "") in ("genome", "screenplay"):
                continue
            chunk_id = str(item.get("chunk_id") or "") or None
            meta = item.get("metadata") or {}
            paragraph_id = str(meta.get("paragraph_id") or "")
            chapter = str(item.get("chapter_title") or "").strip()

            if paragraph_id and paragraph_id in anchors:
                # Привязанный абзац уже добавлен выше — из поиска он не нужен.
                continue
            if patterns:
                body = paragraphs.get(paragraph_id, "")
                if not body:
                    body = text
                if not any(p.search(body) for p in patterns):
                    # Сущность в абзаце не названа — фрагмент не о сущности.
                    continue
            event = temporal_chunks.get(chunk_id or "")
            if event:
                # Фрагмент привязан к событию сущности решением владельца.
                claim = CardClaim(
                    text=text,
                    provenance=_tag(
                        ProvenanceCategory.AUTHOR_CANON,
                        1.0,
                        source_title="Наследие Аркаима",
                        notes=chapter or None,
                    ),
                    chunk_id=chunk_id,
                    source_ref=f"book:{chunk_id or 'chunk'}",
                    notes=(
                        f"утверждение одобрено как связь с событием «{event[1]}» "
                        "(claim_temporal_links.json)"
                    ),
                )
                axes = from_card_claim(claim)
                axes.verification = VerificationAxis.PARTIAL
                axes.notes = (
                    "привязка фрагмента подтверждена решением владельца: "
                    f"утверждение связано с событием «{event[1]}»"
                )
                if event[2] is SubjectMatch.CONTAINED:
                    axes.notes += (
                        "; название события сопоставлено с сущностью по вхождению, "
                        "а не дословно — это кандидат, а не тождество"
                    )
                elif event[2] is SubjectMatch.ALIAS:
                    axes.notes += "; сопоставление — через одобренный алиас"
                claim.axes = axes
                if _normal(text) in book_seen:
                    continue
                book_seen.add(_normal(text))
                claims.append(claim)
                continue
            theme = catalog_chunks.get(chunk_id or "")
            if theme:
                # Каталог проекта относит фрагмент к сущности: он остаётся
                # книжным, но привязка машинная и подтверждением не является.
                claim = CardClaim(
                    text=text,
                    provenance=_tag(
                        ProvenanceCategory.AUTHOR_CANON,
                        1.0,
                        source_title="Наследие Аркаима",
                        notes=chapter or None,
                    ),
                    chunk_id=chunk_id,
                    source_ref=f"book:{chunk_id or 'chunk'}",
                    notes=(
                        f"фрагмент отнесён каталогом к теме «{theme}»; привязка "
                        "машинная, решением владельца не подтверждена"
                    ),
                )
                axes = from_card_claim(claim)
                axes.verification = VerificationAxis.UNVERIFIED
                axes.notes = (
                    "привязка фрагмента с сущностью получена из каталога тем — "
                    "она машинная и подтверждением не является"
                )
                claim.axes = axes
                if _normal(text) in book_seen:
                    continue
                book_seen.add(_normal(text))
                claims.append(claim)
                continue

            # Сущность в абзаце названа, но ни каталог, ни решение проекта
            # этого не подтверждают: фрагмент остаётся книжным, но опираться
            # на него как на знание о сущности нельзя.
            claim = CardClaim(
                text=text,
                provenance=_tag(
                    ProvenanceCategory.AUTHOR_CANON,
                    1.0,
                    source_title="Наследие Аркаима",
                    notes=chapter or None,
                ),
                chunk_id=chunk_id,
                source_ref=f"book:{chunk_id or 'chunk'}",
                notes=(
                    "сущность в абзаце упомянута, но привязка фрагмента к "
                    "сущности проектом не подтверждена"
                ),
            )
            axes = from_card_claim(claim)
            axes.verification = VerificationAxis.UNVERIFIED
            axes.admissibility = AdmissibilityAxis.NOT_ADMISSIBLE
            axes.notes = (
                "привязка фрагмента с сущностью — только по упоминанию; "
                "опираться как на знание о сущности нельзя"
            )
            claim.axes = axes
            normalized = _normal(text)
            if normalized in similar_seen:
                continue
            similar_seen.add(normalized)
            claims.append(claim)
        return claims, similar

    def _genome_claims(self, queries: str | list[str]) -> list[CardClaim]:
        """Project genome fallback results without treating them as book evidence."""
        claims: list[CardClaim] = []
        seen: set[str] = set()
        retriever = self._retriever_or_none()
        if retriever is None:
            return claims
        query_terms = [queries] if isinstance(queries, str) else queries
        results: list[dict[str, Any]] = []
        for query in dict.fromkeys(
            str(query or "").strip()
            for query in query_terms
            if str(query or "").strip()
        ):
            try:
                results.extend(retriever.search(query, n_results=5) or [])
            except Exception:
                log.warning(
                    "knowledge_card_genome_search_failed query=%s", query, exc_info=True
                )
        for item in results:
            if item.get("source") != "genome":
                continue
            text = str(item.get("text", "")).strip()
            chunk_id = str(item.get("chunk_id") or "") or None
            if not text:
                continue
            theme_id = chunk_id.removeprefix("genome_theme_") if chunk_id else "unknown"
            self._claim(
                seen,
                claims,
                text,
                ProvenanceCategory.DERIVED,
                source_ref=f"genome:theme:{theme_id}",
                confidence=0.7,
                source_title="Book Genome",
                notes="Derived theme projection; not a book source fragment",
            )
        return claims

    def _screenplay_claims(self, queries: str | list[str]) -> list[CardClaim]:
        """Project screenplay scenes as a distinct representation of the work.

        Screenplay is a visual representation of the book, not an independent
        confirmation. Claims from screenplay are stored separately from book
        claims and use the screenplay:scene:<scene_id> locator namespace.
        Provenance category remains AUTHOR_CANON because screenplay is authored
        material; the representation type is distinguished by source_ref.
        """
        claims: list[CardClaim] = []
        seen: set[str] = set()
        retriever = self._retriever_or_none()
        if retriever is None:
            return claims
        query_terms = [queries] if isinstance(queries, str) else queries
        results: list[dict[str, Any]] = []
        for query in dict.fromkeys(
            str(query or "").strip()
            for query in query_terms
            if str(query or "").strip()
        ):
            try:
                results.extend(retriever.search(query, n_results=5) or [])
            except Exception:
                log.warning(
                    "knowledge_card_screenplay_search_failed query=%s",
                    query,
                    exc_info=True,
                )
        for item in results:
            if str(item.get("source") or "") != "screenplay":
                continue
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            metadata = item.get("metadata") or {}
            if not isinstance(metadata, dict):
                metadata = {}
            scene_id = str(metadata.get("scene_id") or "").strip()
            if not scene_id:
                continue
            chunk_id = str(item.get("chunk_id") or "") or None
            scene_title = str(metadata.get("scene_title") or "").strip()
            self._claim(
                seen,
                claims,
                text,
                ProvenanceCategory.AUTHOR_CANON,
                source_ref=f"screenplay:scene:{scene_id}",
                confidence=1.0,
                chunk_id=chunk_id,
                source_title="Сценарий",
                notes=scene_title or None,
            )
        return claims

    @staticmethod
    def _screenplay_links(entity_id: str) -> list[dict[str, Any]]:
        """Получить связи между книгой и сценарием для entity.

        M11: детерминированный read-only resolver. Использует только явные
        связи из screenplay_links.json. Не создаёт связи по эвристике.
        """
        try:
            from knowledge.screenplay_linker import ScreenplayBookLinker

            linker = ScreenplayBookLinker.from_json()
            links = linker.get_links_for_entity(entity_id)
            return [
                {
                    "screenplay_scene_id": link.screenplay_scene_id,
                    "book_chunk_id": link.book_chunk_id,
                    "confidence": link.confidence,
                    "notes": link.notes,
                }
                for link in links
            ]
        except Exception:
            return []

    def _world_claims(
        self,
        resolved: dict[str, Any] | None,
    ) -> tuple[list[CardClaim], list[dict[str, Any]]]:
        claims: list[CardClaim] = []
        seen: set[str] = set()
        relations: list[dict[str, Any]] = []
        if not resolved:
            return claims, relations

        entity = (
            resolved.get("entity") if isinstance(resolved.get("entity"), dict) else {}
        )
        entity_id = str(resolved.get("id", ""))

        for field in ("description", "summary", "meaning", "significance"):
            value = entity.get(field) if entity else None
            if isinstance(value, str):
                self._claim(
                    seen,
                    claims,
                    value,
                    ProvenanceCategory.DERIVED,
                    source_ref=f"world_model:{entity_id}:{field}",
                    confidence=0.8,
                    source_title=resolved.get("name"),
                )

        facts = entity.get("facts", entity.get("attributes", {})) if entity else {}
        if isinstance(facts, dict):
            for key, value in facts.items():
                self._claim(
                    seen,
                    claims,
                    f"{key}: {value}",
                    ProvenanceCategory.DERIVED,
                    source_ref=f"world_model:{entity_id}:facts.{key}",
                    confidence=0.8,
                    source_title=resolved.get("name"),
                )

        engine = self._engine()
        if engine is not None:
            try:
                context = engine.get_entity_context(entity_id)
                raw_relations = (
                    context.get("relations", {}) if isinstance(context, dict) else {}
                )
                if isinstance(raw_relations, dict):
                    for relation_type, items in raw_relations.items():
                        relations.append(
                            {
                                "type": relation_type,
                                "items": items,
                                "source_ref": f"world_model:{entity_id}:relations",
                            }
                        )
                elif isinstance(raw_relations, list):
                    relations.extend(
                        item for item in raw_relations if isinstance(item, dict)
                    )
            except Exception:
                log.debug(
                    "knowledge_card_relations_failed entity=%s",
                    entity_id,
                    exc_info=True,
                )

        return claims, relations

    def _archaeology_claims(
        self,
        resolved: dict[str, Any] | None,
        queries: str | list[str],
    ) -> list[CardClaim]:
        claims: list[CardClaim] = []
        seen: set[str] = set()
        terms = {
            _normal(query)
            for query in ([queries] if isinstance(queries, str) else queries)
            if _normal(query)
        }
        resolved_name = _normal((resolved or {}).get("name", ""))

        for root_name in ("ARCHAEOLOGY.json", "ARCHAEOLOGY_DEEP.json"):
            data = self._load_json(root_name)
            for site in self._iter_list(data, "sites"):
                resolved_match = bool(
                    resolved_name and _normal(site.get("name", "")) == resolved_name
                )
                haystack = _normal(
                    " ".join(
                        str(site.get(key, "")) for key in ("name", "location", "id")
                    )
                )
                site_name = _normal(site.get("name", ""))
                if not resolved_match and not any(
                    term in haystack or site_name in term for term in terms
                ):
                    continue

                site_id = str(site.get("id") or _slug(site.get("name", "site")))
                base = f"{root_name}:{site_id}"
                # Блоковая метка сайта — только запасной вариант. Индивидуальная
                # категория claim'а приоритетнее; при её отсутствии — fail-closed.
                default_category = _parse_category(
                    site.get("facts_provenance"),
                    ProvenanceCategory.UNKNOWN,
                )

                for field in ("location", "dating"):
                    if not site.get(field):
                        continue
                    text, category, confidence, notes = _claim_view(
                        site[field],
                        default_category,
                        0.0,
                    )
                    if not text:
                        continue
                    self._claim(
                        seen,
                        claims,
                        text,
                        category,
                        source_ref=f"{base}:{field}",
                        confidence=confidence,
                        source_title=site.get("name"),
                        notes=notes or None,
                    )

                facts = site.get("facts", {})
                if isinstance(facts, dict):
                    for key, value in facts.items():
                        fact_text, category, confidence, notes = _claim_view(
                            value,
                            default_category,
                            0.0,
                        )
                        if not fact_text:
                            continue
                        self._claim(
                            seen,
                            claims,
                            f"{key}: {fact_text}",
                            category,
                            source_ref=f"{base}:facts.{key}",
                            confidence=confidence,
                            source_title=site.get("name"),
                            notes=notes or None,
                        )

                connection = site.get("book_connection")
                if isinstance(connection, dict) and connection.get("text"):
                    text, category, confidence, notes = _claim_view(
                        connection,
                        ProvenanceCategory.RECONSTRUCTION,
                        0.7,
                    )
                    self._claim(
                        seen,
                        claims,
                        text,
                        category,
                        source_ref=f"{base}:book_connection",
                        confidence=confidence,
                        source_title=site.get("name"),
                        notes=notes or None,
                    )

                for index, hypothesis in enumerate(site.get("hypothetical_claims", [])):
                    if not isinstance(hypothesis, dict):
                        continue
                    text, category, confidence, notes = _claim_view(
                        hypothesis,
                        ProvenanceCategory.HYPOTHESIS,
                        0.5,
                    )
                    self._claim(
                        seen,
                        claims,
                        text,
                        category,
                        source_ref=f"{base}:hypothetical.{index}",
                        confidence=confidence,
                        source_title=site.get("name"),
                        notes=notes or None,
                    )

                significance = site.get("significance")
                if isinstance(significance, dict):
                    text, category, confidence, notes = _claim_view(
                        significance,
                        ProvenanceCategory.UNKNOWN,
                        0.0,
                    )
                    self._claim(
                        seen,
                        claims,
                        text,
                        category,
                        source_ref=f"{base}:significance",
                        confidence=confidence,
                        source_title=site.get("name"),
                        notes=notes or None,
                    )

        return claims

    def _cross_reference_claims(self, queries: str | list[str]) -> list[CardClaim]:
        claims: list[CardClaim] = []
        seen: set[str] = set()
        terms = {
            _normal(query)
            for query in ([queries] if isinstance(queries, str) else queries)
            if _normal(query)
        }
        for root_name in ("CROSS_REFERENCES.json", "CROSS_REFERENCES_DEEP.json"):
            data = self._load_json(root_name)
            default_category = self._root_category(data, ProvenanceCategory.DERIVED)
            for index, reference in enumerate(
                self._iter_list(data, "references", "cross_references")
            ):
                haystack = _normal(
                    " ".join(
                        str(reference.get(key, ""))
                        for key in ("theme", "book_context", "significance")
                    )
                )
                if not any(term in haystack for term in terms):
                    continue
                theme = str(reference.get("theme", f"reference_{index}"))
                base = f"{root_name}:{_slug(theme)}"
                self._claim(
                    seen,
                    claims,
                    reference.get("book_context", ""),
                    default_category,
                    source_ref=f"{base}:book_context",
                    confidence=0.75,
                    source_title=theme,
                )
                for parallel_index, parallel in enumerate(
                    reference.get("parallels", [])
                ):
                    if not isinstance(parallel, dict):
                        continue
                    self._claim(
                        seen,
                        claims,
                        f"{parallel.get('culture', 'Культура')} — {parallel.get('source', '')}: {parallel.get('detail', '')}",
                        default_category,
                        source_ref=f"{base}:parallel.{parallel_index}",
                        confidence=0.7,
                        source_title=theme,
                    )
        return claims

    def _academic_claims(self, queries: str | list[str]) -> list[CardClaim]:
        claims: list[CardClaim] = []
        seen: set[str] = set()
        terms = {
            _normal(query)
            for query in ([queries] if isinstance(queries, str) else queries)
            if _normal(query)
        }
        data = self._load_json("ACADEMIC_CONFIRMATIONS.json")
        default_category = self._root_category(data, ProvenanceCategory.EXTERNAL_SOURCE)
        for index, confirmation in enumerate(self._iter_list(data, "confirmations")):
            haystack = _normal(
                " ".join(
                    str(confirmation.get(key, "")) for key in ("category", "book_theme")
                )
            )
            if not any(term in haystack for term in terms):
                continue
            title = str(confirmation.get("category", f"academic_{index}"))
            base = f"ACADEMIC_CONFIRMATIONS.json:{_slug(title)}"
            for source_index, source in enumerate(
                confirmation.get("academic_sources", [])
            ):
                if not isinstance(source, dict):
                    continue
                self._claim(
                    seen,
                    claims,
                    f"{source.get('culture', 'Источник')}: {source.get('text', '')}",
                    default_category,
                    source_ref=f"{base}:source.{source_index}",
                    confidence=0.75,
                    source_title=title,
                )
        return claims

    def _book_os_resolve(self, query: str) -> dict[str, Any] | None:
        try:
            from book_os.entity_store import EntityStore

            store = EntityStore()
            matches = store.search(query)
            if not matches:
                return None
            entity = matches[0]
            return {
                "id": entity.id,
                "name": entity.name,
                "category": entity.type,
                "source": "book_os",
                "entity": entity.model_dump(),
            }
        except Exception:
            log.debug("book_os_resolve_failed query=%s", query, exc_info=True)
            return None

    def _book_os_claims(self, entity_id: str) -> list[CardClaim]:
        claims: list[CardClaim] = []
        try:
            from book_os.fact_store import FactStore
            from book_os.entity_store import EntityStore, _transliterate

            entity_store = EntityStore()
            try:
                entity = entity_store.get_by_id(entity_id)
            except Exception:
                try:
                    entity = entity_store.get(entity_id)
                except Exception:
                    matches = entity_store.search(entity_id)
                    if not matches:
                        return []
                    entity = matches[0]

            fact_store = FactStore()
            facts = fact_store.get_by_entity(entity.id)

            if not facts:
                all_facts = list(fact_store._facts.values())
                entity_name_lower = entity.name.lower()
                entity_name_translit = _transliterate(entity_name_lower)
                facts = [
                    f
                    for f in all_facts
                    if entity_name_lower in f.statement.lower()
                    or entity_name_translit in _transliterate(f.statement.lower())
                ][:20]

            for fact in facts:
                claim = CardClaim(
                    text=fact.statement,
                    provenance=ProvenanceTag(
                        source_level=SourceLevel.CANON,
                        category=ProvenanceCategory.AUTHOR_CANON,
                        confidence=fact.confidence,
                        notes=f"Book OS fact {fact.id}",
                    ),
                    source_ref=f"book_os:{fact.id}",
                    chunk_id=fact.chunk_id,
                )
                claim.axes = from_card_claim(claim)
                claims.append(claim)
        except Exception:
            log.debug("book_os_claims_failed entity=%s", entity_id, exc_info=True)
        return claims

    @staticmethod
    def _author_intent_claims(
        entity_id: str,
        resolved_name: str,
        query: str,
    ) -> list[CardClaim]:
        """Авторские намерения, связанные с сущностью.

        Намерение — **не цитата книги**: это указание автора, как понимать
        элемент. Поэтому его происхождение — ``AUTHOR_INTENT``, а
        допустимость — условная: опираться можно с оговоркой, но нельзя
        выдавать за подтверждение.

        Источник — ``core/KNOWLEDGE/AUTHOR_INTENT.json``, единственный
        источник намерений в проекте.
        """
        claims: list[CardClaim] = []
        try:
            from world_development.author_intent import list_intents
        except Exception:
            log.debug("author_intent_unavailable", exc_info=True)
            return claims

        needles = {
            _normal(entity_id),
            _normal(resolved_name),
            _normal(query),
        }
        needles.discard("")

        for intent in list_intents():
            if str(intent.get("status") or "active").lower() != "active":
                continue
            related = intent.get("related_elements") or []
            names = {_normal(el.get("name")) for el in related if isinstance(el, dict)}
            if not (names & needles):
                continue
            intent_id = str(intent.get("id") or "").strip()
            if not intent_id:
                continue
            constraints = list(intent.get("author_constraints") or [])
            text = str(intent.get("text") or "").strip()
            claim = CardClaim(
                text=text,
                provenance=ProvenanceTag(
                    source_level=SourceLevel.AUTHOR_INTERPRETATION,
                    category=ProvenanceCategory.AUTHOR_CANON,
                    confidence=1.0,
                    notes="; ".join(constraints)[:500],
                ),
                source_ref=f"author_intent:{intent_id}",
                source_title="Авторское намерение",
                notes="; ".join(constraints)[:500],
            )
            claim.axes = from_card_claim(claim)
            claims.append(claim)
        return claims

    @staticmethod
    def _aggregate_category(claims: list[CardClaim]) -> ProvenanceCategory:
        """Категория источника по его claim'ам: правило слабейшего звена.

        Если хотя бы один claim не имеет источника (UNKNOWN), источник в целом
        не может быть подан как подтверждённый — иначе неподтверждённый факт
        получит подтверждение за счёт соседа по источнику.
        """
        if not claims:
            return ProvenanceCategory.UNKNOWN
        categories = {claim.provenance.category for claim in claims}
        if ProvenanceCategory.UNKNOWN in categories:
            return ProvenanceCategory.UNKNOWN
        if len(categories) == 1:
            return next(iter(categories))
        # Смешанный набор: берём наименее утвердительную категорию.
        order = [
            ProvenanceCategory.AUTHOR_CANON,
            ProvenanceCategory.RECONSTRUCTION,
            ProvenanceCategory.EXTERNAL_SOURCE,
            ProvenanceCategory.DERIVED,
            ProvenanceCategory.HYPOTHESIS,
        ]
        for candidate in order:
            if candidate in categories:
                return candidate
        return ProvenanceCategory.UNKNOWN

    @staticmethod
    def _source(
        name: str,
        category: ProvenanceCategory,
        claims: list[CardClaim],
        summary: str,
        confidence: float,
    ) -> SourceAggregation:
        return SourceAggregation(
            source_name=name,
            provenance_category=category,
            claim_count=len(claims),
            summary=summary,
            confidence=round(confidence, 4),
            claims=claims,
            axes=aggregate_axes([c.axes for c in claims if c.axes is not None]),
        )

    def _unknown_aspects(
        self,
        resolved: dict[str, Any] | None,
        resolved_entity: dict[str, Any] | None,
        book_claims: list[CardClaim],
        archaeology_claims: list[CardClaim],
    ) -> list[str]:
        unknowns: list[str] = []
        if resolved is None:
            unknowns.append("Сущность не найдена ни в одном структурном источнике")
        if not book_claims:
            unknowns.append("Нет подтверждений из текста книги")
        if not archaeology_claims:
            unknowns.append("Нет подтверждений из археологических источников")
        if isinstance(resolved_entity, dict):
            unknowns.extend(
                aspect
                for aspect in resolved_entity.get("unsolved", [])
                if isinstance(aspect, str)
            )
        return unknowns

    def _contradictions(self, entity_id: str) -> list[ContradictionNote]:
        """Load M5 conflicts for entity and return as ContradictionNote records."""

        notes: list[ContradictionNote] = []
        try:
            from config import config

            from knowledge.conflict_repository import ConflictRepository

            repo = ConflictRepository(
                config.knowledge_repo_dir("KNOWLEDGE_CONFLICT_DIR")
            )
            records = repo.list(subject_id=entity_id)
            for record in records:
                notes.append(
                    ContradictionNote(
                        description=record.explanation
                        or f"Конфликт M5: {record.conflict_type.value}",
                        involved_claims=record.claim_ids[:4],
                        source_1_claim=record.claim_ids[0] if record.claim_ids else "",
                        source_2_claim=record.claim_ids[1]
                        if len(record.claim_ids) > 1
                        else "",
                        resolution=record.resolution_reason or record.status.value,
                    )
                )
        except Exception:
            log.debug("contradictions_load_failed entity=%s", entity_id, exc_info=True)
        return notes

    @staticmethod
    def _related_entities(relations: list[dict[str, Any]]) -> list[dict[str, Any]]:
        related: list[dict[str, Any]] = []
        for relation in relations:
            items = relation.get("items", [])
            relation_type = str(relation.get("type", ""))
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                target = item.get("target") or item.get("id") or item.get("name")
                if target:
                    related.append(
                        {"entity_id": str(target), "relation": relation_type}
                    )
        return related[:20]

    def build(self, entity_id: str) -> KnowledgeCard:
        query = str(entity_id or "").strip()
        resolved = self._resolve_entity(query)
        resolved_name = resolved.get("name", query) if resolved else query
        resolved_entity = resolved.get("entity", {}) if resolved else {}
        canonical_id = resolved.get("id", query) if resolved else query

        knowledge_queries = list(
            dict.fromkeys(
                term
                for term in (
                    *self._approved_rag_aliases(canonical_id),
                    resolved_name,
                    query,
                )
                if str(term or "").strip()
            )
        )
        approved_aliases = [
            alias for alias in self._approved_rag_aliases(canonical_id) if alias
        ]
        mention_names = [
            name
            for name in (resolved_name, query, *approved_aliases)
            if str(name or "").strip()
        ]
        book_claims, book_similar_claims = self._book_claims(
            knowledge_queries, mention_names, approved_aliases
        )
        genome_claims = self._genome_claims(knowledge_queries)
        screenplay_claims = self._screenplay_claims(knowledge_queries)
        world_claims, relations = self._world_claims(resolved)
        archaeology_claims = self._archaeology_claims(resolved, knowledge_queries)
        cross_claims = self._cross_reference_claims(knowledge_queries)
        academic_claims = self._academic_claims(knowledge_queries)
        book_os_claims = self._book_os_claims(canonical_id)
        author_intent_claims = self._author_intent_claims(
            canonical_id, resolved_name, query
        )

        sources = [
            self._source(
                "book",
                ProvenanceCategory.AUTHOR_CANON,
                book_claims,
                f"{len(book_claims)} утверждений из текста книги",
                1.0 if book_claims else 0.0,
            ),
            self._source(
                "author_intent",
                ProvenanceCategory.AUTHOR_CANON,
                author_intent_claims,
                f"{len(author_intent_claims)} авторских намерений",
                1.0 if author_intent_claims else 0.0,
            ),
            self._source(
                "book_os",
                ProvenanceCategory.AUTHOR_CANON,
                book_os_claims,
                f"{len(book_os_claims)} утверждений Book OS",
                0.9 if book_os_claims else 0.0,
            ),
            self._source(
                "genome",
                ProvenanceCategory.DERIVED,
                genome_claims,
                f"{len(genome_claims)} derived genome theme projections",
                0.7 if genome_claims else 0.0,
            ),
            self._source(
                "screenplay",
                ProvenanceCategory.AUTHOR_CANON,
                screenplay_claims,
                f"{len(screenplay_claims)} утверждений из сценария",
                1.0 if screenplay_claims else 0.0,
            ),
            self._source(
                "world_model",
                ProvenanceCategory.DERIVED,
                world_claims,
                f"{len(world_claims)} утверждений модели мира",
                0.8 if world_claims else 0.0,
            ),
            self._source(
                "archaeology",
                self._aggregate_category(archaeology_claims),
                archaeology_claims,
                f"{len(archaeology_claims)} утверждений археологии",
                0.8 if archaeology_claims else 0.0,
            ),
            self._source(
                "cross_references",
                ProvenanceCategory.DERIVED,
                cross_claims,
                f"{len(cross_claims)} кросс-культурных связей",
                0.75 if cross_claims else 0.0,
            ),
            self._source(
                "academic",
                ProvenanceCategory.EXTERNAL_SOURCE,
                academic_claims,
                f"{len(academic_claims)} академических подтверждений",
                0.75 if academic_claims else 0.0,
            ),
        ]

        unknowns = self._unknown_aspects(
            resolved,
            resolved_entity,
            book_claims,
            archaeology_claims,
        )
        metadata = CardMetadata(
            entity_id=query,
            entity_name=resolved_name,
            created_at=datetime.now(tz=timezone.utc).isoformat(),
            coverage_note=(
                _NOT_FOUND_NOTE
                if resolved is None
                else "Карточка собрана из доступных источников"
            ),
        )
        primary_entity = (
            dict(resolved_entity) if isinstance(resolved_entity, dict) else None
        )
        if primary_entity:
            primary_entity["resolved_id"] = canonical_id

        screenplay_links = self._screenplay_links(canonical_id)
        contradictions = self._contradictions(canonical_id)

        card = KnowledgeCard(
            metadata=metadata,
            primary_entity=primary_entity,
            sources=sources,
            relations=relations,
            contradictions=contradictions,
            uncertainty={
                "has_unknowns": bool(unknowns),
                "unknown_aspects": unknowns,
            },
            search_suggestions=[],
            related_entities=self._related_entities(relations),
            screenplay_links=screenplay_links,
        )
        log.info(
            "card_built entity=%s canonical_id=%s claims=%d",
            query,
            canonical_id,
            sum(source.claim_count for source in card.sources),
        )
        return card


_builder: KnowledgeCardBuilder | None = None


def get_card_builder() -> KnowledgeCardBuilder:
    global _builder
    if _builder is None:
        _builder = KnowledgeCardBuilder()
    return _builder
