"""World Development Extractor — извлечение смысловых элементов из произвольной сцены.

Вход: произвольный текст сцены (предложение, абзац, фрагмент книги).
Выход: набор элементов мира с утверждениями уровня происхождения.

Разделение сущностей:
- RealEntity — реальные объекты сцены (PLACE, PERSON, ARTIFACT и т.д.)
- Image — художественные образы и метафоры (сравнения «словно», «как», «подобно»)
- Attribute — признаки и свойства (безмятежность, величественность, неподвижность)

Метафоры и сравнения не превращаются автоматически в реальные объекты мира.
Тип неопределённых существ не считается человеком без подтверждения.

Утверждения уровня SOURCE присваиваются только если текст сцены точно совпадает
с фрагментом из corpora книги (BOOK_DOCUMENT.json). Произвольный текст от
пользователя не объявляется SOURCE автоматически.

Не меняет исходную книгу, канон или World Model.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .models import (
    Claim,
    ElementType,
    ProvenanceCategory,
    SourceScene,
    WorldDevelopmentElement,
)

#: Предлоги, после которых могут идти реальные объекты сцены.
_PREPS = r"(?:в|во|из|на|с|со|к|о|об|у|без|для|при|через|между|над|под|перед|после|сквозь|внутри)"

#: Слова сравнения, после которых идут художественные образы (не реальные объекты).
_COMPARISON_WORDS = {
    "словно", "как", "подобно", "похоже", "как будто", "точно",
    "среди", "между", "около", "возле",
}

#: Глагольные и прилагательные признаки — свойства, а не независимые сущности.
_ATTRIBUTE_WORDS = {
    "безмятежн", "величествен", "неподвижн", "одинок", "каменн",
    "мрачн", "светл", "тёмн", "стар", "молод", "высок", "низк",
    "велик", "маленьк", "сильн", "слаб", "тверд", "мягк",
    "холодн", "тёпл", "глубок", "высок", "широк", "узк",
}

#: Слова-маркеры, которые не являются именами реальных сущностей сцены.
_STOP_WORDS = {
    "это", "тот", "эта", "этот", "эти", "этих", "этим",
    "та", "те", "таких", "таким", "такими",
    "который", "которая", "которое", "которые", "которых",
    "сам", "сама", "само", "сами", "самых",
    "каждый", "каждая", "каждое", "каждые", "каждого",
    "другой", "другая", "другое", "другие", "другого",
    "самый", "самая", "самое", "самые", "самого",
    "весь", "вся", "все", "всех", "всем", "всеми",
    "какой", "какая", "какое", "какие", "какого",
    "быть", "есть", "было", "будет", "были",
    "и", "в", "во", "не", "на", "с", "по", "из", "за", "от",
    "до", "к", "о", "об", "у", "без",
    "для", "при", "через", "между", "над", "под", "перед",
    "после", "сквозь", "внутри",
    "а", "но", "или", "да", "же", "ж", "бы", "пусть",
    "ни", "неизвестно", "неизвестным",
}

#: Русские окончания существительных для стемминга.
_NOUN_SUFFIXES = (
    "а", "я", "о", "е", "и", "ы", "ь", "й",
    "ам", "ям", "ах", "ях", "ами", "ями",
    "ов", "ев", "ей", "ий", "ых", "их",
    "у", "ю", "ему", "им",
)

#: Ключевые слова для классификации типа реальной сущности (минимум).
_TYPE_KEYWORDS: dict[ElementType, list[str]] = {
    ElementType.PERSON: [
        "человек", "личность", "персонаж", "герой",
        "жрец", "жрица", "странник", "отшельник", "монах",
        "старик", "старуха", "маг", "воин", "страж",
        "отец", "мать", "сын", "дочь", "брат", "сестра",
        "друг", "враг", "гость", "хозяин", "хозяйка",
        "фигура", "фигуры", "фигуре", "фигуру",
    ],
    ElementType.PLACE: [
        "пещера", "пещеры", "пещере", "пещеру", "пещеру",
        "долина", "гора", "река", "озеро", "море",
        "лес", "город", "деревня", "село", "храм", "башня",
        "мост", "дорога", "тропа", "парк", "сад", "остров",
    ],
    ElementType.ARTIFACT: [
        "меч", "клинок", "щит", "кольцо", "амулет", "книга",
        "свиток", "факел", "лампа", "чаша",
    ],
    ElementType.IMAGE: [
        "изваяние", "статуя", "скульптура", "образ", "символ",
        "знак", "эмблема",
    ],
    ElementType.CONCEPT: [
        "безмятежность", "величественность", "одиночество",
        "неподвижность", "смысл", "идея", "тема", "мотив",
        "философия", "время", "пространство",
    ],
    ElementType.EVENT: [
        "событие", "происшествие", "инцидент", "случай",
    ],
}


#: Путь к документу книги с точными цитатами и идентификаторами абзацев.
_BOOK_DOC_PATH = Path(__file__).resolve().parents[3] / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"


def _load_book_paragraphs() -> list[dict]:
    """Загрузить абзацы книги с их идентификаторами для проверки точного совпадения."""
    try:
        with open(_BOOK_DOC_PATH, encoding="utf-8") as f:
            data = json.load(f)
        paragraphs = data.get("content", {}).get("paragraphs", [])
        result: list[dict] = []
        for para in paragraphs:
            result.append(
                {
                    "id": para.get("id", "unknown"),
                    "chapter_id": para.get("chapter_id", "unknown"),
                    "chapter_title": para.get("chapter_title", ""),
                    "chapter_number": para.get("chapter_number", 0),
                    "text": para.get("text", ""),
                }
            )
        return result
    except Exception:
        return []


# Загружаем абзацы один раз при импорте модуля.
_BOOK_PARAGRAPHS: list[dict] = _load_book_paragraphs()


def _normalize_text(text: str) -> str:
    """Нормализовать текст для сравнения: убрать лишние пробелы, привести к нижнему регистру,
    нормализовать ё->е для нечувствительного к Ё/Е сравнения."""
    text = text.lower().replace("ё", "е")
    return " ".join(text.split())


def _find_book_source(text: str) -> Optional[dict]:
    """Найти точное совпадение текста в corpora книги.

    Возвращает dict с id, chapter_id, chapter_title, chapter_number
    или None, если точного совпадения нет.
    """
    normalized_text = _normalize_text(text)
    for para in _BOOK_PARAGRAPHS:
        para_text = _normalize_text(para["text"])
        if para_text == normalized_text:
            return para
    return None


@dataclass
class ExtractionResult:
    """Результат извлечения элементов из сцены."""

    scene_text: str
    real_entities: list[WorldDevelopmentElement] = field(default_factory=list)
    """Реальные объекты сцены (PLACE, PERSON, ARTIFACT и т.д.)."""
    images: list[WorldDevelopmentElement] = field(default_factory=list)
    """Художественные образы и метафоры (не реальные объекты)."""
    attributes: list[WorldDevelopmentElement] = field(default_factory=list)
    """Признаки и свойства сцены."""
    unresolved: list[str] = field(default_factory=list)
    """Слова, не отнесены ни к одной категории."""

    def all_elements(self) -> list[WorldDevelopmentElement]:
        return self.real_entities + self.images + self.attributes

    def to_dict(self) -> dict:
        return {
            "scene_text": self.scene_text,
            "real_entities": [e.to_summary() for e in self.real_entities],
            "images": [e.to_summary() for e in self.images],
            "attributes": [e.to_summary() for e in self.attributes],
            "unresolved": self.unresolved,
            "total": len(self.all_elements()),
        }


def _stem(word: str) -> str:
    """Упрощённый стеммер для русского."""
    word = word.lower().strip(".,!?;:\"'()[]«»…–—-")
    for suffix in _NOUN_SUFFIXES:
        if len(word) - len(suffix) >= 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    # Для слов на -а (пещера → пешер)
    if len(word) > 4 and word.endswith("а"):
        return word[:-1]
    return word


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[а-яёa-zA-Z0-9]+", text.lower())]


def _is_stop(word: str) -> bool:
    return word in _STOP_WORDS or len(word) < 3


def _classify_type(name: str) -> ElementType:
    """Определить тип реальной сущности по ключевым словам.

    Если слово не совпадает ни с одним ключевым словом — возвращает
    ElementType.CONCEPT (неопределённый тип, не ЧЕЛОВЕК).
    """
    name_lower = name.lower()
    name_stem = _stem(name_lower)
    scores: dict[ElementType, int] = {et: 0 for et in ElementType}
    for etype, keywords in _TYPE_KEYWORDS.items():
        for kw in keywords:
            kw_stem = _stem(kw)
            if kw_stem == name_stem or kw_stem in name_lower or name_stem in kw_stem:
                scores[etype] += 1
            if kw.lower() in name_lower:
                scores[etype] += 2
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else ElementType.CONCEPT


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"[.!?…]+", text)
    return [p.strip() for p in parts if p.strip()]


def _find_comparison_objects(text: str) -> list[str]:
    """Найти объекты сравнений (художественные образы).

    Ищем шаблон: «словно/как/подобно + существительное».
    Это сравнение, а не реальный объект в сцене.
    """
    objects: list[str] = []
    pattern = re.compile(
        rf"(?:{'|'.join(_COMPARISON_WORDS)})\s+([а-яёa-z]+(?:\s+[а-яёa-z]+)?)",
        re.IGNORECASE,
    )
    for m in pattern.finditer(text):
        obj = m.group(1).strip().lower()
        words = obj.split()
        if words:
            last = words[-1]
            if not _is_stop(last) and len(last) >= 3:
                objects.append(last)
    return objects


def _find_real_objects(text: str) -> list[str]:
    """Найти реальные объекты сцены (существительные, не признаки и не образы).

    Ищет все значимые существительные (длина >= 4, не стоп-слова),
    исключая прилагательные-признаки и слова сравнения.
    Реальные объекты — это те, которые совпадают с ключевыми словами
    типов PLACE, PERSON, ARTIFACT и т.д.
    """
    objects: list[str] = []
    comparison_spans: list[tuple[int, int]] = []
    for m in re.finditer(
        rf"(?:{'|'.join(_COMPARISON_WORDS)})\s+([а-яёa-z]+(?:\s+[а-яёa-z]+)?)",
        text,
        re.IGNORECASE,
    ):
        comparison_spans.append((m.start(), m.end()))

    def _in_comparison(start: int, end: int) -> bool:
        return any(s <= start < e or s < end <= e for s, e in comparison_spans)

    # Все значимые слова сцены (включая со строчной буквы)
    all_content = [w for w in _words(text) if not _is_stop(w) and len(w) >= 4]

    for w in all_content:
        # Исключаем прилагательные-признаки (они идут в attributes)
        stem = _stem(w)
        is_attribute = any(
            w.startswith(a) or stem.startswith(a) for a in _ATTRIBUTE_WORDS
        )
        if is_attribute:
            continue
        # Исключаем слова из сравнений (художественные образы идут в images)
        # Находим все вхождения слова в тексте и проверяем каждое
        word_start = 0
        is_comparison = False
        while True:
            pos = text.lower().find(w, word_start)
            if pos == -1:
                break
            if _in_comparison(pos, pos + len(w)):
                is_comparison = True
                break
            word_start = pos + 1
        if is_comparison:
            continue
        objects.append(w)

    # Дедуп, порядок сохраняется
    seen: set[str] = set()
    unique: list[str] = []
    for c in objects:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    return unique


def _find_attributes(text: str) -> list[str]:
    """Найти признаки и свойства (прилагательные).

    Это свойства объектов, а не независимые сущности мира.
    """
    attrs: list[str] = []
    for w in _words(text):
        if len(w) < 4:
            continue
        stem = _stem(w)
        if any(w.startswith(a) or stem.startswith(a) for a in _ATTRIBUTE_WORDS):
            if not _is_stop(w):
                attrs.append(w)
    # Дедуп
    seen: set[str] = set()
    unique: list[str] = []
    for a in attrs:
        if a not in seen:
            seen.add(a)
            unique.append(a)
    return unique


def extract_from_scene(
    scene_text: str,
    chapter: Optional[str] = None,
    paragraph: Optional[str] = None,
    source: str = "book",
) -> ExtractionResult:
    """Извлечь элементы мира из текста сцены.

    Разделяет:
    - реальные объекты (PLACE, PERSON, ARTIFACT) — сущности мира;
    - художественные образы (Image) — сравнения, метафоры (не реальные объекты);
    - признаки (Attribute) — свойства объектов.

    Утверждения уровня SOURCE присваиваются только если текст сцены точно
    совпадает с фрагментом из corpora книги (BOOK_DOCUMENT.json).
    Произвольный текст от пользователя не объявляется SOURCE автоматически.

    Утверждения «Реальный объект X упомянут в сцене», «Художественный образ Y —
    сравнение» и «Признак Z — свойство» носят мета-характер и не являются
    цитатой из книги, поэтому им не присваивается SOURCE.
    """
    result = ExtractionResult(scene_text=scene_text)

    real_objects = _find_real_objects(scene_text)
    comparison_objects = _find_comparison_objects(scene_text)
    attributes = _find_attributes(scene_text)

    # Точное совпадение с книгой — единственный источник SOURCE.
    book_match = _find_book_source(scene_text)
    scene_claim = None
    if book_match:
        scene_claim = Claim(
            text=scene_text,
            provenance=ProvenanceCategory.SOURCE,
            confidence=1.0,
            source_ref=f"book:chapter_{book_match['chapter_id']}:{book_match['id']}",
        )

    used_real: set[str] = set()
    for cand in real_objects:
        if cand in used_real:
            continue
        etype = _classify_type(cand)
        name = cand.capitalize()
        used_real.add(cand)

        element = WorldDevelopmentElement(
            type=etype,
            name=name,
            source_scene=SourceScene(
                chapter=chapter,
                paragraph=paragraph,
                text=scene_text,
                source=source,
            ),
        )
        element.add_claim(Claim(
            text=f"Реальный объект '{name}' упомянут в сцене",
            provenance=ProvenanceCategory.INFERRED,
            confidence=0.7,
            source_ref=f"scene:{chapter or 'unknown'}:{paragraph or 'unknown'}",
        ))
        if scene_claim:
            element.add_claim(scene_claim.model_copy())
        result.real_entities.append(element)

    used_image: set[str] = set()
    for cand in comparison_objects:
        if cand in used_image:
            continue
        name = cand.capitalize()
        used_image.add(cand)

        element = WorldDevelopmentElement(
            type=ElementType.IMAGE,
            name=name,
            source_scene=SourceScene(
                chapter=chapter,
                paragraph=paragraph,
                text=scene_text,
                source=source,
            ),
        )
        element.add_claim(Claim(
            text=f"Художественный образ '{name}' — сравнение в сцене, не реальный объект",
            provenance=ProvenanceCategory.INFERRED,
            confidence=0.6,
            source_ref=f"scene:{chapter or 'unknown'}:{paragraph or 'unknown'}",
        ))
        if scene_claim:
            element.add_claim(scene_claim.model_copy())
        result.images.append(element)

    used_attr: set[str] = set()
    for cand in attributes:
        if cand in used_attr:
            continue
        name = cand.capitalize()
        used_attr.add(cand)

        element = WorldDevelopmentElement(
            type=ElementType.CONCEPT,
            name=name,
            source_scene=SourceScene(
                chapter=chapter,
                paragraph=paragraph,
                text=scene_text,
                source=source,
            ),
        )
        element.add_claim(Claim(
            text=f"Признак '{name}' — свойство объекта сцены",
            provenance=ProvenanceCategory.INFERRED,
            confidence=0.6,
            source_ref=f"scene:{chapter or 'unknown'}:{paragraph or 'unknown'}",
        ))
        if scene_claim:
            element.add_claim(scene_claim.model_copy())
        result.attributes.append(element)

    # Не распознанные слова
    all_recognized = used_real | used_image | used_attr
    content_words = [w for w in _words(scene_text) if not _is_stop(w) and len(w) >= 4]
    result.unresolved = [
        w for w in content_words
        if w not in all_recognized
    ][:10]

    return result