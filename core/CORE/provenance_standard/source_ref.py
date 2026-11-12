"""Единый резолвер ссылок на источник.

Что делает резолвер
-------------------
Берёт строку ``source_ref`` и отвечает на вопрос: **где в данных проекта
находится то, на что ссылается утверждение, и что именно там лежит**.

Чего резолвер не делает
-----------------------
- **Не подтверждает утверждение.** Успешное разрешение ссылки означает, что
  источник найден и адресуем — но не то, что утверждение верно. Поле
  ``confirms_claim`` у результата всегда ``False``: это свойство
  проверяющего, а не разрешателя.
- **Не заводит нового словаря происхождения.** Он ничего не переводит и не
  оценивает; он только адресует.
- **Не чинит и не переписывает ссылки.** Ни одна сохранённая ссылка не
  меняется.

Форматы
-------
Поддерживаются форматы, реально используемые в проекте:

===================================== ==========================================
Формат                               Источник данных
===================================== ==========================================
``book:<chunk_id>``                  ``core/KNOWLEDGE/enriched_chunks.json``
``book:chunk:<chunk_id>``            то же (схема M2)
``book_os:<fact_id>``                Book OS, хранилище фактов
``genome:theme:<theme_id>``          ``core/GENOME/GENOME_v1.0.0.json``
``world_model:<entity_id>[:<field>]`` ``core/CORE/narrative_engine/data/WORLD_MODEL.json``
``screenplay:scene:<scene_id>``      ``core/KNOWLEDGE/SYNOPSIS_DOCUMENT.json``
``author_intent:<intent_id>``        ``core/KNOWLEDGE/AUTHOR_INTENT.json``
``ARCHAEOLOGY.json:<key>:<field>``   ``core/KNOWLEDGE/ARCHAEOLOGY.json`` (sites)
``ARCHAEOLOGY_DEEP.json:…``          ``core/KNOWLEDGE/ARCHAEOLOGY_DEEP.json`` (sites)
``CROSS_REFERENCES.json:…``          ``core/KNOWLEDGE/CROSS_REFERENCES.json`` (references)
``ACADEMIC_CONFIRMATIONS.json:…``    ``core/KNOWLEDGE/ACADEMIC_CONFIRMATIONS.json`` (confirmations)
``external:<source_id>:<locator>``    реестр ``core/CORE/evidence/external_registry.py``
===================================== ==========================================

Результаты
----------
``RESOLVED``     — источник найден, адресуемый фрагмент возвращён.
``MISSING``      — формат верный, но источника или фрагмента нет.
``AMBIGUOUS``    — ключ совпал с несколькими записями; выбрать одну нельзя.
``INVALID``      — ссылка не разбирается (пустая, без разделителя, лишние части).
``UNSUPPORTED``  — формат известен ссылке, но резолвер его не обслуживает.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Optional

#: Корень репозитория: core/CORE/provenance_standard/source_ref.py → вверх на 3.
REPO_ROOT = Path(__file__).resolve().parents[3]
KNOWLEDGE_DIR = REPO_ROOT / "core" / "KNOWLEDGE"
GENOME_FILE = REPO_ROOT / "core" / "GENOME" / "GENOME_v1.0.0.json"
WORLD_MODEL_FILE = (
    REPO_ROOT / "core" / "CORE" / "narrative_engine" / "data" / "WORLD_MODEL.json"
)
SYNOPSIS_FILE = KNOWLEDGE_DIR / "SYNOPSIS_DOCUMENT.json"

#: Коллекция верхнего уровня в файлах знаний.
FILE_COLLECTIONS: dict[str, str] = {
    "ARCHAEOLOGY.json": "sites",
    "ARCHAEOLOGY_DEEP.json": "sites",
    "CROSS_REFERENCES.json": "references",
    "ACADEMIC_CONFIRMATIONS.json": "confirmations",
}

#: Поля-списки: «префикс.N» → ключ списка внутри записи.
LIST_FIELDS: dict[str, str] = {
    "hypothetical": "hypothetical_claims",
    "parallel": "parallels",
    "source": "academic_sources",
}


class SourceRefStatus(str, Enum):
    """Итог разрешения ссылки."""

    RESOLVED = "RESOLVED"
    MISSING = "MISSING"
    AMBIGUOUS = "AMBIGUOUS"
    INVALID = "INVALID"
    UNSUPPORTED = "UNSUPPORTED"


@dataclass(frozen=True)
class ResolvedSource:
    """Результат разрешения одной ссылки."""

    status: SourceRefStatus
    source_ref: str
    kind: str = ""
    """Что за источник: book, book_os, genome, world_model, screenplay,
    author_intent, file, external."""
    source_object: Any = None
    """Точный объект источника: фрагмент книги, запись мира, намерение."""
    fragment: Any = None
    """Адресуемый фрагмент внутри объекта — поле, элемент списка, текст."""
    path: str = ""
    """Человекочитаемый адрес найденного."""
    reason: str = ""
    """Почему не RESOLVED (или чем разрешено)."""
    candidates: tuple[str, ...] = ()
    """Ключи-кандидаты при AMBIGUOUS."""
    confirms_claim: bool = False
    """Всегда ``False``: разрешение ссылки не подтверждает утверждение."""

    @property
    def resolved(self) -> bool:
        return self.status is SourceRefStatus.RESOLVED


def _slug(value: str) -> str:
    """Слаг имени — соглашение проекта для ключей записей."""
    return (
        re.sub(r"[^a-zA-Z0-9а-яА-Я]+", "_", str(value or "").strip().lower()).strip("_")
        or "unknown"
    )


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


class SourceCatalog:
    """Загруженные один раз данные проекта, по которым идёт разрешение."""

    def __init__(self) -> None:
        self._chunks: dict[str, dict] = {}
        self._themes: dict[str, dict] = {}
        self._world: dict[str, dict] = {}
        self._world_sections: dict[str, str] = {}
        self._scenes: dict[str, dict] = {}
        self._intents: dict[str, dict] = {}
        self._files: dict[str, list[dict]] = {}
        self._characters: list[dict] = []
        self._loaded = False

    # ── загрузка ──────────────────────────────────────────────────────
    def load(self) -> None:
        if self._loaded:
            return
        self._loaded = True

        chunks = _read_json(KNOWLEDGE_DIR / "enriched_chunks.json") or []
        if isinstance(chunks, dict):
            chunks = list(chunks.values())
        for chunk in chunks:
            if isinstance(chunk, dict) and chunk.get("id"):
                self._chunks[str(chunk["id"])] = chunk

        genome = _read_json(GENOME_FILE) or {}
        for theme in (genome.get("modules", {}) or {}).get("themes", []) or []:
            if isinstance(theme, dict) and theme.get("id"):
                self._themes[str(theme["id"])] = theme

        world = _read_json(WORLD_MODEL_FILE) or {}
        if isinstance(world, dict):
            for section, items in world.items():
                if not isinstance(items, list):
                    continue
                for item in items:
                    if isinstance(item, dict) and item.get("id"):
                        key = str(item["id"])
                        self._world.setdefault(key, item)
                        self._world_sections.setdefault(key, section)

        synopsis = _read_json(SYNOPSIS_FILE) or {}
        content = synopsis.get("content") if isinstance(synopsis, dict) else None
        paragraphs = content.get("paragraphs") if isinstance(content, dict) else None
        for scene in paragraphs or []:
            if isinstance(scene, dict) and scene.get("scene_id"):
                self._scenes[str(scene["scene_id"])] = scene

        characters = _read_json(KNOWLEDGE_DIR / "CHARACTERS.json") or {}
        char_items = []
        if isinstance(characters, dict):
            for key in ("characters", "items"):
                if isinstance(characters.get(key), list):
                    char_items = characters[key]
                    break
        self._characters = [
            item for item in char_items if isinstance(item, dict)
        ]

        intents = _read_json(KNOWLEDGE_DIR / "AUTHOR_INTENT.json") or {}
        for intent in (intents.get("author_intents") or []) if isinstance(intents, dict) else []:
            if isinstance(intent, dict) and intent.get("id"):
                self._intents[str(intent["id"])] = intent

        for filename, collection in FILE_COLLECTIONS.items():
            data = _read_json(KNOWLEDGE_DIR / filename) or {}
            items = data.get(collection) if isinstance(data, dict) else None
            self._files[filename] = [
                item for item in (items or []) if isinstance(item, dict)
            ]

    # ── доступ ────────────────────────────────────────────────────────
    def chunk(self, chunk_id: str) -> Optional[dict]:
        self.load()
        return self._chunks.get(chunk_id)

    def theme(self, theme_id: str) -> Optional[dict]:
        self.load()
        return self._themes.get(theme_id)

    def layer_record(self, record_id: str) -> Optional[dict]:
        """Запись по составному идентификатору вида ``<слой>:<ключ>``.

        Слои у карточек свои: персонажи — ``character:велик``, места —
        ``archaeology:аркаим``. Ключ совпадает либо с идентификатором
        записи, либо со слагом её названия.
        """
        self.load()
        if ":" not in record_id:
            return None
        layer, key = record_id.split(":", 1)
        if layer == "character":
            for character in self._characters:
                if key in (
                    str(character.get("id") or ""),
                    _slug(str(character.get("name") or "")),
                ):
                    return character
            return None
        if layer == "archaeology":
            for site in self.file_entries("ARCHAEOLOGY.json"):
                if key in (str(site.get("id") or ""), _slug(str(site.get("name") or ""))):
                    return site
            return None
        return None

    def world_record(self, record_id: str) -> Optional[dict]:
        """Запись мира по идентификатору.

        Сначала — движок мира: ссылки карточек ведут именно к нему
        (``world_model:arkaim_settlement:…``). Затем — файл модели: там
        лежат записи с собственными идентификаторами (``гиперборея``,
        ``pre_arkaim``), на которые карточки ссылаются иначе.
        """
        self.load()
        entity = self._world_engine_entity(record_id)
        if entity is not None:
            return entity
        layered = self.layer_record(record_id)
        if layered is not None:
            return layered
        return self._world.get(record_id)

    @staticmethod
    def _world_engine_entity(record_id: str) -> Optional[dict]:
        try:
            from narrative_engine.world_engine import get_world_engine
        except Exception:
            return None
        try:
            engine = get_world_engine()
            engine.initialize()
            entity = engine.get_entity(record_id)
        except Exception:
            return None
        return entity if isinstance(entity, dict) else None

    def world_section(self, record_id: str) -> str:
        self.load()
        if ":" in record_id:
            return record_id.split(":", 1)[0]
        return self._world_sections.get(record_id, "world_engine")

    def scene(self, scene_id: str) -> Optional[dict]:
        self.load()
        return self._scenes.get(scene_id)

    def intent(self, intent_id: str) -> Optional[dict]:
        self.load()
        return self._intents.get(intent_id)

    def file_entries(self, filename: str) -> list[dict]:
        """Записи коллекции файла знаний."""
        self.load()
        return list(self._files.get(filename, []))

    def book_os_fact(self, fact_id: str) -> tuple[Optional[dict], str]:
        """Факт Book OS по идентификатору (хранилище может быть недоступно)."""
        try:
            from book_os.fact_store import FactStore
        except Exception as exc:  # pragma: no cover — зависит от окружения
            return None, f"хранилище Book OS недоступно: {exc}"
        try:
            fact = FactStore().get(fact_id)
        except Exception as exc:
            return None, f"Book OS не отдал факт: {exc}"
        if fact is None:
            return None, "факт не найден"
        payload = {
            "id": getattr(fact, "id", ""),
            "statement": getattr(fact, "statement", ""),
            "entity_id": getattr(fact, "entity_id", ""),
            "chunk_id": getattr(fact, "chunk_id", ""),
            "provenance": getattr(fact, "provenance", ""),
            "confidence": getattr(fact, "confidence", 0.0),
        }
        return payload, "факт найден"


_CATALOG = SourceCatalog()


def _result(status: SourceRefStatus, source_ref: str, reason: str = "", **kwargs: Any) -> ResolvedSource:
    return ResolvedSource(status=status, source_ref=source_ref, reason=reason, **kwargs)


def _entry_keys(entry: dict) -> list[str]:
    """Ключи, по которым запись может быть найдена."""
    keys = []
    for field_name in ("id", "name", "theme", "category"):
        value = entry.get(field_name)
        if value:
            keys.append(str(value))
            keys.append(_slug(str(value)))
    return keys


def _find_entries(entries: list[dict], key: str) -> list[dict]:
    """Записи, отвечающие ключу: по идентификатору или по слагу имени."""
    found = []
    for entry in entries:
        if key in _entry_keys(entry):
            found.append(entry)
    return found


def _extract_field(entry: dict, field_path: str) -> tuple[bool, Any, str]:
    """Достать поле из записи: ``facts.X``, ``hypothetical.N``, ``plain``.

    Возвращает ``(найдено, значение, описание)``.
    """
    if "." in field_path:
        prefix, tail = field_path.split(".", 1)
        if prefix == "facts":
            facts = entry.get("facts")
            if isinstance(facts, dict) and tail in facts:
                return True, facts[tail], f"facts.{tail}"
            return False, None, f"поля «facts.{tail}» нет"
        list_key = LIST_FIELDS.get(prefix)
        if list_key:
            items = entry.get(list_key)
            if isinstance(items, list) and tail.isdigit():
                index = int(tail)
                if 0 <= index < len(items):
                    return True, items[index], f"{list_key}[{index}]"
                return False, None, f"индекс {index} вне списка «{list_key}»"
            return False, None, f"списка «{list_key}» нет"
    if field_path in entry:
        return True, entry[field_path], field_path
    return False, None, f"поля «{field_path}» нет"


def _resolve_file_based(source_ref: str, filename: str, rest: str) -> ResolvedSource:
    """``<FILE>.json:<key>:<field>`` — файл → коллекция → запись → поле."""
    parts = rest.split(":")
    if not rest:
        return _result(
            SourceRefStatus.INVALID, source_ref, "не указан ключ записи", kind="file"
        )
    key = parts[0]
    field_path = parts[1] if len(parts) > 1 else ""
    if len(parts) > 2:
        return _result(
            SourceRefStatus.INVALID,
            source_ref,
            "слишком много частей после имени файла",
            kind="file",
        )

    entries = _CATALOG.file_entries(filename)
    if not entries:
        return _result(
            SourceRefStatus.MISSING,
            source_ref,
            f"файл «{filename}» недоступен или коллекция пуста",
            kind="file",
        )
    found = _find_entries(entries, key)
    if not found:
        return _result(
            SourceRefStatus.MISSING,
            source_ref,
            f"в «{filename}» нет записи «{key}»",
            kind="file",
        )
    if len(found) > 1:
        candidates = tuple(
            sorted({str(entry.get("name") or entry.get("id") or "") for entry in found})
        )
        return _result(
            SourceRefStatus.AMBIGUOUS,
            source_ref,
            f"ключ «{key}» совпал с несколькими записями «{filename}»",
            kind="file",
            candidates=candidates,
        )

    entry = found[0]
    if not field_path:
        return _result(
            SourceRefStatus.RESOLVED,
            source_ref,
            f"запись найдена в «{filename}»",
            kind="file",
            source_object=entry,
            fragment=entry,
            path=f"{filename}:{key}",
        )
    ok, value, description = _extract_field(entry, field_path)
    if not ok:
        return _result(
            SourceRefStatus.MISSING,
            source_ref,
            f"в «{filename}» у записи «{key}» {description}",
            kind="file",
            source_object=entry,
        )
    return _result(
        SourceRefStatus.RESOLVED,
        source_ref,
        f"поле «{description}» найдено",
        kind="file",
        source_object=entry,
        fragment=value,
        path=f"{filename}:{key}:{description}",
    )


def _resolve_external(source_ref: str, rest: str) -> ResolvedSource:
    """``external:<source_id>:<locator>`` — через существующий реестр проекта."""
    try:
        from evidence.external_registry import build_external_locator_source
    except Exception as exc:
        return _result(
            SourceRefStatus.UNSUPPORTED,
            source_ref,
            f"реестр внешних источников недоступен: {exc}",
            kind="external",
        )
    try:
        provider = build_external_locator_source(KNOWLEDGE_DIR)
    except Exception as exc:
        return _result(
            SourceRefStatus.UNSUPPORTED,
            source_ref,
            f"реестр внешних источников не собран: {exc}",
            kind="external",
        )
    fragment = provider.get_fragment(f"external:{rest}")
    if fragment is None:
        return _result(
            SourceRefStatus.MISSING,
            source_ref,
            f"во внешнем реестре нет «{rest}»",
            kind="external",
        )
    return _result(
        SourceRefStatus.RESOLVED,
        source_ref,
        "фрагмент найден во внешнем реестре",
        kind="external",
        source_object=fragment,
        fragment=fragment.get("text") if isinstance(fragment, dict) else fragment,
        path=rest,
    )


def resolve_source_ref(source_ref: str) -> ResolvedSource:
    """Разрешить ссылку на источник.

    Возвращает :class:`ResolvedSource`. Успешное разрешение **не**
    означает, что утверждение подтверждено: ``confirms_claim`` всегда
    ``False``.
    """
    ref = str(source_ref or "").strip()
    if not ref:
        return _result(SourceRefStatus.INVALID, ref, "пустая ссылка")

    _CATALOG.load()

    if ref.startswith("book:"):
        chunk_id = ref[len("book:") :]
        if chunk_id.startswith("chunk:"):
            chunk_id = chunk_id[len("chunk:") :]
        if not chunk_id:
            return _result(SourceRefStatus.INVALID, ref, "не указан идентификатор фрагмента", kind="book")
        chunk = _CATALOG.chunk(chunk_id)
        if chunk is None:
            return _result(
                SourceRefStatus.MISSING, ref, f"фрагмент «{chunk_id}» не найден в корпусе", kind="book"
            )
        return _result(
            SourceRefStatus.RESOLVED,
            ref,
            "фрагмент книги найден",
            kind="book",
            source_object=chunk,
            fragment=chunk.get("text"),
            path=f"enriched_chunks.json:{chunk_id}",
        )

    if ref.startswith("book_os:"):
        fact_id = ref[len("book_os:") :]
        if not fact_id:
            return _result(SourceRefStatus.INVALID, ref, "не указан идентификатор факта", kind="book_os")
        fact, reason = _CATALOG.book_os_fact(fact_id)
        if fact is None:
            status = (
                SourceRefStatus.UNSUPPORTED
                if reason.startswith("хранилище")
                else SourceRefStatus.MISSING
            )
            return _result(status, ref, reason, kind="book_os")
        return _result(
            SourceRefStatus.RESOLVED,
            ref,
            "факт Book OS найден",
            kind="book_os",
            source_object=fact,
            fragment=fact.get("statement"),
            path=f"book_os:{fact_id}",
        )

    if ref.startswith("genome:theme:"):
        theme_id = ref[len("genome:theme:") :]
        if not theme_id:
            return _result(SourceRefStatus.INVALID, ref, "не указана тема", kind="genome")
        theme = _CATALOG.theme(theme_id)
        if theme is None:
            return _result(
                SourceRefStatus.MISSING, ref, f"тема «{theme_id}» не найдена в геноме", kind="genome"
            )
        return _result(
            SourceRefStatus.RESOLVED,
            ref,
            "тема генома найдена",
            kind="genome",
            source_object=theme,
            fragment=theme.get("description") or theme.get("name"),
            path=f"GENOME_v1.0.0.json:themes:{theme_id}",
        )

    if ref.startswith("world_model:"):
        rest = ref[len("world_model:") :]
        if not rest:
            return _result(SourceRefStatus.INVALID, ref, "не указана запись мира", kind="world_model")
        # Идентификатор записи может содержать двоеточие («character:велик»),
        # поэтому поле отделяется справа, а не делится по всем двоеточиям.
        if ":" in rest:
            record_id, field_path = rest.rsplit(":", 1)
        else:
            record_id, field_path = rest, ""
        if not record_id:
            return _result(
                SourceRefStatus.INVALID, ref, "не указан идентификатор записи", kind="world_model"
            )
        record = _CATALOG.world_record(record_id)
        if record is None:
            return _result(
                SourceRefStatus.MISSING,
                ref,
                f"запись «{record_id}» не найдена в модели мира",
                kind="world_model",
            )
        section = _CATALOG.world_section(record_id)
        if not field_path:
            return _result(
                SourceRefStatus.RESOLVED,
                ref,
                f"запись мира найдена в разделе «{section}»",
                kind="world_model",
                source_object=record,
                fragment=record,
                path=f"WORLD_MODEL.json:{section}:{record_id}",
            )
        ok, value, description = _extract_field(record, field_path)
        if not ok:
            return _result(
                SourceRefStatus.MISSING,
                ref,
                f"в записи «{record_id}» {description}",
                kind="world_model",
                source_object=record,
            )
        return _result(
            SourceRefStatus.RESOLVED,
            ref,
            f"поле «{description}» найдено",
            kind="world_model",
            source_object=record,
            fragment=value,
            path=f"WORLD_MODEL.json:{section}:{record_id}:{description}",
        )

    if ref.startswith("screenplay:scene:"):
        scene_id = ref[len("screenplay:scene:") :]
        if not scene_id:
            return _result(SourceRefStatus.INVALID, ref, "не указана сцена", kind="screenplay")
        scene = _CATALOG.scene(scene_id)
        if scene is None:
            return _result(
                SourceRefStatus.MISSING, ref, f"сцена «{scene_id}» не найдена", kind="screenplay"
            )
        return _result(
            SourceRefStatus.RESOLVED,
            ref,
            "сцена сценария найдена",
            kind="screenplay",
            source_object=scene,
            fragment=scene,
            path=f"SYNOPSIS_DOCUMENT.json:{scene_id}",
        )

    if ref.startswith("author_intent:"):
        intent_id = ref[len("author_intent:") :]
        if not intent_id:
            return _result(SourceRefStatus.INVALID, ref, "не указано намерение", kind="author_intent")
        intent = _CATALOG.intent(intent_id)
        if intent is None:
            return _result(
                SourceRefStatus.MISSING,
                ref,
                f"намерение «{intent_id}» не найдено в AUTHOR_INTENT.json",
                kind="author_intent",
            )
        return _result(
            SourceRefStatus.RESOLVED,
            ref,
            "авторское намерение найдено",
            kind="author_intent",
            source_object=intent,
            fragment=intent.get("text"),
            path=f"AUTHOR_INTENT.json:{intent_id}",
        )

    if ref.startswith("external:"):
        rest = ref[len("external:") :]
        if not rest:
            return _result(SourceRefStatus.INVALID, ref, "не указан локатор", kind="external")
        return _resolve_external(ref, rest)

    for filename in FILE_COLLECTIONS:
        if ref.startswith(f"{filename}:"):
            return _resolve_file_based(ref, filename, ref[len(filename) + 1 :])

    return _result(
        SourceRefStatus.UNSUPPORTED,
        ref,
        "формат ссылки не поддерживается резолвером",
    )


def resolve_many(source_refs: list[str]) -> list[ResolvedSource]:
    """Разрешить список ссылок."""
    return [resolve_source_ref(ref) for ref in source_refs]


__all__ = [
    "FILE_COLLECTIONS",
    "ResolvedSource",
    "SourceCatalog",
    "SourceRefStatus",
    "resolve_many",
    "resolve_source_ref",
]
