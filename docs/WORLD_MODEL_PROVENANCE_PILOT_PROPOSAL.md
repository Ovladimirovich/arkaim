# Предложение по пилоту Provenance в World Model (Stage 3.3 — подготовка)

Дата: 2026-11-12. Этап: Stage 3.3 (World Model), фаза подготовки. Тип документа: аналитический / планируемый. **Пилотная запись не выполнялась.**

## 1. Цель

Подготовить безопасную однозначную выборку для первого пилота интеграции шести осей
Provenance Standard в World Model: какие записи модели мира проверить первыми, какие
значения осей предлагать, какие риски при этом остаются.

## 2. DONE — что исследовано

1. **World Model inventory.** 503 записи из `core/CORE/WORLD_MODEL/*.json`.
2. **Stage 3.1/3.2 (принято ранее).** Dry-run единого валидатора:
   - world model: checked = 503, passed = 503, failed = 0, errors = 0, warnings = 3;
   - коды: `origin_not_set` (503), `confidence_without_evidence` (3).
   - Три записи с confidence = 1.0 без якоря (`civ_hyperborea`, `civ_oceania`,
     `char_location_гиперборея`) — защищены, не тронуты.
3. **Детальная проекция шести осей** по всем 503 записям:
   - `origin` — не определён у всех записей (консервативно, по правилу «автоматический
     перевод не выполняется»).
   - `nature` — не определён (все записи).
   - `verification` — UNVERIFIED: 500, PARTIAL: 3.
   - `admissibility` — NOT_ADMISSIBLE: 500, CONDITIONAL: 3.
   - `confidence` — 0.8: 25, 1.0: 3, 0.7: 412, 0.3: 63.
   - `derived_from` присутствует у 57 производных записей (DERIVED).
4. **Разрешение source_ref** для пилотных кандидатов — все проверки RESOLVED:
   - `world_model:arkaim_settlement` → RESOLVED (WORLD_MODEL.json:world_engine:arkaim_settlement)
   - `world_model:horse_travel` → RESOLVED (WORLD_MODEL.json:world_engine:horse_travel)
   - `world_model:myth_огонь` → RESOLVED (WORLD_MODEL.json:world_engine:myth_огонь)
   - `world_model:phil_энергетический_центр` → RESOLVED (WORLD_MODEL.json:world_engine:phil_энергетический_центр)
   - `world_model:ritual_герметизм` → RESOLVED (WORLD_MODEL.json:world_engine:ritual_герметизм)
5. **Выявленная проблема контура:** `derived_from` в форматах вида
   `SYMBOLS_DEEP.json#items[9]` / `ESOTERIC_CONNECTIONS.json#traditions[0]` резолвятся
   как **UNSUPPORTED** Source Ref Resolver — цепочки DERIVED не разрешаются текущим
   механизмом.

## 3. WORKS — подтверждённые рабочие факты

- Интеграция шести осей в World Model через адаптер `from_world_model_record` +
  валидатор `validate_claim` работает; dry-run по 503 записям зелёный (0 ошибок).
- Для предложенных осях кандидатов валидация выдаёт:
  - `arkaim_settlement` (origin=SOURCE, nature=ENTITY, verification=SUPPORTED,
    admissibility=CONDITIONAL, confidence=0.8, evidence=None): **ok = True, errors = 0**,
    warnings = 2 (`source_without_anchor`, `source_without_scope` — требуется якорь и
    граница при origin=SOURCE; в самой записи мира якорь не хранится).
  - `horse_travel` (аналогичные значения): **ok = True, errors = 0**, те же 2 warnings.
  - `myth_огонь` (origin=INFERRED, evidence_basis=derived_from, verification=UNVERIFIED,
    admissibility=NOT_ADMISSIBLE, confidence=0.3): **ok = True, errors = 0**, warnings = 0.

## 4. PROBLEMS — выявленные ограничения

1. `origin` для всех мировых записей пока не заполнен (консервативно) — это зона
   заполнения в рамках пилота.
2. Для `origin = SOURCE` требуются доказательный якорь и граница; мировые записи
   якоря не хранят его → предупреждения `source_without_anchor` / `source_without_scope`.
3. `derived_from` в альтернативном формате `#…` не поддерживается резолвером.
4. У `SYSTEM_INTERPRETATION` / `DERIVED` ось `nature` не заполняется автоматически.

## 5. Кандидаты на пилот (анализ)

### 5.1. Кандидат — `arkaim_settlement`

- **ID:** `arkaim_settlement`. **Раздел:** ARCHITECTURE.json. **Категория записи:**
  architecture (внутренняя).
- **Текущие поля:** provenance_category = `EXTERNAL_SOURCE`; source_level = `HISTORICAL`;
  confidence = 0.8; source = `WORLD_MODEL`; provenance_notes = «Археологический факт».
  derived_from — отсутствует. Описание: «Круговое укреплённое поселение бронзового века на
  Южном Урале». properties: type/style/materials/era.
- **source_ref:** `world_model:arkaim_settlement` → **RESOLVED**.
- **Фактический источник и точный фрагмент (выявлено в рамках подготовки пилота):**
  - Реальный источник утверждения — внешняя археологическая заметка Milestone B в
    `core/KNOWLEDGE/ARCHAEOLOGY.json` (site «Arkaim»: location, dating, facts.*, book_connection),
    откуда World Model record получил summary-описание.
  - Конкретный источник (библиография) для этой заметки **не указан**; под-утверждения
    (facts.*) имеют `provenance_category = UNKNOWN`, `source = null`, `confidence = 0.0`,
    статус `UNKNOWN`; claim ждёт библиографии владельца
    (`docs/G1_UNCONFIRMED_CLAIMS_REGISTER_2026-10-22.md`).
  - Точные фрагменты, существующие в археологической записи: dating = «~4000-3700 до н. э.»,
    facts.fortifications = «Двойное кольцо стен и рвов, спроектированных по единому плану»,
    facts.area = «22 гектара (внутренняя площадь 2 га)», location = «Южный Урал, Челябинская
    область, Россия».
  - Текстовый якорь в самом World Model record отсутствует (описание не является цитатой).
- **Предлагаемые значения осей (кандидат 1, НЕ утверждены):** origin = `SOURCE`; nature = `ENTITY`;
  evidence = **не установлено**; verification = `SUPPORTED` — **признано необоснованным** без
  evidence; confidence = 0.8; admissibility = `CONDITIONAL`.
- **Итог по кандидату:** для пилота предлагается **сохранить неопределённость** по evidence
  и verification, не поднимая статус ради «успешного пилота».

### 5.2. Кандидат — `horse_travel`

- **ID:** `horse_travel`. **Раздел:** TRANSPORT.json. **Категория:** transport.
- **Текущие поля:** provenance_category = `EXTERNAL_SOURCE`; source_level = `HISTORICAL`;
  confidence = 0.8; source = `WORLD_MODEL`; notes = «Археологические/исторические данные»;
  derived_from — отсутствует; properties: type/speed/range/usage.
- **source_ref:** `world_model:horse_travel` → **RESOLVED**.
- **Точный источник / фрагмент:** source = `WORLD_MODEL`; якорь отсутствует.
- **Предлагаемые значения осей:** origin = `SOURCE`; nature = `ATTRIBUTE` (предложено,
  интерпретация); evidence = not set; verification = `SUPPORTED`; confidence = 0.8;
  admissibility = `CONDITIONAL`.
- **Риски:** природа (`ATTRIBUTE`) — интерпретация, требующая согласия.

### 5.3. Кандидат — `myth_огонь`

- **ID:** `myth_огонь`. **Раздел:** MYTHOLOGY.json. **Категория:** mythology.
- **Текущие поля:** provenance_category = `SYSTEM_INTERPRETATION`; source_level =
  `SYSTEM_INTERPRETATION`; confidence = 0.3; source = `SYMBOLS_DEEP.json`; derived_from =
  `SYMBOLS_DEEP.json#items[9]` → **UNRESOLVED (UNSUPPORTED)**.
- **source_ref:** `world_model:myth_огонь` → **RESOLVED**.
- **Предлагаемые значения осей:** origin = `INFERRED` (из DERIVED/SYSTEM_INTERPRETATION);
  evidence_basis = derived_from; verification = `UNVERIFIED`; admissibility = `NOT_ADMISSIBLE`;
  confidence = 0.3; nature = not set.
- **Риски:** derived_from не резолвится → нельзя подтвердить вывод.

### 5.4. Кандидат — `phil_энергетический_центр`

- **ID:** `phil_энергетический_центр`. **Раздел:** PHILOSOPHY.json. **Категория:** philosophy.
- **Текущие поля:** provenance_category = `DERIVED`; source_level = `SYSTEM_INTERPRETATION`;
  confidence = 0.7; source = `PHILOSOPHY_DEEP.json`; notes = «Извлечено из PHILOSOPHY_DEEP.json»;
  derived_from — отсутствует.
- **source_ref:** `world_model:phil_энергетический_центр` → **RESOLVED**.
- **Предлагаемые значения осей:** origin = `INFERRED` требует явного basis — basis в записи
  отсутствует, поэтому предлагается не заполнять origin без подтверждённого basis.
- **Риски:** вывод без подтверждённого основания → предлагается оставить origin не заполненным.

### 5.5. Кандидат — `ritual_герметизм`

- **ID:** `ritual_герметизм`. **Раздел:** RITUALS.json. **Категория:** rituals.
- **Текущие поля:** provenance_category = `SYSTEM_INTERPRETATION`; source_level =
  `SYSTEM_INTERPRETATION`; confidence = 0.3; source = `RITUALS.json`; derived_from =
  `ESOTERIC_CONNECTIONS.json#traditions[0]` → **UNRESOLVED (UNSUPPORTED)**.
- **source_ref:** `world_model:ritual_герметизм` → **RESOLVED**.
- **Риски:** низкая confidence (0.3), неразрешённая цепочка derived_from.

## 6. Сравнение кандидатов и выбор

| Кандидат | Категория | provenance | confidence | source_ref | derived_from | Зрелость для пилота |
|---|---|---|---|---|---|---|
| `arkaim_settlement` | architecture | EXTERNAL_SOURCE | 0.8 | RESOLVED | — | **Высокая** |
| `horse_travel` | transport | EXTERNAL_SOURCE | 0.8 | RESOLVED | — | Высокая |
| `myth_огонь` | mythology | SYSTEM_INTERPRETATION | 0.3 | RESOLVED | **UNRESOLVED** | Низкая |
| `phil_энергетический_центр` | philosophy | DERIVED | 0.7 | RESOLVED | — | Средняя (нет basis) |
| `ritual_герметизм` | rituals | SYSTEM_INTERPRETATION | 0.3 | RESOLVED | **UNRESOLVED** | Низкая |

**Рекомендуемый кандидат:** `arkaim_settlement`.

**Почему он безопаснее остальных:**
1. Самая высокая концентрация «готовых» данных: `EXTERNAL_SOURCE` + `HISTORICAL` + confidence 0.8
   — уверенность не блокируется неполнотой данных (0.8 < 0.9, предупреждение confidence_without_evidence
   не сработает).
2. source_ref резолвится без ошибок; нет производной цепочки — меньше неоднозначностей.
3. Не относится к защищённым записям (protected — только три с confidence = 1.0 без якоря;
   `arkaim_settlement` имеет confidence = 0.8).
4. Не требует авторского содержательного решения: категория `EXTERNAL_SOURCE` — внешний
   источник, а не авторский канон.
5. Валидация предложенных осей для него дала errors = 0 (единственные предупреждения —
   о нехватке якоря при origin=SOURCE, что корректно для записей мира без текста).

## 7. OWNER-GO — решения, требующие владельца

1. Подтвердить рекомендуемый пилотный кандидат (`arkaim_settlement`) или выбрать иной.
2. Подтвердить предлагаемые значения осей для пилота (origin/nature/verification/
   admissibility/confidence/evidence) либо скорректировать.
3. Подтвердить, что пилот выполняется в режиме представления (projection) без записи
   новых осей в реальные данные (согласуйте, если наоборот требуется запись).
4. Уточнить до пилота (у владельца): фактический источник / библиография для archaeology-утверждений;
   корректность `origin = SOURCE` для категории `EXTERNAL_SOURCE`; необходимость evidence
   для `verification = SUPPORTED`. Если доказательства недостаточно — сохранить неопределённость.

## 8. Ближайшие шаги (после OWNER-GO)

1. Принять решение по пункту 1–3 OWNER-GO.
2. Провести пилот: спроецировать выбранную запись через `from_world_model_record` → оси →
   валидатор; зафиксировать результат; при необходимости скорректировать значения.
3. Проверить потребители World Model (gap detector, world engine, knowledge context) —
   чтение.
4. Оформить отчёт о пилоте.

## 9. Дальняя перспектива

- Расширение пилота на остальные EXTERNAL_SOURCE-записи (архитектура, transport, geography).
- Доработка Source Ref Resolver для форм `FILE#…` (если они нужны для цепочек DERIVED).
- Полный перенос (Stage 3.5) и единый UI (Stage 4).

## 10. Итог

Подготовка пилота Stage 3.3 завершена (анализ, диагностика, сравнение кандидатов, документ).
**Пилот не выполнялся. Записи не изменялись. Коммитов и push не выполнялось.**

**Рекомендуемый кандидат:** `arkaim_settlement` — безопаснее всего для первого пилота.
