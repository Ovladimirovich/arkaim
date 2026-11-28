# Source Ref Resolver — production readiness

Дата: 2026-11-12. Связано: Source Ref Resolver (PASS), Knowledge Cards (Stage 2),
World Model (Stage 3 — подготовка, не начиналась).

## 1. DONE — что исследовано

- Точки входа резолвера в коде: реализация и экспорты находятся в
  `core/CORE/provenance_standard/` (`source_ref.py`, `subject_match.py`,
  `__init__.py`); основные продакшн-контуры, использующие `source_ref`, —
  сборщик Knowledge Cards (`core/CORE/knowledge_card/builder.py`,
  `models.py`, `provenance_standard/adapters.py`) и сервисы контекста
  (`runtime/core/services/knowledge_core_context.py`), а также набор сервисов,
  работающих с source-полями (ask_expansion_orchestrator, world_gap_pilot,
  edm_pilot, canonical_event_view, media_client, visual, world_development,
  ENTITY_MODEL, intelligence, production_producers, media_plan, studio,
  narrative_engine unified_claim).
- Проверки: резолвер (25 тестов), сопоставление (17), карточки (13); полный backend
  — 3429 passed / 0 failed; frontend — 395 passed + tsc clean; живые проверки OK.
- Покрытие: 132 source_ref из карточек разрешены; реестр «утверждение → событие» — 18/18.

## 2. WORKS — подтверждённые работающие контуры

- **Knowledge Cards → источники:** сборщик строит sources с `source_ref`;
  покрытие RESOLVED (book 39, world_model 11, archaeology 33, academic 24,
  cross_references 20, author_intent 1, screenplay 4); живой прогон трассировки
  возвращал RESOLVED среди evidence.
- **`/book/ask` → canonical events:** живой запрос привёл к событию
  (`event_awakening`), цепочка temporal-валидна, claim связан.
- **Инвариант:** `confirms_claim` всегда `False` — резолвер не подтверждает
  утверждение; достоверность — зона проверяющего.
- **Неизменность:** резолвер не мутирует данные (тесты).

## 3. PROBLEMS — реальные ограничения и блокеры

- Резолвер вызывается преимущественно внутри конвейера карточек/контекста;
  отдельного прод-эндпоинта «resolver-only» в рамках этого этапа не строится.
- Периметр потребителей с source_ref шире карточек (media, visual, studio,
  world_development, ENTITY_MODEL, intelligence, narrative_engine); для ряда из
  них живое end-to-end подтверждение не проводилось — статус «integrated» по
  коду, «verified» — частично.
- Обработка статусов `MISSING / AMBIGUOUS / INVALID / UNSUPPORTED` покрыта тестами
  и базовой логикой (warnings в контексте), операционный мониторинг не выделен.

## 4. PRODUCTION VERDICT — A / B / C

**Вариант A — Production достигнут.**

Резолвер фактически работает в необходимых контурах (Knowledge Cards sources,
claims → canonical events, диалог). Проверки живые, full suite зелёный, инвариант
неподтверждения соблюдён. Оставшиеся задачи — операционные рекомендации
(логирование/мониторинг неподтверждённых ссылок), а не интеграционные.

## 5. OWNER-GO — решения, требующие владельца

- Production-внедрение резолвера как таковое — решён положительно (PASS); решение
  о дополнительной эксплуатационной доработке — отдельно.
- World Model — не менять; Stage 3 — отдельный OWNER-GO.

## 6. Ближайшие шаги

- Зафиксировать отчёт как часть этапа (без кода).
- Принять решение об эксплуатационных рекомендациях (лог/мониторинг), если они
  нужны.
- Далее — Stage 3 World Model по подготовленным документам.

## 7. Дальняя перспектива

- Stage 3 — интеграция осей Provenance в World Model; затем единый UI.
