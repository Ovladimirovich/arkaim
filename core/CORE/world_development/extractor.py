"""World Development Extractor — извлечение смысловых элементов из произвольной сцены.

Вход: произвольный текст сцены (предложение, абзац, фрагмент книги).
Выход: набор элементов мира с утверждениями уровня происхождения.

Разделение сущностей:
- RealEntity — реальные объекты мира (PERSON, PLACE, EVENT, ARTIFACT);
- Image — художественные образы и метафоры (IMAGE);
- Attribute — свойства и понятия мира (CONCEPT).

Извлекаются только значимые объекты мира, а не отдельные слова сцены:
- слово из доменного словаря типов (_TYPE_KEYWORDS) — с определённым типом;
- правильное имя (заглавная буква не в начале предложения) — с типом из
  _PROPER_NOUN_TYPES или из контекста;
- прилагательное-признак — свойство объекта.

Метафоры и сравнения не превращаются автоматически в реальные объекты мира.
Тип неопределённых существ не считается человеком без подтверждения.

Утверждения уровня SOURCE присваиваются только если текст сцены точно совпадает
с фрагментом из corpora книги (BOOK_DOCUMENT.json). Произвольный текст от
пользователя не объявляется SOURCE автоматически. Сцена может содержать
несколько абзацев книги — тогда каждый найденный абзац даёт отдельное
SOURCE-утверждение с буквальным текстом этого абзаца.

SOURCE прикрепляется только к тем элементам, чей опорный фрагмент реально
присутствует в этом абзаце. Если связь не установлена — элемент получает
только INFERRED-утверждение с пометкой о недостаточности доказательств.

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
    VerificationStatus,
    WorldDevelopmentElement,
)

#: Предлоги, после которых идёт место (используются для определения типа
#: правильного имени, которого нет в словаре).
_PLACE_PREPS = {"в", "во", "из", "на", "у", "около", "возле", "внутри", "к"}

#: Однозначные маркеры художественного сравнения: после них всегда образ.
#: Локативы («среди», «между») сюда не входят, иначе «Среди мириад звездных
#: систем» давало бы ложный образ.
_UNAMBIGUOUS_COMPARISON_MARKERS = ("словно", "подобно", "похоже", "как будто", "как бы")

#: Неоднозначный маркер: «как» может быть союзом, а не сравнением.
_AMBIGUOUS_COMPARISON_MARKERS = ("как",)

#: Все маркеры, отсортированные по убыванию длины, чтобы «как будто» и
#: «как бы» не перебивались более коротким «как».
_COMPARISON_MARKERS = tuple(
    sorted(
        _UNAMBIGUOUS_COMPARISON_MARKERS + _AMBIGUOUS_COMPARISON_MARKERS,
        key=len,
        reverse=True,
    )
)

#: Местоимения и возвратные слова, после которых «как» — союз.
_PRONOUNS = {
    "его", "её", "ей", "им", "ими", "им", "нас", "нам", "вас", "вам",
    "меня", "тебя", "тебе", "себя", "себе", "он", "она", "они", "оно",
    "я", "ты", "мы", "вы", "сам", "сама", "само", "сами", "свой", "своя",
}

#: Слова, после которых «как» заведомо является союзом, а не сравнением.
_CONJUNCTION_FOLLOWERS = {
    "всегда", "впервые", "нежно", "раз", "будто", "ещё", "еще", "уже",
    "порой", "затем", "наконец", "вновь", "опять", "очень", "почти",
    "совсем", "слишком", "особенно", "более", "менее", "итак", "конечно",
    "вероятно", "возможно", "разумеется", "например", "следовательно",
    "потому", "поэтому", "кажется", "должно", "можно", "нужно", "надо",
    "следует", "прекрасно", "происходить", "позже",
}

#: Окончания форм глагола, которые почти всегда означают глагол.
#: Инфинитив, прошедшее время, 2-е лицо, причастие.
_HARD_VERB_ENDINGS = (
    "ться", "тся", "ешь", "ёшь", "ишь", "ены", "аны", "яны",
    "ть", "л", "ло", "ли", "учи", "ачи", "ячи",
)

#: Окончания 3-го лица настоящего времени — в сравнении допустимы
#: («как газы отравляют землю»).
_SOFT_VERB_ENDINGS = ("ет", "ёт", "ит", "ат", "ят", "ут", "ют")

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

#: Слова, которые в книге иногда стоят с заглавной буквы, но не являются
#: правильными именами (местоимения, союзы, наречия).
_NOT_PROPER_NOUNS = {
    "ты", "я", "мы", "вы", "он", "она", "они", "оно",
    "что", "но", "и", "в", "как", "а", "все", "всё", "ещё", "еще",
    "ведь", "именно", "также", "ныне", "поэтому", "когда", "если",
}

#: Русские окончания существительных для стемминга.
_NOUN_SUFFIXES = (
    "а", "я", "о", "е", "и", "ы", "ь", "й",
    "ам", "ям", "ах", "ях", "ами", "ями",
    "ов", "ев", "ей", "ий", "ых", "их",
    "у", "ю", "ему", "им", "ом", "ем",
)


def _stem(word: str) -> str:
    """Упрощённый стеммер для русского."""
    word = word.lower().strip(".,!?;:\"'()[]«»…–—-")
    for suffix in _NOUN_SUFFIXES:
        if len(word) - len(suffix) >= 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    # Для слов на -а (пещера → пещер)
    if len(word) > 4 and word.endswith("а"):
        return word[:-1]
    return word


#: Признаки (прилагательные) сцены и каноническое имя соответствующего понятия.
_ATTRIBUTE_WORDS = {
    "безмятежн": "Безмятежность",
    "величествен": "Величественность",
    "неподвижн": "Неподвижность",
    "одинок": "Одиночество",
    "каменн": "Каменный",
    "мрачн": "Мрачный",
    "светл": "Светлый",
    "тёмн": "Тёмный",
    "стар": "Старый",
    "молод": "Молодой",
    "высок": "Высокий",
    "низк": "Низкий",
    "велик": "Великий",
    "маленьк": "Маленький",
    "сильн": "Сильный",
    "слаб": "Слабый",
    "тверд": "Твёрдый",
    "мягк": "Мягкий",
    "холодн": "Холодный",
    "тёпл": "Тёплый",
    "глубок": "Глубокий",
    "широк": "Широкий",
    "узк": "Узкий",
}

#: Доменный словарь типов мира: значимые объекты книги.
_TYPE_KEYWORDS: dict[ElementType, list[str]] = {
    ElementType.PERSON: [
        "человек", "личность", "персонаж", "герой",
        "жрец", "жрица", "странник", "отшельник", "монах",
        "старик", "старуха", "маг", "воин", "страж",
        "отец", "мать", "сын", "дочь", "брат", "сестра",
        "друг", "враг", "гость", "хозяин", "хозяйка",
        "фигура", "фигуры", "фигуре", "фигуру",
        "ученик", "последователь", "пророк", "адепт", "спутник",
        "соратник", "соплеменник", "сородич", "пришелец",
        "архат", "посвящённый", "наставник", "учитель",
        "целитель", "хранитель", "воитель",
    ],
    ElementType.PLACE: [
        "пещера", "пещеры", "пещере", "пещеру",
        "долина", "гора", "река", "озеро", "море",
        "лес", "город", "деревня", "село", "храм", "башня",
        "мост", "дорога", "тропа", "парк", "сад", "остров",
        "планета", "звезда", "галактика", "вселенная", "космос",
        "земля", "океания", "аркаим", "атлантика", "гиперборея",
        "предгорие", "сопка", "перевал", "равнина", "пустыня",
        "берег", "страна", "община", "поселение",
        "обитель", "крепость", "рудник", "шахта", "гавань",
        "ущелье", "водопад", "источник",
    ],
    ElementType.EVENT: [
        "событие", "происшествие", "инцидент", "случай",
        "пробуждение", "консервация", "преобразование", "возрождение",
        "путешествие", "поход", "экспедиция", "миссия",
        "война", "сражение", "битва", "осада", "поражение",
        "праздник", "ритуал", "обряд", "посвящение", "инициация",
        "встреча", "собрание", "учительство", "реинкарнинация",
        "катастрофа", "катаклизм", "изгнание", "гибель",
        "возведение", "строительство", "восстание",
    ],
    ElementType.ARTIFACT: [
        "меч", "клинок", "щит", "кольцо", "амулет", "книга",
        "свиток", "факел", "лампа", "чаша",
        "кристалл", "камень", "посох", "зеркало", "одежда",
        "оружие", "сосуд", "монета", "медальон", "реликвия",
        "аппарат", "механизм", "прибор", "герб", "печать",
        "кольчуга", "секира", "топор", "лук", "арбалет",
    ],
    ElementType.IMAGE: [
        "изваяние", "статуя", "скульптура", "образ", "символ",
        "знак", "эмблема", "призрак", "видение", "тень",
        "сияние", "картина", "портрет", "ореол", "нимб",
    ],
    ElementType.CONCEPT: [
        "безмятежность", "величественность", "одиночество",
        "неподвижность", "смысл", "идея", "тема", "мотив",
        "философия", "время", "пространство",
        "учение", "истина", "знание", "мудрость", "вера",
        "любовь", "жизнь", "смерть", "сознание", "энергия",
        "сила", "свет", "тьма", "милосердие", "спасение",
        "путь", "судьба", "карма", "разум", "душа", "природа",
        "закон", "порядок", "хаос", "будущее", "прошлое",
        "настоящее", "материя", "форма", "частота", "вибрация",
        "волна", "равновесие", "гармония", "свобода", "долг",
        "честь", "совесть", "дружба", "род", "племя", "народ",
        "человечество", "мир", "эволюция", "цивилизация",
        "империя", "культура", "язык", "общение", "тайна",
        "загадка", "идеал", "уединение",
    ],
}

#: Типы правильных имён мира: префикс -> (тип, каноническое имя).
#: Совпадение — по самому длинному префиксу, поэтому «световит» не путается
#: со «свет», а «гипербореец» — с «гиперборея».
_PROPER_NOUN_TYPES: dict[str, tuple[ElementType, str]] = {
    # PERSON
    "велиусмус": (ElementType.PERSON, "Велиусмус"),
    "гипербореец": (ElementType.PERSON, "Гипербореец"),
    "посвящённ": (ElementType.PERSON, "Посвящённые"),
    "посвященн": (ElementType.PERSON, "Посвящённые"),
    "наставник": (ElementType.PERSON, "Наставник"),
    "световит": (ElementType.PERSON, "Световит"),
    "мирослав": (ElementType.PERSON, "Мирослав"),
    "посредник": (ElementType.PERSON, "Посредник"),
    "велик": (ElementType.PERSON, "Велик"),
    "славн": (ElementType.PERSON, "Славный"),
    "учител": (ElementType.PERSON, "Учитель"),
    "вера": (ElementType.PERSON, "Вера"),
    # PLACE
    "гиперборе": (ElementType.PLACE, "Гиперборея"),
    "предгори": (ElementType.PLACE, "Предгория"),
    "рипейск": (ElementType.PLACE, "Рипейские предгория"),
    "вселенн": (ElementType.PLACE, "Вселенная"),
    "галактик": (ElementType.PLACE, "Галактика"),
    "атлантик": (ElementType.PLACE, "Атлантика"),
    "океан": (ElementType.PLACE, "Океания"),
    "аркаим": (ElementType.PLACE, "Аркаим"),
    "космо": (ElementType.PLACE, "Космос"),
    "земл": (ElementType.PLACE, "Земля"),
    "север": (ElementType.PLACE, "Север"),
    "сопк": (ElementType.PLACE, "Сопки"),
    # EVENT
    # «Кали» и «Сати» в книге встречаются только как часть названия эпохи
    # («Кали Юги», «Сати Юги»), поэтому «Юг/Юги» отдельным префиксом не
    # являются: имя эпохи собирается по первому слову.
    "кали": (ElementType.EVENT, "Кали Юги"),
    "сати": (ElementType.EVENT, "Сати Юги"),
    # CONCEPT
    "иерарх": (ElementType.CONCEPT, "Иерархия Света"),
    "высш": (ElementType.CONCEPT, "Высший Мир"),
    "истин": (ElementType.CONCEPT, "Истина"),
    "учени": (ElementType.CONCEPT, "Учение"),
    "разум": (ElementType.CONCEPT, "Разум"),
    "свет": (ElementType.CONCEPT, "Свет"),
}

#: Правильные имена, отсортированные по убыванию длины префикса.
_PROPER_NOUN_KEYS = sorted(_PROPER_NOUN_TYPES, key=len, reverse=True)

#: Индекс доменного словаря: основа слова -> (тип, каноническое имя).
_KEYWORD_INDEX: dict[str, tuple[ElementType, str]] = {}
for _etype, _keywords in _TYPE_KEYWORDS.items():
    for _kw in _keywords:
        _KEYWORD_INDEX.setdefault(_stem(_kw), (_etype, _kw.capitalize()))

#: Типы, которые относятся к реальным объектам мира (не образы и не понятия).
_REAL_TYPES = (
    ElementType.PERSON,
    ElementType.PLACE,
    ElementType.EVENT,
    ElementType.ARTIFACT,
)

#: Минимальная длина абзаца книги для признания его самостоятельной цитатой.
_MIN_PARAGRAPH_LEN = 15


@dataclass(frozen=True)
class Candidate:
    """Извлечённый кандидат элемента мира.

    ``word`` — опорный фрагмент как в тексте сцены (по нему проверяется,
    подтверждает ли абзац книги этот элемент). ``name`` — каноническое имя
    элемента, ``type`` — его категория.
    """

    word: str
    name: str
    type: ElementType
    tentative: bool = False
    """Связь с источником неоднозначна: текстовое совпадение есть,
    но характер конструкции не подтверждён (например, маркер «как»,
    который может быть союзом)."""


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


def _find_book_source(text: str) -> list[dict]:
    """Найти все точные совпадения текста сцены с абзацами книги.

    Сцена может состоять из одного или нескольких абзацев книги. Для каждого
    найденного абзаца возвращается dict с id, chapter_id, chapter_title,
    chapter_number и text. Если точного совпадения нет — пустой список.

    Совпадение считается точным, если сцена равна абзацу или содержит его
    целиком. Сравнение идёт на нормализованных текстах (нижний регистр,
    ё->е, схлнутые пробелы), поэтому различие в ё/е и пробелах не мешает.
    Произвольный текст и пересказ не совпадают с абзацем и SOURCE не получают.
    """
    normalized_text = _normalize_text(text)
    if not normalized_text:
        return []
    matches: list[dict] = []
    for para in _BOOK_PARAGRAPHS:
        para_text = _normalize_text(para["text"])
        if len(para_text) < _MIN_PARAGRAPH_LEN:
            continue
        if para_text == normalized_text or para_text in normalized_text:
            matches.append(para)
    return matches


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[а-яёa-zA-Z0-9]+", text.lower())]


def _is_stop(word: str) -> bool:
    return word in _STOP_WORDS or len(word) < 3


def _tokenize(text: str) -> list[tuple[str, int]]:
    """Слова текста вместе с их позициями."""
    return [(m.group(0), m.start()) for m in re.finditer(r"[А-Яа-яЁёA-Za-z0-9-]+", text)]


def _is_sentence_initial(text: str, pos: int) -> bool:
    """Первое ли это буквенное слово предложения (после точки/знака конца)."""
    prefix = text[:pos]
    cut = max(prefix.rfind("."), prefix.rfind("!"), prefix.rfind("?"), prefix.rfind("…"))
    return not any(ch.isalpha() for ch in prefix[cut + 1:])


def _comparison_spans(text: str) -> list[tuple[int, int]]:
    """Границы сравнительных оборотов («словно каменное изваяние»)."""
    spans: list[tuple[int, int]] = []
    for m in re.finditer(
        rf"(?:{'|'.join(_COMPARISON_MARKERS)})\s+([а-яёa-z]+(?:\s+[а-яёa-z]+)?)",
        text,
        re.IGNORECASE,
    ):
        spans.append((m.start(), m.end()))
    return spans


def _iter_comparisons(text: str):
    """Перебирает сравнительные обороты: (маркер, однозначность, сырой захват)."""
    pattern = re.compile(
        rf"(?:{'|'.join(_COMPARISON_MARKERS)})\s+([а-яёa-z]+(?:\s+[а-яёa-z]+)?)",
        re.IGNORECASE,
    )
    for m in pattern.finditer(text):
        captured = m.group(1)
        head = m.group(0)[: len(m.group(0)) - len(captured)].strip().lower()
        yield head, head in _UNAMBIGUOUS_COMPARISON_MARKERS, captured


def _looks_like_verb(word: str, endings: tuple[str, ...]) -> bool:
    """Похоже ли слово на форму глагола (по окончанию)."""
    for ending in endings:
        if len(word) > len(ending) + 2 and word.endswith(ending):
            return True
    return False


def _is_conjunction_context(captured: str) -> bool:
    """Является ли «как» в данном месте союзом, а не сравнением.

    Союзная конструкция опознаётся по слову сразу после маркера:
    функциональное слово, местоимение, наречие или форма глагола. Во втором
    слове оборот отбрасывается только при жёстких глагольных формах:
    сравнение может быть целым предложением («как газы отравляют землю»).
    """
    words = captured.split()
    if not words:
        return True
    first = words[0].lower()
    if first in _STOP_WORDS or first in _PRONOUNS or first in _CONJUNCTION_FOLLOWERS:
        return True
    if _looks_like_verb(first, _HARD_VERB_ENDINGS + _SOFT_VERB_ENDINGS):
        return True
    if len(words) > 1 and _looks_like_verb(words[1].lower(), _HARD_VERB_ENDINGS):
        return True
    return False


def _extend_anchor(text: str, end: int, canonical: str) -> str:
    """Расширяет якорь до полного составного имени, если оно есть в тексте.

    «Рипейских» → «Рипейских предгорий», «Высшим» → «Высшим Миром».
    Возвращает только те слова, которые действительно есть в тексте.
    """
    parts = canonical.split()
    if len(parts) < 2:
        return ""
    consumed = [parts[0]]
    pos = end
    for expected in parts[1:]:
        m = re.match(r"\s+([А-Яа-яЁё-]+)", text[pos:])
        if not m:
            break
        token = m.group(1)
        token_stem = _stem(token)
        expected_stem = _stem(expected)
        if not (token_stem.startswith(expected_stem) or expected_stem.startswith(token_stem)):
            break
        consumed.append(token)
        pos += m.end()
    return " ".join(consumed) if len(consumed) > 1 else ""


def _proper_noun_type(word: str, previous_word: str) -> tuple[ElementType, str]:
    """Определить тип правильного имени.

    Сначала — по словарю имён. Затем — по доменному словарю типов (тогда
    «Миром» даёт каноническое «Мир»). Если имя неизвестно — по контексту:
    после предлога места считается местом, иначе это понятие (CONCEPT),
    а не человек: человеком неопределённое существо не считается.
    """
    lower = word.lower()
    for key in _PROPER_NOUN_KEYS:
        if lower.startswith(key):
            return _PROPER_NOUN_TYPES[key]
    entry = _KEYWORD_INDEX.get(_stem(lower))
    if entry is not None:
        return entry
    if previous_word.lower() in _PLACE_PREPS:
        return ElementType.PLACE, word.capitalize()
    return ElementType.CONCEPT, word.capitalize()


def _attribute_name(word: str) -> Optional[str]:
    """Каноническое имя понятия, если слово — признак сцены."""
    lower = word.lower()
    for prefix, name in _ATTRIBUTE_WORDS.items():
        if lower.startswith(prefix):
            return name
    return None


def _collect_candidates(text: str) -> tuple[list[Candidate], list[Candidate]]:
    """Собрать кандидатов реальных объектов и понятий за один проход.

    Возвращает (реальные объекты, понятия). Тип определяется доменным
    словарём или правильным именем; слова, не относящиеся ни к одному типу
    (наречия, глаголы, причастия, общие существительные вроде «пределы» или
    «месте»), элементами не становятся.
    """
    real: list[Candidate] = []
    concepts: list[Candidate] = []
    seen: set[str] = set()
    spans = _comparison_spans(text)
    tokens = _tokenize(text)

    def _in_comparison(start: int, end: int) -> bool:
        return any(s <= start < e or s < end <= e for s, e in spans)

    previous_word = ""
    previous_was_proper = False
    previous_end = -1
    for word, pos in tokens:
        lower = word.lower()
        gap = text[previous_end:pos] if previous_end >= 0 else ""
        # Слово продолжает правильное имя, только если стоит сразу за ним
        # без знаков препинания: «Рипейских предгорий» — продолжение,
        # «Наставников, город» — нет.
        continues_name = previous_was_proper and bool(gap) and not re.search(r"[^\s]", gap)

        if _is_stop(lower) or _in_comparison(pos, pos + len(word)):
            previous_word = lower
            previous_was_proper = False
            previous_end = pos + len(word)
            continue

        entry = _KEYWORD_INDEX.get(_stem(lower))
        is_proper = (
            word[0].isupper()
            and not _is_sentence_initial(text, pos)
            and lower not in _NOT_PROPER_NOUNS
        )

        candidate: Optional[Candidate] = None
        bucket: Optional[list[Candidate]] = None
        if continues_name:
            # Слово продолжает правильное имя («Высшим Миром», «Рипейских
            # предгорий») — отдельным элементом не становится.
            pass
        elif is_proper:
            etype, canonical = _proper_noun_type(word, previous_word)
            anchor = word
            extended = _extend_anchor(text, pos + len(word), canonical)
            if extended:
                anchor = extended
            candidate = Candidate(word=anchor, name=canonical, type=etype)
            bucket = concepts if etype == ElementType.CONCEPT else real
        elif entry is not None:
            etype, canonical = entry
            if etype == ElementType.CONCEPT:
                candidate = Candidate(word=word, name=canonical, type=etype)
                bucket = concepts
            elif etype in _REAL_TYPES:
                candidate = Candidate(word=word, name=canonical, type=etype)
                bucket = real

        if candidate is not None and bucket is not None and candidate.name not in seen:
            seen.add(candidate.name)
            bucket.append(candidate)
        previous_was_proper = is_proper
        previous_word = lower
        previous_end = pos + len(word)

    return real, concepts


def _find_real_objects(text: str) -> list[Candidate]:
    """Найти реальные объекты мира (PERSON, PLACE, EVENT, ARTIFACT)."""
    real, _ = _collect_candidates(text)
    return real


def _find_concepts(text: str) -> list[Candidate]:
    """Найти понятия мира (CONCEPT) из доменного словаря и правильных имён."""
    _, concepts = _collect_candidates(text)
    return concepts


def _find_comparison_objects(text: str) -> list[Candidate]:
    """Найти художественные образы (IMAGE) — сравнения и метафоры.

    Однозначные маркеры («словно», «подобно», «похоже», «как будто», «как бы»)
    всегда дают образ. Неоднозначный маркер «как» даёт образ, только если
    конструкция заведомо не союзная; союзные отбрасываются. Образы, найденные
    по неоднозначному маркеру, помечаются tentative: текстовое совпадение
    есть, но сравнительный характер конструкции не подтверждён.
    """
    candidates: list[Candidate] = []
    seen: set[str] = set()
    for marker, unambiguous, captured in _iter_comparisons(text):
        if not unambiguous and _is_conjunction_context(captured):
            continue
        words = [w for w in captured.split() if not _is_stop(w)]
        meaningful = [w for w in words if w not in _NOT_PROPER_NOUNS]
        if not meaningful:
            continue
        # Оставляем только значимую часть оборота (до двух слов).
        anchor = " ".join(meaningful[-2:]) if len(meaningful) > 1 else meaningful[-1]
        name = anchor.capitalize()
        if name in seen:
            continue
        seen.add(name)
        candidates.append(
            Candidate(
                word=anchor,
                name=name,
                type=ElementType.IMAGE,
                tentative=not unambiguous,
            )
        )
    return candidates


def _find_attributes(text: str) -> list[Candidate]:
    """Найти признаки и свойства сцены (CONCEPT).

    Это свойства объектов, а не независимые сущности мира. Признаки внутри
    сравнительного оборота не выделяются отдельно — они принадлежат образу
    («каменное изваяние» — это образ, а не «каменный» + «изваяние»).
    """
    candidates: list[Candidate] = []
    seen: set[str] = set()
    spans = _comparison_spans(text)

    def _in_comparison(start: int, end: int) -> bool:
        return any(s <= start < e or s < end <= e for s, e in spans)

    for word, pos in _tokenize(text):
        lower = word.lower()
        if _is_stop(lower):
            continue
        if word[0].isupper() and not _is_sentence_initial(text, pos):
            # Правильные имена не считаются признаками.
            continue
        if _in_comparison(pos, pos + len(word)):
            continue
        name = _attribute_name(lower)
        if name is None or name in seen:
            continue
        seen.add(name)
        candidates.append(Candidate(word=word, name=name, type=ElementType.CONCEPT))
    return candidates


#: Что подтверждает опорный фрагмент — по типу элемента.
_SCOPE_CONFIRMS = {
    ElementType.PLACE: "Подтверждает: в абзаце книги употреблено «{span}» — прямое упоминание этого места.",
    ElementType.PERSON: "Подтверждает: в абзаце книги употреблено «{span}» — прямое упоминание этого лица.",
    ElementType.ARTIFACT: "Подтверждает: в абзаце книги употреблено «{span}» — прямое упоминание этого предмета.",
    ElementType.EVENT: "Подтверждает: в абзаце книги употреблено «{span}» — упоминание этого события.",
    ElementType.IMAGE: "Подтверждает: в абзаце книги употреблено «{span}» — источник художественного образа.",
    ElementType.CONCEPT: "Подтверждает: в абзаце книги употреблено «{span}» — употребление этого понятия.",
}

#: Чего опорный фрагмент не подтверждает — по типу элемента.
_SCOPE_LIMITS = {
    ElementType.PLACE: "Не подтверждает: характеристики, назначение, историю и свойства места, не выраженные этим словом.",
    ElementType.PERSON: "Не подтверждает: роль, поступки, биографию и отношения этого лица, не выраженные этим словом.",
    ElementType.ARTIFACT: "Не подтверждает: свойства, происхождение и принадлежность предмета.",
    ElementType.EVENT: "Не подтверждает: обстоятельства, участников и последствия события.",
    ElementType.IMAGE: "Не подтверждает: реального существования объекта образа.",
    ElementType.CONCEPT: "Не подтверждает: применимости понятия к другим элементам и его трактовки.",
}

#: Граница, общая для всех типов: подтверждение одного слова не переносится
#: на свойства, выраженные другими словами того же абзаца.
_UNIVERSAL_LIMIT = (
    "Не переносит на элемент утверждения, выраженные другими словами того же абзаца."
)

#: Оговорка для сравнений, найденных по неоднозначному маркеру «как».
_TENTATIVE_NOTE = (
    "Текстовое совпадение подтверждено. Сравнительный характер конструкции "
    "не подтверждён: маркер «как» допускает союзное употребление. "
    "Требуется авторская оценка."
)


def mentions_entity(text: str, name: str) -> bool:
    """Упоминает ли текст имя элемента (с учётом словоформ).

    Используется для отсева посторонних цитат: утверждение, в котором
    слово элемента не встречается, не может считаться подтверждением
    этого элемента.
    """
    normalized_text = _normalize_text(text)
    normalized_name = _normalize_text(name)
    if not normalized_name:
        return False
    if normalized_name in normalized_text:
        return True
    name_stem = _stem(normalized_name)
    if not name_stem:
        return False
    for token in normalized_text.split():
        token_stem = _stem(token)
        if not token_stem:
            continue
        if token_stem == name_stem:
            return True
        if len(name_stem) >= 4 and len(token_stem) >= 4 and (
            token_stem.startswith(name_stem) or name_stem.startswith(token_stem)
        ):
            return True
    return False


@dataclass
class ExtractionResult:
    """Результат извлечения элементов из сцены."""

    scene_text: str
    real_entities: list[WorldDevelopmentElement] = field(default_factory=list)
    """Реальные объекты мира (PERSON, PLACE, EVENT, ARTIFACT)."""
    images: list[WorldDevelopmentElement] = field(default_factory=list)
    """Художественные образы и метафоры (IMAGE) — не реальные объекты."""
    attributes: list[WorldDevelopmentElement] = field(default_factory=list)
    """Свойства и понятия мира (CONCEPT) — не реальные объекты."""
    unresolved: list[str] = field(default_factory=list)
    """Слова, не отнесённые ни к одной категории."""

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


def _paragraph_confirms(paragraph_text: str, anchor: str) -> bool:
    """Подтверждает ли абзац конкретный элемент.

    Проверяется буквальное наличие опорного фрагмента (с учётом словоформ).
    Абзац подтверждает элемент только если его опорное слово в этом абзаце
    действительно встречается.
    """
    target = _normalize_text(anchor)
    if not target:
        return False
    normalized = _normalize_text(paragraph_text)
    if target in normalized:
        return True
    target_stem = _stem(target)
    return any(_stem(token) == target_stem for token in normalized.split())


def _make_source_claim(match: dict, element_name: str, anchor: str) -> Claim:
    """SOURCE-утверждение: буквальный текст абзаца + ссылка на него."""
    return Claim(
        text=match["text"],
        provenance=ProvenanceCategory.SOURCE,
        confidence=1.0,
        source_ref=f"book:chapter_{match['chapter_id']}:{match['id']}",
        notes=(
            f"Подтверждает элемент «{element_name}»: опорный фрагмент "
            f"«{anchor}» найден в этом абзаце книги."
        ),
    )


def _make_meta_claim(text: str, provenance: ProvenanceCategory, confidence: float, scene_ref: str, notes: str) -> Claim:
    """Мета-утверждение об элементе (не цитата из книги)."""
    return Claim(
        text=text,
        provenance=provenance,
        confidence=confidence,
        source_ref=scene_ref,
        notes=notes,
    )


def extract_from_scene(
    scene_text: str,
    chapter: Optional[str] = None,
    paragraph: Optional[str] = None,
    source: str = "book",
) -> ExtractionResult:
    """Извлечь элементы мира из текста сцены.

    Разделяет:
    - реальные объекты (PERSON, PLACE, EVENT, ARTIFACT) — сущности мира;
    - художественные образы (IMAGE) — сравнения, метафоры (не реальные объекты);
    - свойства и понятия (CONCEPT) — качества и абстракции мира.

    Утверждения уровня SOURCE присваиваются только если текст сцены точно
    совпадает с фрагментом из corpora книги (BOOK_DOCUMENT.json).
    Произвольный текст от пользователя не объявляется SOURCE автоматически.

    SOURCE прикрепляется к элементу только если опорный фрагмент элемента
    реально присутствует в найденном абзаце книги. Если связь не установлена,
    элемент получает только INFERRED-утверждение со статусом UNVERIFIED —
    подтверждённого происхождения не выдаётся.

    Каждое утверждение получает:
    - evidence_span — точный опорный фрагмент;
    - evidence_scope — что фрагмент подтверждает и чего не подтверждает;
    - verification_status — честное состояние подтверждения.
    """
    result = ExtractionResult(scene_text=scene_text)

    real_candidates = _find_real_objects(scene_text)
    concept_candidates = _find_concepts(scene_text)
    image_candidates = _find_comparison_objects(scene_text)
    attribute_candidates = _find_attributes(scene_text)

    # Точное совпадение с книгой — единственный источник SOURCE.
    book_matches = _find_book_source(scene_text)
    scene_ref = f"scene:{chapter or 'unknown'}:{paragraph or 'unknown'}"
    scene_matched = bool(book_matches)

    def _build(candidate: Candidate, meta_text: str, confidence: float) -> WorldDevelopmentElement:
        element = WorldDevelopmentElement(
            type=candidate.type,
            name=candidate.name,
            source_scene=SourceScene(
                chapter=chapter,
                paragraph=paragraph,
                text=scene_text,
                source=source,
            ),
        )
        confirming = [
            match for match in book_matches
            if _paragraph_confirms(match["text"], candidate.word)
        ]

        # ── Мета-утверждение: вывод системы, а не цитата книги ──────
        if confirming:
            meta_status = VerificationStatus.PARTIAL
            meta_notes = (
                "Вывод системы об элементе. Сцена дословно совпадает с абзацем "
                "книги, поэтому само упоминание элемента подтверждено текстом; "
                "свойства элемента подтверждением не считаются."
            )
        elif scene_matched:
            meta_status = VerificationStatus.UNVERIFIED
            meta_notes = (
                "Вывод системы об элементе. Опорный фрагмент «"
                f"{candidate.word}» в найденном абзаце книги отсутствует — "
                "происхождение не подтверждено."
            )
        else:
            meta_status = VerificationStatus.UNVERIFIED
            meta_notes = (
                "Вывод системы об элементе. Текст сцены не совпадает с абзацем "
                "книги — происхождение не подтверждено."
            )
        element.add_claim(
            Claim(
                text=meta_text,
                provenance=ProvenanceCategory.INFERRED,
                confidence=confidence,
                source_ref=scene_ref,
                notes=meta_notes,
                evidence_span=candidate.word,
                evidence_scope=(
                    f"Подтверждает: само наличие упоминания «{candidate.word}» в сцене "
                    f"{chapter or 'unknown'}/{paragraph or 'unknown'}. Это вывод системы, "
                    "а не цитата книги."
                ),
                verification_status=meta_status,
            )
        )

        # ── SOURCE-утверждения: только подтверждающие абзацы ────────
        confirms_text = _SCOPE_CONFIRMS.get(candidate.type, _SCOPE_CONFIRMS[ElementType.CONCEPT])
        limits_text = _SCOPE_LIMITS.get(candidate.type, _SCOPE_LIMITS[ElementType.CONCEPT])
        for match in confirming:
            scope = confirms_text.format(span=candidate.word)
            notes = (
                f"Подтверждает элемент «{candidate.name}»: опорный фрагмент "
                f"«{candidate.word}» найден в этом абзаце книги."
            )
            status = VerificationStatus.SUPPORTED
            if candidate.tentative:
                status = VerificationStatus.PARTIAL
                scope = f"{scope} {_TENTATIVE_NOTE}"
                notes = (
                    f"Подтверждает текстовое совпадение с элементом «{candidate.name}»: "
                    f"фрагмент «{candidate.word}» найден в этом абзаце книги."
                )
            element.add_claim(
                Claim(
                    text=match["text"],
                    provenance=ProvenanceCategory.SOURCE,
                    confidence=1.0,
                    source_ref=f"book:chapter_{match['chapter_id']}:{match['id']}",
                    notes=notes,
                    evidence_span=candidate.word,
                    evidence_scope=f"{scope} {limits_text} {_UNIVERSAL_LIMIT}",
                    verification_status=status,
                )
            )
        return element

    for candidate in real_candidates:
        result.real_entities.append(
            _build(
                candidate,
                f"Реальный объект '{candidate.name}' упомянут в сцене",
                0.7,
            )
        )

    for candidate in image_candidates:
        result.images.append(
            _build(
                candidate,
                f"Художественный образ '{candidate.name}' — сравнение в сцене, не реальный объект",
                0.6,
            )
        )

    for candidate in concept_candidates + attribute_candidates:
        result.attributes.append(
            _build(
                candidate,
                f"Признак '{candidate.name}' — свойство или понятие сцены",
                0.6,
            )
        )

    # Не распознанные слова (для отчёта о качестве извлечения)
    recognized = {
        c.word.lower()
        for c in real_candidates + concept_candidates + image_candidates + attribute_candidates
    }
    content_words = [w for w in _words(scene_text) if not _is_stop(w) and len(w) >= 4]
    result.unresolved = [w for w in content_words if w not in recognized][:10]

    return result
