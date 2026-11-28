# План перехода World Model → Provenance Standard (Stage 3 — подготовка)

Дата: 2026-11-12. Связь: Stage 0 (стандарт и оси), Stage 1 (владельцы), Stage 2
(Knowledge Cards), Source Ref Resolver (закрыт, PASS).

## 1. Цель

Подготовить обоснованный план интеграции единого Provenance Standard в World Model:
чтобы происхождение, характер, доказательства, статус проверки, уверенность и
допустимость утверждений не терялись при переходе из Knowledge Cards в World Model.

Запрещено: начинать реализацию Stage 3 без отдельного OWNER-GO. Данный документ —
планирование и анализ.

## 2. Текущее состояние World Model (B1)

Проверено по фактическим данным (`core/CORE/WORLD_MODEL/*.json`, 503 записи):

| Метрика | Значение |
|---|---|
| Всего записей | 503 |
| `provenance_category` | DERIVED — 411, SYSTEM_INTERPRETATION — 57, EXTERNAL_SOURCE — 25, UNKNOWN — 6, AUTHOR_CANON — 3, RECONSTRUCTION — 1 |
| `source_level` | SYSTEM_INTERPRETATION — 474, HISTORICAL — 26, CANON — 3 |
| `confidence` | 0.8 — 25, 1.0 — 3, 0.7 — 412, 0.3 — 63 |
| `derived_from` | 57 записей |

Записи с `confidence = 1.0` (не изменять, без якорей — фиксировать как предупреждение):

- `civ_hyperborea` (CIVILIZATIONS, AUTHOR_CANON, CANON, source GENOME)
- `civ_oceania` (CIVILIZATIONS, AUTHOR_CANON, CANON, source GENOME)
- `char_location_гиперборея` (GEOGRAPHY, AUTHOR_CANON, CANON, source CHARACTERS.json)

## 3. Карта потребителей World Model (B2)

Backend (модули, обращающиеся к World Model):

- `runtime/core/book_routes.py`
- `runtime/core/routes/knowledge_cards.py`
- `runtime/core/routes/temporal.py`
- `runtime/core/routes/correction_lookups.py`
- `runtime/core/services/knowledge_core_context.py`
- `runtime/core/services/related_entities.py`
- `runtime/core/services/holistic_view.py`
- `runtime/core/services/canonical_event_view.py`
- `runtime/core/services/world_gap_pilot.py`

Frontend: `arkaim-web` — через API (World Development / World Explorer).

## 4. Соответствия старых полей и новых осей (B3) — предложение

| Старое поле / категория | Новая ось | Преобразование |
|---|---|---|
| `AUTHOR_CANON` + `source_level = CANON` | `origin` (author) | прямое; `AUTHOR_INTENT` — отдельное основание, не подменяет текст книги |
| `EXTERNAL_SOURCE` | `origin` (external) + `evidence` | прямое |
| `DERIVED` | `nature` / `origin` (derived) | **НЕ переводить в INFERRED** |
| `SYSTEM_INTERPRETATION` | `verification` (system) / `nature` | **НЕ подтверждать как знание** |
| `RECONSTRUCTION` | `nature` / `origin` (rebuilt) | **НЕ считать фактом** |
| `UNKNOWN` | `origin` / `verification` | фиксировать как unknown, не заполнять |

`source_level`:

- `CANON` → `origin = author` (канонический авторский текст);
- `HISTORICAL` → `origin = historical` / `evidence`;
- `SYSTEM_INTERPRETATION` → `verification = system`.

## 5. Последовательность безопасной миграции (B6) — план

1. Совместимая схема данных (добавление осей без удаления старых полей).
2. Адаптеры старых полей → новые оси (read-compatible).
3. Пробное преобразование без записи.
4. Отчёт о расхождениях.
5. Ручное разрешение неоднозначностей.
6. Ограниченный пилот на согласованной выборке.
7. Проверка API и всех потребителей.
8. Расширение миграции после решения владельца.

Для каждого шага: результат, файлы, тесты, критерии приёмки, откат.

## 6. Критерии готовности Stage 3 (B7)

Документ готов к реализации только при:

- полной карте зависимостей;
- определённом соответствии полей;
- покрытии всех 503 записей;
- реестре неоднозначностей;
- правилах обратной совместимости API;
- тестовой стратегии;
- стратегии отката;
- перечне решений владельца.

Данный документ подготовил Stage 3 **не** готов как готов к запуску.
