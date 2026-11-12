# Карта зависимостей Knowledge Cards

Дата: 2026-11-12. Составлено по **фактическим местам кода и тестам**, не по
предположениям. Назначение — показать, от каких полей и ссылок зависят цепочки,
которые нельзя ломать при этапе 3.

## 1. Цепочки и их критичные поля

### 1.1. Утверждение → событие

```
/book/ask (runtime/core/routes/book.py:240)
  → _resolve_related_entities (core/services/related_entities.py)
  → _merge_knowledge_core (core/services/knowledge_core_context.py)
  → _entity_context (там же, строка 207)
  → _claim_temporal_references (там же, строка 127)
  → ClaimTemporalLinker.get_links_for_claim (core/CORE/knowledge/claim_temporal_linker.py)
  → gather_canonical_event_views (там же, строка 350)
```

**Критичные поля:**

| Где | Поле | Почему критично |
|---|---|---|
| `sources[].source_name` | `book` | источник берётся **только** из `book`; другие имена пропускаются |
| `claims[].text` | текст утверждения | входит в идентификатор утверждения |
| `claims[].source_ref` | начало с ``book:`` | без префикса утверждение отбрасывается (строка 159) |
| `claims[].chunk_id` | идентификатор фрагмента | без него — отбрасывается (строка 159) |
| `claim_temporal_links.json` | `claim_id` | связь ищется **по идентификатору**, а не по тексту |

Идентификатор вычисляется так:

```python
CanonClaim.make_id(text, source_id="book", location=f"chunk:{chunk_id}")
```

**Что произойдёт при нарушении:** карточка не даст ни одной связи с событием —
`/book/ask` не вернёт `canonical_events`, и вопрос, ответ на который зависит
от события, ответит без него. Это тихо: тест на другом контуре не заметит.

### 1.2. Фрагмент → сцена

```
_entity_context (core/services/knowledge_core_context.py:207)
  → _augment_screenplay_links (там же, строка 89)
  → _book_chunk_ids_from_card (там же, строка 67)
  → ScreenplayBookLinker.from_json().get_links_for_chunk (core/CORE/knowledge/screenplay_linker.py)
```

**Критичные поля:**

| Где | Поле | Почему критично |
|---|---|---|
| `sources[].source_name` | `book` | только из источника `book` |
| `claims[].chunk_id` | идентификатор фрагмента | используется в первую очередь |
| `claims[].source_ref` | начало с ``book:`` | резерв, если `chunk_id` нет |
| `screenplay_links.json` | `book_chunk_id` | сопоставление **точным** совпадением |

Резервный идентификатор `"chunk"` (без реального адреса) **отбрасывается**.

**Что произойдёт при нарушении:** связи «фрагмент → сцена» исчезнут, но
материалы сценария в контексте ответа не появятся. Прямо влияет на ответы о
сценах и персонажах.

### 1.3. Карточка → источник

```
_entity_context (core/services/knowledge_core_context.py:207)
  → _extract_claims (там же, строка 35)
  → sources[].source_name == <имя> → claims[].text/source_ref/provenance
```

**Критичные поля:**

| Поле | Почему критично |
|---|---|
| `sources[].source_name` | по нему происходит выбор источника; он же попадает в диалоговую проекцию |
| `claims[].text` | содержание утверждения |
| `claims[].source_ref` | адрес источника |
| `claims[].provenance.category` | метка происхождения, копируется **без** повышения |

### 1.4. Карточка → World Model

```
_entity_context (core/services/knowledge_core_context.py:236)
  → WorldKnowledgeResolver().resolve(entity_id)   (core/CORE/knowledge/world_resolver.py)
  → WorldModelExt (narrative_engine/world_engine.py)
  → _approved (approved crosswalk) → канонический идентификатор
```

**Критичные поля:**

| Где | Поле | Почему критично |
|---|---|---|
| карточка | `metadata.entity_id` | запрос в резолвер идёт по нему |
| `WORLD_CROSSWALK/WORLD_ENGINE_WORLD_MODEL.json` | `mappings[].canonical_id`, `labels.ru`, `status == APPROVED` | без одобренного маппинга резолвер вернёт `UNRESOLVED` |

**Что произойдёт при нарушении:** `world_reference.status` станет
`UNRESOLVED`, и в контекст не попадут канонические сведения о сущности.

### 1.5. `/book/ask` и другие потребители

| Потребитель | Файл | Что берёт из карточки |
|---|---|---|
| `/book/ask` | `runtime/core/routes/book.py:240-243` | сущности → Knowledge Core → события |
| `/knowledge/cards/{entity_id}` | `runtime/core/routes/knowledge_cards.py:508` | claims, evidence, conflicts, reasoning, corrections |
| `/knowledge/cards/trace/{entity_id}` | там же, строка 508 | claims, evidence, temporal |
| `/knowledge/cards/holistic/{entity_id}` | там же | карточка целиком |
| диалоговая проекция | `knowledge_core_context.project_dialogue_facts` | `book_claims`, `world_claims`, `archaeology_claims` |
| продукты знания | `core/CORE/knowledge/production_producers.py` | карточка целиком (конфликты, рассуждения) |

## 2. Точки сцепления контуров

Три места, где Knowledge Cards сцеплены с остальным проектом:

1. **Источник `book`** — точка входа для двух реестров (события и сцены).
   Именно поэтому источник нельзя переименовывать и нельзя опустошать:
   от него зависят и трассировка, и связи со сценарием, и цепочка ответов.
2. **Идентификатор утверждения** — производная величина от текста и
   идентификатора фрагмента. Меняется текст или `chunk_id` — меняется
   идентификатор, и одобренные связи перестают находиться.
3. **`metadata.entity_id`** — через него карточка связана с миром. Меняется
   идентификатор — карточка перестаёт попадать в контекст вопроса.

## 3. Что это значит для этапа 3

Правило, которое вытекает из карты: **мир нельзя обогащать, не зная, что из
него читают карточки**. Конкретно:

- поля, которые карточка проецирует в диалоговый контекст
  (`description`, `facts`, `location`, `dating`, `book_connection`,
  `hypothetical_claims`, `significance`), нельзя переименовывать;
- идентификаторы записей мира (`world_model:<id>:<field>`) — это адреса,
  на которые ссылаются карточки; менять их без обновления ссылок нельзя;
- источник `book` — единственный путь к событиям и сценам; он должен
  содержать реальные фрагменты с идентификаторами, а не только привязанные.

Резолвер ссылок (`core/CORE/provenance_standard/source_ref.py`) — это карта
этих сцеплений в машиночитаемом виде: он показывает, где ссылка рвётся, не
задевая код карточек.
