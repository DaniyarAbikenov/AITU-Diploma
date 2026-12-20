# Документы

| Раздел | Что внутри |
|---|---|
| [adr/](adr/README.md) | Решения D01–D08 и про физлиц, деньги и миграции, дату |
| [api/openapi-v2.yaml](api/openapi-v2.yaml) | Целевой контракт `/api/v2` (не реализован) |
| [api/v1-to-v2-gap.md](api/v1-to-v2-gap.md) | v1 → v2, инварианты, размер работ |
| [insights/review-notes.md](insights/review-notes.md) | База знаний подсказок |
| [architecture/](architecture/architecture.md), [research/](research/), [proposal/](proposal/) | Исходные материалы; при расхождении главнее ADR и контракт |

## Как менять контракт

1. v2: правка `api/openapi-v2.yaml`. v1: правка схем в `backend/app/schemas`, затем `cd backend && python -m tests.contract.v1_shape`.
2. `cd frontend && npm run api:types` — обновить `src/shared/api/v1/types.ts` (из `api/openapi-v1.json`) и `src/shared/api/v2/types.ts` (руками не править). `npm run api:types:check` проверяет, что файл свежий.
3. `cd backend && python -m pytest tests/contract`. Тесты v2-маршрутов помечены strict xfail: появился маршрут — тест краснеет, его заменяют настоящим.
4. Изменение v1: только необязательные добавления.

## Что дальше

| Пакет | Содержание | Приёмка (ТЗ §24) |
|---|---|---|
| 1. Контракт (E1) | этот раздел | контракт, типы, тесты-заготовки |
| 2. Финансовое ядро (E2) | ledger, checkpoints, allocations, идемпотентность, аудит, миграция balance и goal.saved | AC-03–AC-06, AC-15 |
| 3. Личный старт (E3) | профиль, онбординг, readiness, MonthPlan | AC-01, AC-02, AC-08, AC-09 |
| 4. План и факт (E4) | бюджеты, события, казусы, закрытие месяца | AC-10, AC-11, AC-14 |
| 5. Импорт и расчёты (E5) | задачи импорта, CSV, Safe-to-Spend v2, backtest, индекс v2 | AC-07 |
| 6. Прогресс и пилот (E6) | обучение, доступность, безопасность, эксплуатация | AC-12, AC-13 |

### Пакет 2 по шагам (expand/contract, ADR-0010)

1. Версионируемые миграции (Alembic) и базовая ревизия текущей схемы; копия базы и dry run на ней.
2. Разбор денег через Decimal и HALF_UP; правила смены валюты счёта.
3. Expand: `ledger_entries`, `account_openings`, `allocations`, `idempotency_keys`, `audit_log`, `version` у изменяемых сущностей.
4. Перенос: операции → ledger, последний checkpoint → opening/checkpoint. Сверка: остаток до и после по каждому счёту совпадает или расхождение названо.
5. `goal.saved` → «заявлено, не обеспечено»; allocations только по подтверждению и не больше доступного остатка.
6. Первые маршруты v2: accounts, reconcile, transactions, corrections, reversal, transfers, allocations — с Idempotency-Key, версией и одной блокировкой.
7. Property-тесты: перевод сохраняет капитал, reversal компенсирует, allocations не больше остатка, повтор не меняет результат.
8. v1 читает новое ядро через адаптер; контрактные тесты v1 остаются зелёными. Contract (удаление старых колонок) — отдельным релизом.
