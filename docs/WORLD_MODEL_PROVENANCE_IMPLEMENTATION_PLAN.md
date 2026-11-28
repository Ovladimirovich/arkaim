# План реализации перехода World Model → Provenance Standard (Stage 3 — пилот)

Дата: 2026-11-13. Связь: Stage 0 (стандарт и оси, 2026-11-12), Stage 1 (авторская
разметка владельцев, 15-пилот), Stage 2 (Knowledge Cards), Source Ref Resolver
(закрыт, PASS), Stage 3 подготовка (план/готовность/предложение пилота).

## 1. Цель

Завершить интеграцию шести осей Provenance Standard в World Model, начиная с
безопасного пилота записи `arkaim_settlement`, а затем подготовить следующий этап
(Stage 3.4/3.5) на основании результатов.

План и реализация выполняются **в пределах одного OWNER-GO**: Stage 3
implementation был авторизован владельцем, ограничения по данным
(без подмены доказательств, без массовой миграции) — зафиксированы ранее.

## 2. Текущее состояние (контекст для плана)

| Этап | Статус |
|---|---|
| Stage 0 | DONE — стандарт, оси, валидатор, адаптеры, `scripts/provenance_validate.py` |
| Stage 1 | DONE — авторская разметка владельцов, 15-пилот |
| Stage 2 | DONE — Knowledge Cards, стабилизация статусов |
| Source Ref Resolver | DONE — PASS (main contours) |
| Stage 3.1–3.2 | DONE — интеграция через `from_world_model_record` + `validate_claim`; dry-run 503/503 green |
| Stage 3.3 | DONE — подготовка пилота: `docs/WORLD_MODEL_PROVENANCE_PILOT_PROPOSAL.md`; кандидат `arkaim_settlement`; **OWNER-GO не выдан** |

Ключевые выводы подготовки пилота (`WORLD_MODEL_PROVENANCE_PILOT_PROPOSAL.md`):

1. `source_ref` — это адрес источника; `evidence` — фрагмент + граница;
   `verification` — результат проверки. Первое не доказывает второе и третье.
2. Для `origin = SOURCE` требуются доказательный якорь и граница; в World Model
   якорь не хранится → `source_without_anchor` / `source_without_scope`.
3. Для `arkaim_settlement` фактический источник — внешняя археологическая
   заметка Milestone B (`core/KNOWLEDGE/ARCHAEOLOGY.json`, site «Arkaim»), где
   конкретный источник (библиография) **не указан**; под-утверждения
   (`facts.*`) имеют `UNKNOWN`. Поэтому `origin` и доказательство пока не
   подтверждены; `verification = SUPPORTED` без evidence — необоснован.
4. Энергия (`能量`) заменена на русский эквивалент (`энергии`) — закрыта.

## 3. Цель пилота (конкретно)

Записать в World Model **только additive-поля** для pilot-объекта
`arkaim_settlement` (`core/CORE/WORLD_MODEL/ARCHITECTURE.json`) значения шести
осей, согласованные с владельческими ограничениями, без подмены доказательств:

| Поле | Значение | Обоснование | Источник решения |
|---|---|---|---|
| `confidence` | `0.8` | сохранить без изменений | — (существующее) |
| `origin` | `null` | происхождение не подтверждено (библиография владельца pending) | engineer + owner-ограничение |
| `nature` | `ENTITY` | утверждение называет самостоятельный объект (поселение) | engineer (предложено в пилотном предложении) |
| `verification_status` | `UNVERIFIED` | evidence не подтверждены → недостаточно для `SUPPORTED` | engineer + owner-ограничение |
| `evidence_span` / `evidence_scope` / `evidence_basis` | `null` | не выдумывать якорь/границу/основание | engineer + owner-ограничение |
| `admissibility` | `NOT_ADMISSIBLE` | выводится из `verification = UNVERIFIED` | derived (validator) |

Дополнительно: `provenance_history` — версионированная история решения
(происхождение решения, действие, обоснование, значения осей).

## 4. Дизайн реализации

1. **Адаптер** `from_world_model_record` (`core/CORE/provenance_standard/adapters.py`):
   читать **добавляемые** поля записи (`origin`, `nature`, `verification_status`,
   `evidence_span`, `evidence_scope`, `evidence_basis`), если они присутствуют;
   при их отсутствии — прежняя консервативная производная логика (fallback).
   Без fallback: изменение поведения существующих записей.
2. **Скрипт** `scripts/world_model_provenance_pilot.py`:
   режим по умолчанию — dry-run (анализ + план записи + валидация предложенного
   утверждения); флаг `--apply` — запись (только для pilot-объекта, с защитой:
   id, kind записей).
3. **Запись** — только в `core/CORE/WORLD_MODEL/ARCHITECTURE.json`, запись
   `arkaim_settlement`; остальные записи файла не трогать.

## 5. Критерии готовности пилота (acceptance criteria)

- Адаптер читает явные поля и даёт те же значения, что консервативная
  производная логика для записей без новых полей (регрессионные тесты).
- Для pilot-записи: `validate_claim(from_world_model_record(record))` — errors = 0.
- World Model и `core/OS_DATA` не изменялись вне пилота; защищённые записи
  (`civ_hyperborea`, `civ_oceania`, `char_location_гиперборея`) не тронуты;
  пещера `wd_212fd1df1492` не принималась.
- Полный backend-прогон зелёный (0 failed), фронтенд — без изменений.

## 6. Проверки после пилота

1. `scripts/provenance_validate.py --json` — dry-run: world_model errors = 0,
   warnings ожидаемые.
2. Backend тесты: provenance-конвейер + world model + gap pilot + knowledge context.
3. Live-проверки чтения: World Model, Knowledge Cards trace, World Engine,
   `/book/ask` — без ошибок.
4. `build_world_model --check` — не должен затрагивать pilot-объект
   (архитектурные файлы не входит в вычисление категорий; проверить).

## 7. Откат (rollback)

- Git-коммит пилота — единственная точка отката для механизмов/скрипта;
- данные: возврат `core/CORE/WORLD_MODEL/ARCHITECTURE.json` к состоянию до
  пилота (git checkout) — обратимо, без потери истории.

## 8. Риски

- Запись новых полей в World Model может повлиять на потребители, читающие
  сырые записи — проверяется тестами.
- Semantic-значение `nature = ENTITY` — предложение инженера, требует
  подтверждения владельца (owner-GO) при реализации.

## 9. Следующие шаги после пилота

- Stage 3.4 — интеграционная проверка (потребители, обратная совместимость).
- Stage 3.5 — отчёт о покрытии 503 записей, классификация неопределённых /
  конфликтных / требующих решения владельца записей, план следующей ограниченной
  волны миграции.
- Массовая миграция 503 записей — только после отдельного решения владельца.

## 10. Итог (обновление после выполнения)

Заполняется после выполнения этапа.
