# Knowledge Base — База знаний книги

> Дата: 16.07.2026

## Обзор

База знаний проекта «Наследие Аркаима» — это структурированное представление содержания книги, включающее:

- **Оригинальные знания** — извлечённые из текста книги
- **Расширенные знания** — обогащённые через LLM и кросс-референсы
- **Академические подтверждения** — параллели с мировыми традициями

---

## Структура файлов

### Оригинальные знания (`core/KNOWLEDGE/`)

| Файл | Размер | Назначение |
|------|--------|-----------|
| `BOOK_DOCUMENT.json` | 774 KB | Полный текст книги |
| `SYNOPSIS_DOCUMENT.json` | 858 KB | Структурированный синопсис |
| `enriched_chunks.json` | 1.41 MB | Обогащённые чанки (2123) |
| `enriched_catalog.json` | 538 KB | Каталог с метаданными |
| `character_profiles.json` | 71 KB | Профили персонажей |
| `PHILOSOPHY.json` | 44 KB | 106 философских концепций |
| `AUTHOR_INTENT.json` | 22 KB | 1 главное + 73 вторичных послания + структурированные намерения (`author_intents`) |
| `VALUES.json` | 18 KB | 57 ценностей |
| `CHARACTERS.json` | 9 KB | Список персонажей |
| `PLOT.json` | 5 KB | Конфликты и сюжет |
| `SYMBOLS.json` | 2 KB | Символы |

### Расширенные знания (`core/KNOWLEDGE/`)

| Файл | Тем | Формат |
|------|-----|--------|
| `THEMES_DEEP.json` | 15 | `{name, layers: {literal, metaphorical, cosmic}, cross_references}` |
| `THEMES_EXPANDED.json` | 14 | `{topic, layers, cross_references}` |
| `SYMBOLS_EXPANDED.json` | 14 | `{name, layers, echoes_in}` |
| `CROSS_REFERENCES.json` | 7 | `{theme, book_context, parallels, significance}` |
| `ARCHAEOLOGY.json` | 10 | `{name, location, dating, facts}` |
| `ESOTERIC_CONNECTIONS.json` | 10 | `{name, core_teaching, parallels}` |
| `SCENE_PROMPTS.json` | 12 | `{id, title, prompt, emotion, palette}` |
| `ARCHETYPES_EXPANDED.json` | 15 | `{name, visual, psychology, book_characters}` |
| `EPOCH_PALETTES.json` | 6 | `{name, palette, transitions}` |
| `MAP_DATA.json` | 10 | `{regions, routes, energy_lines}` |
| `MEANING_TREE.json` | 5 | `{name, branches: [...]}` |
| `ANCHOR_QUOTES.json` | 16 | `{text, theme, source, meaning}` |
| `QUESTIONS_FOR_READER.json` | 15 | `{category, questions: [...]}` |
| `COSMOLOGY.json` | 24 | `{name, layers, cycles, cosmic_laws}` |
| `GEOGRAPHY.json` | 22 | `{name, layers, connections}` |
| `PSYCHOLOGY.json` | 26 | `{name, layers, stages}` |
| `LANGUAGE.json` | 135 | `{name, layers, patterns}` |
| `RITUALS.json` | 11 | `{name, layers, traditions}` |
| `TECHNOLOGY.json` | 23 | `{name, layers, parallels}` |

### Академические подтверждения

| Файл | Категорий |
|------|-----------|
| `ACADEMIC_CONFIRMATIONS.json` | 6 |

---

## Формат тем (THEMES_DEEP.json)

```json
{
  "description": "Описание файла",
  "themes": [
    {
      "name": "Название темы",
      "layers": {
        "literal": "Буквальное описание",
        "metaphorical": "Метафорический смысл",
        "cosmic": "Космический смысл"
      },
      "cross_references": ["Связанная тема 1", "Связанная тема 2"],
      "hidden_meaning": "Скрытый смысл",
      "book_quotes": ["Цитата 1", "Цитата 2"],
      "related_symbols": ["символ1", "символ2"]
    }
  ]
}
```

---

## Формат академических подтверждений

```json
{
  "description": "Описание файла",
  "confirmations": [
    {
      "category": "Название категории",
      "book_theme": "Связанная тема в книге",
      "academic_sources": [
        {
          "culture": "Название культуры",
          "text": "Описание параллели"
        }
      ],
      "scientific_explanations": [
        {
          "source": "Научная дисциплина",
          "explanation": "Объяснение явления"
        }
      ]
    }
  ]
}
```

---

## AUTHOR_INTENT — авторские намерения

### Назначение

`core/KNOWLEDGE/AUTHOR_INTENT.json` — **единственный источник** авторских намерений:
что автор подразумевает или устанавливает как смысловое ограничение.

Файл не переписывает книгу. Намерение — отдельный уровень информации, а не
цитата из текста. Поэтому в системе различаются три уровня:

| Уровень | Что хранит | Где живёт |
|---------|-----------|-----------|
| `SOURCE` | Что буквально написано в книге | `BOOK_DOCUMENT.json` |
| `AUTHOR_INTENT` | Что автор подразумевает | `AUTHOR_INTENT.json` |
| `DEVELOPED` | Что система предлагает развить | контур World Development |

### Структура файла

```json
{
  "_provenance_metadata": { "category": "AUTHOR_CANON", "source_level": "CANON" },
  "main_message": "...",
  "secondary_messages": ["..."],
  "author_intents": [
    {
      "id": "ai_peshera_uedinenie_001",
      "text": "Пещера — место уединения Учителя",
      "scope": "world",
      "related_elements": [{ "name": "Пещера", "type": "PLACE" }],
      "related_scenes": [
        { "chapter_id": "ch_01", "paragraph_id": "p_0009", "text": "..." }
      ],
      "author_constraints": ["не подменять Учителя жрецами"],
      "status": "active",
      "decisions": [
        { "version": 1, "action": "propose", "by": "author", "at": "...", "note": "..." }
      ]
    }
  ]
}
```

| Поле | Назначение |
|------|-----------|
| `id` | Стабильный идентификатор записи (не переиспользуется) |
| `text` | Точный текст авторского намерения |
| `scope` | Область действия (`world`, `element`, `scene`) |
| `related_elements` | Связанные элементы мира, если они известны |
| `related_scenes` | Связанные сцены: глава, абзац и буквальный текст абзаца |
| `author_constraints` | Смысловые ограничения, вытекающие из намерения |
| `status` | Состояние записи (`active`, `archived`) |
| `decisions` | История авторских решений по записи |

### Механизм связей с World Development

Элемент World Development хранит **только ссылку** на намерение —
`author_constraints: ["author_intent:<id>"]`. Текст намерения в элементе не
дублируется: иначе возник бы второй источник истины.

```
AUTHOR_INTENT.json                  World Development
──────────────────                  ─────────────────
author_intents[]                    core/OS_DATA/world_development/*.json
  id ◄──────── author_constraints ──► id элемента
  text (единственный источник)      claims[] с собственным provenance
  author_constraints[]               author_intents (resolved, только чтение)
```

Разрешение ссылки выполняет модуль `core/CORE/world_development/author_intent.py`:

| Функция | Назначение |
|---------|-----------|
| `list_intents()` | Все структурированные намерения |
| `get_intent(id)` | Запись по стабильному ID |
| `make_ref(id)` / `resolve_ref(ref)` | Создание и разрешение ссылки |
| `resolve_texts(refs)` | Список ссылок → тексты намерений |
| `intents_for_scene(scene_text)` | Намерения, связанные со сценой |

API:

- `GET /book/world-development/author-intents` — список записей намерений;
- `POST /book/world-development/elements/{id}/author-constraints` с телом
  `{"intent_id": "ai_..."}` — привязка намерения к элементу;
- в карточке элемента поле `author_intents` содержит разрешённые записи
  (только для показа), `author_constraints` — сами ссылки.

### Правила обращения с намерениями

1. Намерение **не подменяет** текст книги: `SOURCE` остаётся буквальным
   текстом абзаца.
2. Намерение **не превращается** в `SOURCE` и не переписывает книгу.
3. Творческие предположения не выдаются за авторское намерение: категория
   `DEVELOPED` остаётся `DEVELOPED`.
4. При добавлении утверждения к элементу система сверяет его с текстами
   привязанных намерений. Расхождение фиксируется как **предупреждение**
   (происхождение `AUTHOR_INTENT`), но решение остаётся за автором.
5. История решений ведётся в авторском контуре: `decisions` в записи
   намерения и `decisions` элемента World Development.

---

## Доказательства происхождения (World Development)

### Уровни происхождения и состояния подтверждения

`provenance` отвечает на вопрос «откуда взялось утверждение», а
`verification_status` — на вопрос «подтверждено ли оно источником». Это
разные вещи, и в карточке они показываются раздельно.

| Provenance | Значение |
|------------|----------|
| `SOURCE` | буквальный текст книги |
| `INFERRED` | вывод системы из источников и контекста |
| `AUTHOR_INTENT` | явно зафиксированное авторское намерение |
| `DEVELOPED` | творческое предложение системы |
| `HYPOTHESIS` | предположение, требующее проверки |

| VerificationStatus | Значение |
|--------------------|----------|
| `SUPPORTED` | подтверждение конкретного утверждения установлено |
| `PARTIAL` | подтверждена только часть утверждения |
| `UNVERIFIED` | достаточного подтверждения нет |
| `CONFLICT` | найдено противоречие |
| `NOT_APPLICABLE` | проверка неприменима к утверждению |

`PASS` в отчёте согласованности означает лишь «противоречий не обнаружено»,
и никогда — «содержание подтверждено».

### Структура утверждения

```json
{
  "id": "claim_1c8a2e62",
  "text": "Одинокая, словно каменное извяние, неподвижно сидящая фигура в глубине пещеры была безмятежна и величественна.",
  "provenance": "SOURCE",
  "confidence": 1.0,
  "source_ref": "book:chapter_ch_01:p_0009",
  "notes": "Подтверждает элемент «Пещера»: опорный фрагмент «пещеры» найден в этом абзаце книги.",
  "evidence_span": "пещеры",
  "evidence_scope": "Подтверждает: в абзаце книги употреблено «пещеры» — прямое упоминание этого места. Не подтверждает: характеристики, назначение, историю и свойства места, не выраженные этим словом. Не переносит на элемент утверждения, выраженные другими словами того же абзаца.",
  "verification_status": "SUPPORTED"
}
```

| Поле | Назначение |
|------|-----------|
| `text` | буквальный абзац книги (для `SOURCE`) или текст вывода (для `INFERRED`) |
| `source_ref` | ссылка на исходный абзац: `book:chapter_ch_01:p_0009` |
| `evidence_span` | **точный опорный фрагмент** — слово или выражение, на котором держится связь |
| `evidence_scope` | что фрагмент подтверждает и чего он **не** подтверждает |
| `verification_status` | честное состояние подтверждения |

### Принципы

1. Полный абзац книги сохраняется как исходный контекст; якорь его
   **дополняет**, а не подменяет.
2. SOURCE прикрепляется только к элементу, чей опорный фрагмент реально
   есть в этом абзаце. Свойства одного элемента не подтверждаются
   словами, относящимися к другому.
3. Если связь не установлена — утверждение получает `UNVERIFIED`, а не
   подтверждённое происхождение.
4. Совпадение слова с текстом не является доказательством смыслового
   соответствия: сравнения, найденные по неоднозначному маркеру «как»,
   помечаются `PARTIAL` с явным указанием неопределённости.

---

## ExpansionLayer — загрузка данных

### Приоритет загрузки

1. `*_DEEP.json` (кроме THEMES_DEEP.json)
2. `THEMES_DEEP.json` (перезаписывает предыдущие данные для тех же тем)
3. `*_EXPANDED.json`
4. `ACADEMIC_CONFIRMATIONS.json`

### Правило перезаписи

Если тема встречается в нескольких файлах, последний загруженный файл перезаписывает предыдущие данные для этой темы.

---

## Статистика

| Метрика | Значение |
|---------|----------|
| Всего тем в ExpansionLayer | 168 |
| Категорий академических подтверждений | 6 |
| Культур в подтверждениях | 30+ |
| Файлов знаний | 40+ |
| Общий размер | ~5 MB |

---

## Управление

### Добавление темы

1. Создать/обновить JSON-файл в `core/KNOWLEDGE/`
2. Формат: `{ "themes": [{ "name": "...", "layers": {...}, ... }] }`
3. ExpansionLayer автоматически подхватит при перезагрузке

### Добавление модуля обогащения

1. Создать файл в `core/CORE/knowledge_expansion/modules/`
2. Зарегистрировать в `pipeline.py`
3. Запустить: `python -m knowledge_expansion.run --module name`

### Просмотр статуса

```bash
python -m knowledge_expansion.run --status
```
