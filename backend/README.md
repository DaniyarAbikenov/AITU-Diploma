# Backend: прогноз финансовой устойчивости

FastAPI-сервис для веб-платформы прогнозирования персональной финансовой устойчивости (Казахстан, 22–45 лет).
Контракт API совпадает с фронтендом (`src/api/types.ts`, `client.ts`), все пути под `/api/v1`.

## Что реально работает
- Импорт выписок Kaspi Gold, Kaspi Pay (счета ИП в KZT и USD), Halyk и Freedom Bank (PDF) и демо-импорт: единый пайплайн (дедупликация, категоризация по ключевым словам и правилам пользователя, поиск переводов между своими счетами, поиск регулярных платежей и доходов).
- Прогноз: Монте-Карло на основе собственных трат пользователя (bootstrap по дням недели), известные потоки (доходы, обязательства), перцентили p10–p90, вероятность кассового разрыва.
- Индекс устойчивости 0–100 из пяти компонентов; сценарии (курс, инфляция, доход, потеря работы) на тех же случайных траекториях.
- Личная инфляция: официальный CPI, взвешенный по структуре трат пользователя.
- Правила-инсайты, цели, обязательства, календарь платежей, DTI по месяцам.

## Что демо или не реализовано
| Часть | Статус |
|---|---|
| Данные пользователя `demo@zapas.kz` | синтетические, идут через настоящий пайплайн импорта |
| Макро-ряды и цены по городам | `demo-seed`; только курс USD/KZT 452,59 на 20.10.2026 взят с сайта НБ РК, остальное интерполяция |
| История индекса устойчивости | `demo-seed` для прошлых месяцев |
| Разбор PDF | Kaspi Gold, Kaspi Pay и Freedom Bank проверены на реальных выписках, итоги совпали с банком; банк определяется по самому PDF, имя из формы только запасной вариант; Halyk в отдельной ветке |
| Alembic | нет, таблицы создаются `create_all` (см. docs/decisions.md) |
| PostgreSQL | драйвер в зависимостях, не проверялся |

## Профиль, счета и ручные решения пользователя
- `GET/PATCH /me`: `timezone`, `plannedIncome`, `essentialExpenses`, `workHours`; `null` = «не указано», не ноль. В PATCH меняются только переданные поля, `null` сбрасывает значение.
- `POST /accounts`, `PATCH /accounts/{id}` (`kind`: current / savings / cash, `confirmed`), `GET/POST /accounts/{id}/checkpoints`: остаток на дату. Импорт выписки создаёт счёт как неподтверждённый и записывает конечный остаток из шапки как checkpoint `statement`.
- `PATCH /transactions/{id}/kind` (`kind`, `saveRule`): тип операции, заданный пользователем; хранится в `user_kind`, импортированные поля не меняются; при `saveRule` сохраняется правило мерчанта для будущих импортов. Ручной «перевод между своими счетами» исключается из доходов и расходов во всех расчётах.
- `PATCH /obligations/{id}` и `PATCH /income-sources/{id}` принимают `confirmed` / `rejected`; отклонённые не входят в прогноз. `POST /income-sources` добавляет выплату с диапазоном `amountMin`–`amountMax`.
- `POST/PATCH/DELETE /transactions`: ручные операции (сумма со знаком, ноль запрещён, дата не в будущем). Для операций из выписки PATCH сохраняет корректировку (`user_amount_minor`, `user_booked_on`, `user_note`) рядом с оригиналом, DELETE запрещён — есть `POST /transactions/{id}/void` и `/restore`. История изменений: `GET /transactions/{id}/history`. В `AccountOut.currentBalance` — остаток на checkpoint плюс ручные операции после него.
- `PATCH /obligations/{id}`: название, тип, сумма, день, `endsAt`, категория, `debtLeft`.
- Маски платежей: `POST/PATCH/DELETE /obligations/{id}/match-rules` — какие операции считать оплатой (подстрока описания без учёта регистра, `*` — любой текст, минимум 3 буквы или цифры). Действуют на все операции и новые импорты; `POST /obligations/match-preview` — поиск по маске без сохранения; `GET /obligations/{id}/payment-candidates` и `POST /obligations/{id}/payments` — выбрать прошлую операцию вручную (важнее масок); `GET /obligations/{id}/payments` и `/payments/{tx}/reject`, `/restore` — привязанные операции. `GET /transactions?q=` понимает те же маски.
- `/planned-payments` (GET/POST/PATCH/DELETE) и `POST /planned-payments/{id}/settle`: плановые разовые/ежегодные статьи, частичная оплата, привязка существующей операции без второго списания; для ежегодной после полной оплаты дата переносится на следующий год.
- Новые колонки добавляются в существующую БД при старте (`app/core/migrate.py`, только ADD COLUMN), данные не трогаются.
- `python -m app.dev_user`: тестовый пользователь `navigator-test@example.com` на синтетических выписках.

## Запуск
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload     # при первом старте создаёт БД и сид
```
Без `JWT_SECRET` сервер не запускается. Документация API: http://localhost:8000/docs при `ENABLE_DOCS=1`. Общий демо-аккаунт выключен; включить локально: `SEED_DEMO=1` и `DEMO_PASSWORD`.
Пересоздать сид: удалить `data/app.db` и перезапустить (или `python -m app.seed`).

Фронтенд: `VITE_API_MODE=real` и `VITE_API_URL=http://localhost:8000/api/v1`.

## Проверка
```bash
pytest -q      # 33 теста: категоризация, движки, API
ruff check .
```
Тесты используют временную SQLite, дату `APP_AS_OF=2026-10-20` и 600 траекторий.

## Структура
```
app/core        конфиг, БД, деньги (тиыны), JWT и scrypt, ошибки RFC 7807
app/models.py   таблицы; app/schemas.py модели контракта
app/engine      categorization, montecarlo, forecast, resilience
app/parsers     интерфейс парсера, синтетический генератор, заглушка Kaspi
app/services    imports, ledger, macro, goals, scenarios, insights
app/routers     auth, data, planning, finance, macro
app/seed.py     справочники и демо-пользователь
tests/
```

## Цены и инфляция из stat.gov.kz

`app/services/price_stats.py` берёт открытые файлы Бюро нацстатистики: розничные цены и тарифы по 20 городам, аренду
за м², инфляцию по стране и регионам. Проверка при старте и раз в сутки (`PRICE_STATS=0` выключает,
`PRICE_STATS_INTERVAL` в секундах); вручную: `python -m app.services.price_stats` (код выхода 1, если набор не
загрузился). Результат: системные переменные `price.*` с источником и датой, `city_prices`, `macro_series` (`cpi*`).
В `GET /api/v1/macro/city-prices` добавлены `asOf` и `source`, `change` может быть `null`. Ключ не нужен; условия
использования требуют ссылаться на источник (https://stat.gov.kz/ru/description/).
