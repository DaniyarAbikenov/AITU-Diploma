# Карта пробелов: /api/v1 → /api/v2

Составлено 29.11.2026 по коду ветки `dev` (`8a67d42`) и ТЗ v1.0 §15, §18–21. Контракт — [openapi-v2.yaml](openapi-v2.yaml), решения — [../adr](../adr/README.md).

v2: 120 операций. По состоянию в v1: implemented 51, partial 44, planned 25. «Implemented» значит, что то же поведение есть в v1; единицы, обёртка и версии всё равно меняются. Самого `/api/v2` в коде нет.

Пакет: 2 — финансовое ядро (E2), 3 — личный старт (E3), 4 — план и факт (E4), 5 — импорт и расчёты (E5), 6 — прогресс и пилот (E6). Размер: S — до дня, M — 1–3 дня, L — больше 3 дней. Оценка предварительная, по объёму кода, не по замерам.

## Общее для всех маршрутов

| Что | v1 | v2 | Пакет | Размер |
|---|---|---|---|---|
| Деньги | JSON-число в тенге, вход `float` | строка `amountMinor` + `currency`, разбор без float, HALF_UP | 2 | M |
| Идемпотентность | `requestId` у `POST /transfers` (уникален, тело сравнивается) | `Idempotency-Key` + `clientOperationId` | 2 | M |
| Версии | нет | `version` / `expectedVersion`, 409 VERSION_CONFLICT | 2 | M |
| Чтение | без версии данных | `meta`: dataVersion, asOf, timezone, readiness, completeness | 2–3 | M |
| Ошибки | RFC 7807 `{type,title,status,detail}`, одна ошибка поля строкой | `{code,message,fieldErrors,requestId,retryable,currentVersion?}` | 2 | S |
| Списки | целиком или offset | cursor, limit ≤ 100, итоги по всей выборке | 2 | M |
| Долгие задачи | синхронно | 202 + jobId | 5 | L |
| Сессия | Bearer 12 ч, отзыв есть | cookie, CSRF | до пилота | M |

## Маршруты v1

| v1 | v2 | Статус | Что меняется | Пакет | Размер |
|---|---|---|---|---|---|
| `POST /auth/register` | остаётся в v1 | — | единая сессия (ADR-0005) | до пилота | M |
| `GET /assets`<br>`POST /assets`<br>`PATCH /assets/{asset_id}`<br>`DELETE /assets/{asset_id}`<br>`GET /capital` | остаётся в v1 | — | имущество (недвижимость, авто, прочее) с оценкой, арендой и обременением; идёт в капитал, не в ликвидные деньги; место в v2 решается вместе с ликвидностью | после первого среза | M |
| `POST /client-errors` | остаётся в v1 | — | эксплуатация: ошибки браузера (тип и позиции в коде), сервер передаёт их в сбор ошибок | — | S |
| `GET /me/telegram`<br>`PATCH /me/telegram`<br>`POST /me/telegram/link`<br>`DELETE /me/telegram` | остаётся в v1 | — | Telegram-бот (ADR-0012): статус и переключатели тем (сводка, напоминания, недельный итог), одноразовая ссылка привязки, отвязка; канал входа, не данные | — | S |
| `GET /report/bank` | остаётся в v1 | — | данные для PDF банку или кредитору: разделы выбирает пользователь, операций нет | после первого среза | M |
| `GET /explain`<br>`GET /explain/{number_id}` | остаётся в v1 | — | «Откуда это число»: справочник чисел и трассировка расчёта; место в v2 решается вместе с реестром (research/number-cards-design.md). Вне production `?log=1` добавляет поле `log` — дерево шагов расчёта (core/calclog.py), в production параметр игнорируется | после первого среза | M |
| `GET /radar` | остаётся в v1 | — | ранний радар разрыва: денежный календарь до второй ближайшей выплаты, первый день, когда денег не хватит, сумма, причина и глубина (small/medium/deep, пороги — системные переменные `radar.*`); вне production `?log=1` | позже | S |
| `GET /obligations/candidates` | остаётся в v1 | — | траты, повторившиеся через неделю или месяц на ту же сумму и ещё не внесённые в платежи; пользователь выбирает сам | позже | S |
| `POST /obligations/candidates/dismiss` | остаётся в v1 | — | «не регулярный платёж»: мерчант сохраняется как отклонённый и больше не предлагается | позже | S |
| `GET /reports/custom` | остаётся в v1 | — | «Свой отчёт»: расходы, доходы или число операций за период по категориям, получателям или счетам, по месяцам или неделям | позже | S |
| `GET /savings-start` | остаётся в v1 | — | «С чего начать экономить»: сумма, которую можно сэкономить, места, подписки и один текущий шаг | позже | S |
| `POST /savings-start/done` | остаётся в v1 | — | «С чего начать экономить»: шаг «на слово» (еженедельный взгляд) | позже | S |
| `PUT /savings-start/weekly` | остаётся в v1 | — | «С чего начать экономить»: включить или выключить еженедельное уведомление | позже | S |
| `POST /savings-start/skip` | остаётся в v1 | — | «С чего начать экономить»: «не сейчас» | позже | S |
| `PUT /savings-start/target` | остаётся в v1 | — | «С чего начать экономить»: лимит на месяц: место, группа или категория | позже | S |
| `DELETE /savings-start/targets/{spend_target_id}` | остаётся в v1 | — | «С чего начать экономить»: убрать лимит | позже | S |
| `PUT /savings-start/subscription` | остаётся в v1 | — | «С чего начать экономить»: решение по подписке | позже | S |
| `PUT /savings-start/merge` | остаётся в v1 | — | «С чего начать экономить»: «это одно место» | позже | S |
| `PUT /savings-start/hide` | остаётся в v1 | — | «С чего начать экономить»: «это не заведение» | позже | S |
| `POST /savings-start/groups` | остаётся в v1 | — | «С чего начать экономить»: группа мест | позже | S |
| `DELETE /savings-start/groups/{group_id}` | остаётся в v1 | — | «С чего начать экономить»: убрать группу | позже | S |
| `GET /admin/users`<br>`PATCH /admin/users/{user_id}`<br>`GET /admin/audit` | остаётся в v1 | — | Роли (admin, operator, user, observer), блокировка, журнал действий персонала; новое в v1, место в v2 решается позже | после первого среза | M |
| `GET /admin/users/{user_id}`<br>`POST /admin/users/{user_id}/password`<br>`POST /admin/users/{user_id}/logout`<br>`POST /admin/users/{user_id}/impersonate`<br>`POST /admin/users/{user_id}/erase`<br>`GET /admin/imports`<br>`GET /admin/alerts`<br>`GET /admin/health`<br>`GET /admin/audit/actions`<br>`GET /admin/audit/export` | остаётся в v1 | — | Инструменты администратора: карточка пользователя, пароль, вход от его имени, удаление данных, ошибки импорта, оповещения, состояние системы, журнал | после первого среза | M |
| `GET /features`<br>`GET /features/public`<br>`GET /admin/features`<br>`PUT /admin/features/{key}`<br>`GET /admin/features/{key}/versions`<br>`POST /admin/features/{key}/rollback` | остаётся в v1 | — | Переключатели функций: что открыто человеку, объявление, режим обслуживания и закрытая регистрация; изменение, версии и возврат — только администратору | после первого среза | M |
| `GET /admin/merchant-defaults`<br>`PUT /admin/merchant-defaults/{key}`<br>`DELETE /admin/merchant-defaults/{key}` | остаётся в v1 | — | Категории продавцов по умолчанию: список спорных (от 5 человек и 30 % несогласных), решение и отмена — только администратору | после первого среза | S |
| `GET /support/faq`<br>`GET /support/thread`<br>`POST /support/say`<br>`GET /admin/support`<br>`GET /admin/support/{thread_id}`<br>`POST /admin/support/{thread_id}/reply`<br>`PATCH /admin/support/{thread_id}`<br>`GET /admin/dashboard`<br>`GET /admin/anomalies`<br>`GET /admin/problems`<br>`PATCH /admin/problems/{pid}`<br>`GET /admin/problems/{pid}/file`<br>`POST /admin/users/{user_id}/delete`<br>`POST /admin/users/{user_id}/restore` | остаётся в v1 | — | Чат поддержки в углу экрана (гость и вошедший), обращения, дашборд администратора, аномалии, сохранённые файлы неудачных загрузок, мягкое удаление пользователей | после первого среза | M |
| `GET /admin/errors`<br>`GET /admin/errors/groups`<br>`GET /admin/errors/{error_id}`<br>`POST /admin/errors/prune`<br>`GET /admin/mail`<br>`PUT /admin/mail`<br>`POST /admin/mail/test`<br>`GET /admin/mail/outbox` | остаётся в v1 | — | Журнал ошибок для администратора (стек, запрос, пользователь, контекст; без тел запросов и секретов) и настройка отправки писем | после первого среза | M |
| `GET /system/variables`<br>`GET /system/variables/{key}`<br>`GET /system/variables/{key}/versions`<br>`PUT /admin/variables/{key}` | остаётся в v1 | — | Реестр системных переменных с версиями (налоги, ставки, ликвидность, пороги); читают расчёты | после первого среза | M |
| `GET /system/scenarios`<br>`POST /admin/scenarios/validate`<br>`POST /admin/scenarios/import`<br>`PATCH /admin/scenarios/{scenario_id}` | остаётся в v1 | — | Справочник сценариев и событий, загрузка JSON с отчётом об ошибках | после первого среза | M |
| `GET /shares`<br>`POST /shares`<br>`DELETE /shares/{share_id}`<br>`GET /shared/accounts`<br>`GET /shared/accounts/{account_id}/transactions` | остаётся в v1 | — | Доступ наблюдателя к выбранным счетам: выдать, отозвать, читать | после первого среза | M |
| `GET /me/export`<br>`POST /me/consent` | остаётся в v1 | — | Выгрузка всех своих данных (JSON) и согласие на обработку данных | после первого среза | S |
| `POST /me/import`<br>`POST /me/import/preview` | остаётся в v1 | — | Загрузка выгрузки (`zapas-export-1`) в пустой аккаунт и проверка файла без изменений | после первого среза | S |
| `GET /path`<br>`POST /path/sync`<br>`POST /path/event`<br>`PATCH /path/settings` | остаются в v1 | — | «Мой путь»: уровень, XP, пять станций и ежедневные действия на сервере; начисление один раз за станцию и раз в день за действие; место в v2 решается вместе с остальным прогрессом | после справочника | S |
| `GET /transactions/manual-duplicates`<br>`POST /transactions/manual-duplicates/confirm`<br>`POST /transactions/manual-duplicates/dismiss` | остаются в v1 | — | ручная трата и такая же операция из выписки (счёт, сумма, ±2 дня): человек отвечает «это одна и та же трата?»; подтверждение отменяет ручную строку, операция выписки берёт её категорию и заметку | после первого среза | S |
| `DELETE /accounts/{account_id}`<br>`GET /accounts/{account_id}/usage`<br>`POST /transactions/attach` | остаются в v1 | — | удаление счёта с тремя вариантами для операций (отвязать, перенести, удалить с подтверждённым числом) и привязка операций без счёта; в v2 появятся вместе с командами счёта | после команд счёта | M |
| `POST /auth/telegram`<br>`POST /auth/telegram/register`<br>`POST /auth/telegram/link` | остаётся в v1 | — | вход Telegram Mini App по подписанным initData (ADR-0014): вход, новый аккаунт, привязка существующего; Bearer-сессия, не данные | — | S |
| `GET /auth/passkeys`<br>`POST /auth/passkeys/options`<br>`POST /auth/passkeys`<br>`DELETE /auth/passkeys/{passkey_id}`<br>`POST /auth/passkey/options`<br>`POST /auth/passkey/login` | остаётся в v1 | — | вход по ключу доступа (Face ID, отпечаток, WebAuthn), за флагом PASSKEYS_ENABLED: вход и список ключей человека, не данные | — | S |
| `GET /research-share`<br>`POST /research-share`<br>`DELETE /research-share`<br>`GET /research-share/preview`<br>`GET /research-share/rows` | остаётся в v1 | — | согласие делиться числами за месяц для модели прогноза: статус, включение, отзыв, предпросмотр, переданные строки; не данные модели | — | S |
| `POST /auth/login` | остаётся в v1 | — | cookie, восстановление доступа | до пилота | M |
| `POST /auth/email/send`<br>`POST /auth/email/confirm`<br>`POST /auth/password/forgot`<br>`POST /auth/password/reset` | остаются в v1 | — | подтверждение почты и сброс пароля по одноразовой ссылке из письма (нужен включённый переключатель почты): вход, не данные | — | S |
| `POST /auth/telegram/email`<br>`POST /auth/telegram/email/verify`<br>`POST /me/email`<br>`POST /me/email/verify` | остаются в v1 | — | код на почту: вход из Mini App по почте и «Добавить почту» для аккаунта Telegram | — | S |
| `GET /auth/oauth/{key}/start`<br>`GET /auth/oauth/{key}/callback`<br>`POST /auth/oauth/complete`<br>`GET /me/identities`<br>`POST /me/identities/{key}/start`<br>`DELETE /me/identities/{key}` | остаются в v1 | — | вход через Google (за GOOGLE_CLIENT_ID/SECRET): вход и способы входа человека, не данные | — | S |
| `POST /me/onboarded` | остаётся в v1 | — | отметка «первые шаги пройдены» хранится на сервере, чтобы новое устройство или окно Telegram не начинало их заново: состояние входа, не данные | — | S |
| `POST /auth/logout`, `POST /auth/password`, `POST /me/delete-account` | остаются в v1 | — | добавлены с сессиями (ADR-0005) | — | — |
| `GET /auth/session`<br>`POST /auth/cookie`<br>`POST /auth/back` | остаются в v1 | — | сессия в httpOnly-cookie (ADR-0005): CSRF-токен сессии, перенос старого Bearer-входа в cookie, возврат администратора после входа от имени | — | — |
| `GET /auth/sessions`<br>`POST /auth/sessions/others`<br>`POST /auth/sessions/all`<br>`DELETE /auth/sessions/{session_id}` | остаются в v1 | — | список своих сессий и их завершение (профиль → «Безопасность»); второй фактор не реализован | — | — |
| `GET /coverage` | остаётся в v1 | — | покрытие выписками по счетам: пропуски между периодами импортов, «тихие» отрезки, короткая история (2026-12-10); там же добавлены поля v1: `reviewReason`/`reviewCandidates` у операции, `skipped`/`duplicates` в отчёте импорта, `prevIncome` в `/dashboard/summary` | вместе с импортом | S |
| `POST /imports/parsed/preview`<br>`POST /imports/parsed` | остаются в v1 | — | выписка, прочитанная в браузере (Pyodide): на сервер уходят только операции в JSON, файл не уходит. За функцией `imports_local`, по умолчанию выключена (разбор на устройстве, 28.12) | вместе с импортом | S |
| `GET /imports` | остаётся в v1 | — | список загруженных выписок для блока «Загруженные выписки» в «Операциях» (2026-12-10, SoT-017) | вместе с импортом | S |
| `GET /imports/{import_id}/undo` | остаётся в v1 | — | что уйдёт при отмене импорта: операции, правленные, связанные, переводы, остаток из выписки, счёт (SoT-017) | вместе с импортом | S |
| `GET /imports/links` | остаётся в v1 | — | запомненные привязки «выписка → счёт», выбранные человеком вручную (2026-12-19) | — | — |
| `PATCH /imports/links/{link_id}` | остаётся в v1 | — | сменить счёт запомненной привязки | — | — |
| `DELETE /imports/links/{link_id}` | остаётся в v1 | — | сбросить привязку: следующая выписка ищется по номеру или спрашивает | — | — |
| `DELETE /imports/{import_id}` | остаётся в v1 | — | отмена импорта целиком, `confirmCount` = число его операций; после неё выписку можно загрузить в правильный счёт без дублей (SoT-017) | вместе с импортом | S |
| `GET /forecast/month-end` (поля) | остаётся в v1 | — | 2026-12-10: `basis` (`history` — траты из истории операций с полосой 10–90 %; `stated` — по ежедневным потребностям, пока истории меньше 14 дней, полосы нет), `creditSoFar`/`prevCredit` — сколько из трат месяца ушло на кредиты и рассрочки (с досрочными погашениями) | — | — |
| `PUT /categories/order` | остаётся в v1 | — | личный порядок категорий в списках (профиль → «Категории») | — | — |
| `POST /imports` (отчёт), `GET /obligations` | остаются в v1 | — | депозит, который нужно пополнять каждый месяц (Отбасы банк, 2026-12-10): в отчёте импорта `notes` (начисленное за год вознаграждение), `goalProposal` (цель для депозита), `topupPayment` (предложенный платёж-пополнение); у платежа вид `savings`, поля `accountId` и `amountEstimated` («уточните сумму»), см. SoT-012 | вместе с импортом | S |
| `GET /goals`, `POST /goals`, `PATCH /goals/{id}` (поля) | остаются в v1 | — | планирование будущего (2026-12-10, SoT-013): `why` у цели (личное «зачем», до 140 символов, `null`/пусто — нет); `projection` из одного владельца `goals.outlook`: `etaMonth` теперь **может быть `null`** (темп 0 — дата не определена), новые `pace` (`actual`/`planned`), `paceMonthly`, `actualMonthly`, `actualMonths`, `plannedMonthly`, `monthsLeft`, `left`, `reached`. `GET/PATCH /insights/settings`: список `reminders` (напоминания, включены по умолчанию). Копилки годовых обязательных платежей (2026-12-14): `plannedId` и `fund` (`due`, `status` saving/last_month/overdue/funded, `contribution` — взнос этого месяца, `monthsLeft`); у копилки `PATCH` суммы, срока и взноса и `DELETE` отвечают 409 — они следуют за платежом | — | S |
| `GET /accounts` | `GET /accounts` | partial | нет version, openingDate, allocatedMinor, архива | 2 | M |
| `POST /accounts` | `POST /accounts` | partial | нет идемпотентности | 2 | M |
| `PATCH /accounts/{account_id}` | `PATCH /accounts/{id}` | partial | нет expectedVersion и архивирования | 2 | M |
| `GET /accounts/{account_id}/checkpoints` | `GET /accounts/{id}/checkpoints` | implemented | единицы, обёртка meta | 2 | S |
| `POST /accounts/{account_id}/checkpoints` | `POST /accounts/{id}/reconcile` | partial | только checkpoint, без корректирующей проводки | 2 | M |
| `POST /accounts/{account_id}/move-operations` | `POST /accounts/{id}/move-operations` | implemented | единицы, обёртка meta, expectedVersion | 2 | S |
| `GET /allocation-rules` | `GET /income-allocation-rules` | implemented | единицы, обёртка meta | 2 | S |
| `PUT /allocation-rules` | `PUT /income-allocation-rules` | implemented | единицы, обёртка meta, expectedVersion | 2 | S |
| `GET /categories` | `GET /categories` | implemented | единицы, обёртка meta | 2 | S |
| `POST /daily-needs` | `POST /daily-needs` | implemented | единицы, обёртка meta, expectedVersion | 3 | S |
| `DELETE /daily-needs/{need_id}` | `DELETE /daily-needs/{id}` | implemented | единицы, обёртка meta, expectedVersion | 3 | S |
| `PUT /daily-needs/{need_id}` | `PUT /daily-needs/{id}` | implemented | единицы, обёртка meta, expectedVersion | 3 | S |
| `GET /dashboard/summary` | `GET /dashboard` | partial | чистый капитал и резерв считает клиент; долг неизвестен | 4 | M |
| `GET /forecast/balance` | `GET /cashflow`<br>`POST /forecast-runs`<br>`GET /forecast-runs/{id}` | partial | дневной прогноз без плана; календарь — месячный агрегат; синхронно; порог 90 дней есть с 2026-12-25 (`probabilistic`, `needDays`); запуск сохраняется, но не читается по id; качества нет. С 2026-12-10 в v1 есть `summary` (когда остаток уходит в минус, на сколько, какие платежи перед этим, ближайший доход, дневной потолок и сколько отложить, подушка и КДН; SoT-018) и `historyRiskDays` (дни риска в темпе последних месяцев), в v2 места пока нет | 3 | L |
| `GET /forecast/month-end` | `POST /forecast-runs`<br>`GET /forecast-runs/{id}` | partial | синхронно; нет порога 90 дней; запуск сохраняется, но не читается по id; качества нет | 5 | L |
| `GET /goals` | `GET /goals` | partial | saved — введённое число, не allocations | 2 | M |
| `POST /goals` | `POST /goals` | partial | ответ без id; saved принимается от клиента | 2 | M |
| `DELETE /goals/{goal_id}` | `PATCH /goals/{id}` | partial | изменения нет, только удаление | 2 | M |
| `PATCH /goals/{goal_id}` | `PATCH /goals/{id}` | partial | параметры и связь со счётом (`accountId`: накоплено = остаток счёта); нет приоритета, паузы, архива | 2 | S |
| `POST /imports` | `POST /imports/{id}/confirm` | partial | файл загружается повторно, выбора строк нет | 5 | L |
| `POST /imports/preview` | `POST /imports` | partial | синхронно, без строк и статусов; PDF, без CSV | 5 | L |
| `GET /income-allocations` | `GET /income-allocations` | implemented | единицы, обёртка meta | 2 | S |
| `POST /income-allocations/{tx_id}` | `POST /income-allocations/{ledgerEntryId}/decision` | partial | защищает сумму, но не создаёт allocation на счёте | 2 | M |
| `GET /income-sources` | `GET /recurring-rules` | partial | две сущности; нет startDate и accountId | 3 | M |
| `POST /income-sources` | `POST /recurring-rules` | partial | две сущности; нет startDate и accountId | 3 | M |
| `DELETE /income-sources/{inc_id}` | `PATCH /recurring-rules/{id}` | partial | нет даты действия изменения; удаление физическое | 3 | M |
| `PATCH /income-sources/{inc_id}` | `PATCH /recurring-rules/{id}` | partial | нет даты действия изменения; удаление физическое | 3 | M |
| `GET /insights` | `GET /insights` | partial | два источника: старые и база знаний | 6 | M |
| `GET /insights/knowledge-base` | `GET /insights/knowledge-base` | implemented | единицы, обёртка meta | 6 | S |
| `GET /insights/settings` | `GET /insights/settings` | implemented | единицы, обёртка meta | 6 | S |
| `PATCH /insights/settings` | `PATCH /insights/settings` | implemented | единицы, обёртка meta, expectedVersion | 6 | S |
| `GET /insights/smart` | `GET /insights` | partial | два источника: старые и база знаний | 6 | M |
| `POST /insights/smart/hide` | `POST /insights/{id}/dismiss` | partial | три разных маршрута | 6 | M |
| `POST /insights/smart/snooze` | `POST /insights/{id}/dismiss` | partial | три разных маршрута | 6 | M |
| `POST /insights/{insight_id}/dismiss` | `POST /insights/{id}/dismiss` | partial | три разных маршрута | 6 | M |
| `GET /macro/city-prices` | `GET /macro/city-prices` | implemented | единицы, обёртка meta | позже | S |
| `GET /macro/overview` | `GET /macro/overview` | implemented | единицы, обёртка meta | позже | S |
| `GET /macro/personal-inflation` | `GET /macro/personal-inflation` | implemented | единицы, обёртка meta | позже | S |
| `GET /macro/series/{code}` | `GET /macro/series/{code}` | implemented | единицы, обёртка meta | позже | S |
| `DELETE /me` | `POST /deletion-requests` | partial | сразу в запросе, без отслеживаемой задачи | 6 | M |
| `GET /me` | `GET /profile` | implemented | единицы, обёртка meta | 3 | S |
| `PATCH /me` | `PATCH /profile` | implemented | единицы, обёртка meta, expectedVersion | 3 | S |
| `GET /merchant-rules` | `GET /merchant-rules` | implemented | единицы, обёртка meta | 2 | S |
| `DELETE /merchant-rules/{rule_id}` | `DELETE /merchant-rules/{id}` | implemented | единицы, обёртка meta, expectedVersion | 2 | S |
| `GET /money-plan` | `GET /readiness`<br>`GET /set-aside`<br>`GET /daily-needs`<br>`GET /everyday-spending`<br>`GET /safe-to-spend` | partial<br>implemented | есть отдельные признаки (missing, source), единого статуса нет; нет списка вычетов, плана, выбора горизонта; floor в тенге. С 2026-12-10 в v1 есть `strategies` — три темпа трат поверх лимита (SoT-015; `windowDays` и `enoughDays` — окно и порог «мало данных» из системных переменных), в v2 места пока нет | 3 | L |
| `PUT /money-plan/strategy` | остаётся в v1 | — | выбранная стратегия трат («Жёстко экономить», «Нормальный темп», «Шиковать»; null — не выбрана), ни одно число от неё не меняется (SoT-015, 2026-12-10) | позже | S |
| `POST /income-sources/{inc_id}/late` | остаётся в v1 | — | ответ о непришедшей выплате: задерживается до даты или доход закончился (`services/money_plan.late_payouts`) |
| `PUT /money-plan/windfall` | остаётся в v1 | — | разовая сумма: вся в дневной лимит или часть отложена до решения (`services/limit_inputs.windfall`) |
| `POST /refresh` | остаётся в v1 | — | кнопка «Обновить данные»: сервер забывает сохранённые значения этого человека (`core/respcache`) |
| `GET /notifications` | `GET /notifications` | partial | без курсора и лимита; уведомления собираются из данных при запросе (платежи на 3 дня вперёд и до 5 дней просрочки, важные умные карточки, очередь проверки, выписки за 7 дней), хранится только список прочитанных; факты в `facts`, слова на клиенте (`lib/notifications.ts`) | 6 | M |
| `POST /notifications/read` | — | partial | отметка «прочитано» по id или всех сразу; id содержит факт (платёж и месяц, отпечаток карточки), изменившийся факт снова непрочитан | 6 | S |
| `GET /obligations` | `GET /recurring-rules` | partial | две сущности; нет startDate и accountId | 3 | M |
| `POST /obligations` | `POST /recurring-rules` | partial | две сущности; нет startDate и accountId | 3 | M |
| `GET /obligations/calendar` | `GET /cashflow` | partial | дневной прогноз без плана; календарь — месячный агрегат | 3 | L |
| `GET /obligations/dti-history` | `GET /debts/dti-history` | implemented | единицы, обёртка meta | позже | S |
| `GET /obligations/dti-payments` | `GET /debts/payments` | implemented | единицы, обёртка meta | позже | S |
| `GET /loans` | `GET /debts/loans` | partial | кредиты и рассрочки (SoT-014): остаток долга, плановая и досрочная части платежей, платежи, ждущие выбора кредита; суммы в тенге, без обёртки meta | позже | M |
| `POST /loans/{ob_id}/prepay` | — | нет | «что если погасить досрочно» в окне кредита, ничего не сохраняет | позже | S |
| `POST /loans/{ob_id}/close`, `POST /loans/{ob_id}/reopen` | — | нет | ручное закрытие рассрочки (остаток 0 с даты, платежи после её месяца пропадают) и возврат | позже | S |
| `POST /loans/certificate` | — | нет | сохраняет подтверждённые остатки из справки Kaspi о задолженности (разбор и сверка в `POST /imports/preview`, поле `certificate`); суммы в тенге | позже | S |
| `DELETE /obligations/{ob_id}` | `PATCH /recurring-rules/{id}` | partial | нет даты действия изменения; удаление физическое | 3 | M |
| `POST /obligations/match-preview` | `POST /recurring-rules/match-preview` | implemented | единицы, обёртка meta | 3 | S |
| `GET /savings-masks` | `GET /savings-masks` | implemented | обёртка meta | 3 | S |
| `POST /savings-masks` | `POST /savings-masks` | implemented | обёртка meta | 3 | S |
| `DELETE /savings-masks/{mask_id}` | `DELETE /savings-masks/{id}` | implemented | обёртка meta | 3 | S |
| `GET /obligations/payment-history` | `GET /recurring-rules/payment-history` | implemented | единицы, обёртка meta | 3 | S |
| `PUT /obligations/{ob_id}/paid-months/{month}` | `PUT /recurring-rules/{id}/paid-months/{month}` | implemented | в v2 отдаётся список отметок | 3 | S |
| `DELETE /obligations/{ob_id}/paid-months/{month}` | `DELETE /recurring-rules/{id}/paid-months/{month}` | implemented | в v2 отдаётся список отметок | 3 | S |
| `POST /obligations/{ob_id}/match-rules` | `PATCH /recurring-rules/{id}` | partial | маска — отдельный ресурс, в v2 список `matchMasks` | 3 | S |
| `PATCH /obligations/{ob_id}/match-rules/{rule_id}` | `PATCH /recurring-rules/{id}` | partial | маска — отдельный ресурс, в v2 список `matchMasks` | 3 | S |
| `DELETE /obligations/{ob_id}/match-rules/{rule_id}` | `PATCH /recurring-rules/{id}` | partial | маска — отдельный ресурс, в v2 список `matchMasks` | 3 | S |
| `GET /obligations/{ob_id}/payments` | `GET /recurring-rules/{id}/payments` | implemented | единицы, обёртка meta | 3 | S |
| `POST /obligations/{ob_id}/payments` | `POST /recurring-rules/{id}/payments` | implemented | единицы, обёртка meta | 3 | S |
| `GET /obligations/{ob_id}/payment-candidates` | `GET /recurring-rules/{id}/payment-candidates` | implemented | единицы, обёртка meta | 3 | S |
| `GET /income-sources/{inc_id}/receipt-candidates` | `GET /recurring-rules/{id}/payment-candidates` | partial | в v1 у дохода свой путь; кандидаты — поступления | 3 | S |
| `POST /income-sources/{inc_id}/receipts` | `POST /recurring-rules/{id}/payments` | partial | в v1 у дохода свой путь и поле period (дата выплаты) | 3 | S |
| `DELETE /income-sources/{inc_id}/receipts/{tx_id}` | `POST /recurring-rules/{id}/payments/{transactionId}/reject` | partial | в v1 связь удаляется, отказа не запоминает | 3 | S |
| `POST /obligations/{ob_id}/payments/{tx_id}/reject` | `POST /recurring-rules/{id}/payments/{transactionId}/reject` | implemented | единицы, обёртка meta | 3 | S |
| `POST /obligations/{ob_id}/payments/{tx_id}/restore` | `POST /recurring-rules/{id}/payments/{transactionId}/restore` | implemented | единицы, обёртка meta | 3 | S |
| `PATCH /obligations/{ob_id}` | `PATCH /recurring-rules/{id}` | partial | нет даты действия изменения; удаление физическое | 3 | M |
| `PUT /overrides/{target_type}/{target_id}/{month}` | `PUT /calculation-rules/{targetType}/{targetId}/overrides/{month}` | implemented | единицы, обёртка meta, expectedVersion | 3 | S |
| `GET /planned-payments` | `GET /planned-events` | partial | нет confidence, planId, version | 3 | M |
| `POST /planned-payments` | `POST /planned-events` | partial | нет confidence и planId | 3 | M |
| `DELETE /planned-payments/{pid}` | `PATCH /planned-events/{id}` | partial | есть физическое удаление; влияние до сохранения не показывается | 3 | M |
| `PATCH /planned-payments/{pid}` | `PATCH /planned-events/{id}` | partial | есть физическое удаление; влияние до сохранения не показывается | 3 | M |
| `POST /planned-payments/{pid}/settle` | `POST /settlements` | partial | переплата не видна; нет идемпотентности | 2 | M |
| `DELETE /planned-payments/{pid}/settlements/{tx_id}` | остаётся в v1 | — | снять привязку операции к плановой статье (например, ошибочную автоматическую после импорта); в v2 появится вместе с командами расчётов | после settlements | S |
| `GET /profile/basis` | `GET /profile`<br>`GET /planning-basis`<br>`GET /readiness` | implemented<br>partial | есть отдельные признаки (missing, source), единого статуса нет | 3 | S |
| `GET /rates` | `GET /rates` | implemented | единицы, обёртка meta | позже | S |
| `GET /resilience` | `GET /resilience` | partial | балл выдаётся при неполных компонентах | 5 | L |
| `GET /resilience/history` | `GET /resilience/history` | implemented | единицы, обёртка meta | 5 | S |
| `POST /rules/preview` | `POST /calculation-rules/preview` | implemented | единицы, обёртка meta, expectedVersion | 3 | S |
| `GET /rules/variables` | `GET /calculation-rules/variables` | implemented | единицы, обёртка meta | 3 | S |
| `DELETE /rules/{target_type}/{target_id}` | `DELETE /calculation-rules/{targetType}/{targetId}` | implemented | единицы, обёртка meta, expectedVersion | 3 | S |
| `PUT /rules/{target_type}/{target_id}` | `PUT /calculation-rules/{targetType}/{targetId}` | implemented | единицы, обёртка meta, expectedVersion | 3 | S |
| `GET /scenarios` | `GET /scenarios` | partial | нет baseRun и resultRun | 5 | L |
| `POST /scenarios` | `POST /scenarios` | partial | сохранение и расчёт раздельны, результат не хранится | 5 | L |
| `GET /scenarios/presets` | `GET /scenarios/presets` | implemented | единицы, обёртка meta | 5 | S |
| `POST /scenarios/run` | `POST /scenarios` | partial | сохранение и расчёт раздельны, результат не хранится | 5 | L |
| `GET /assistant` | остаётся в v1 | — | Вопросы ассистента | позже | S |
| `POST /assistant/ask` | остаётся в v1 | — | Ответ на вопрос-чип: считает код, локальная модель только пересказывает | позже | S |
| `POST /assistant/chat` | остаётся в v1 | — | Свободный вопрос: модель выбирает инструменты, числа сверяются с их цифрами (ADR-0013) | позже | S |
| `GET /assistant/chat/history`, `DELETE /assistant/chat/history` | остаются в v1 | — | История чата с ассистентом: последние 100 реплик, очистка человеком | позже | S |
| `GET /assistant/mcp/tokens`, `POST /assistant/mcp/tokens`, `DELETE /assistant/mcp/tokens/{token_id}`, `GET /assistant/mcp/calls` | остаются в v1 | — | Личные токены для внешних ИИ-клиентов: области, срок, отзыв, журнал вызовов (ADR-0013) | позже | S |
| `POST /mcp` | вне схемы | — | Сервер MCP (JSON-RPC), только по токену `mcp_…`; в OpenAPI не входит | — | — |
| `GET /challenge` | остаётся в v1 | — | Недельный челлендж по категории | позже | S |
| `POST /challenge` | остаётся в v1 | — | Начать челлендж | позже | S |
| `DELETE /challenge` | остаётся в v1 | — | Остановить челлендж | позже | S |
| `GET /prices` | остаётся в v1 | — | Цены города: официальные, от людей (медиана от 3 человек), своя | позже | S |
| `PUT /prices` | остаётся в v1 | — | Назвать цену товара в городе, без магазина | позже | S |
| `DELETE /prices` | остаётся в v1 | — | Убрать свою цену | позже | S |
| `GET /dreams` | остаётся в v1 | — | Мечты с этапами и диапазоном дат | позже | S |
| `POST /dreams` | остаётся в v1 | — | Новая мечта | позже | S |
| `PATCH /dreams/{dream_id}` | остаётся в v1 | — | Название и «зачем» | позже | S |
| `DELETE /dreams/{dream_id}` | остаётся в v1 | — | Удалить мечту, цели остаются | позже | S |
| `POST /dreams/{dream_id}/stages` | остаётся в v1 | — | Цель как следующий этап | позже | S |
| `DELETE /dreams/{dream_id}/stages/{goal_id}` | остаётся в v1 | — | Убрать цель из мечты | позже | S |
| `GET /stories/month` | остаётся в v1 | — | «Итоги месяца»: карточки сторис за завершённый месяц | позже | S |
| `GET /stories/banner` | остаётся в v1 | — | Месяц для плашки «Итоги готовы» на «Обзоре» | позже | S |
| `POST /stories/month/seen` | остаётся в v1 | — | Отметка просмотра сторис (до конца или нет) | позже | S |
| `GET /push/key` | остаётся в v1 | — | Публичный ключ напоминаний | позже | S |
| `POST /push/subscriptions` | остаётся в v1 | — | Подписать браузер на напоминания | позже | S |
| `DELETE /push/subscriptions` | остаётся в v1 | — | Отключить напоминания | позже | S |
| `POST /plan/compare` | остаётся в v1 | — | «Сравнить два варианта»: до четырёх наборов решений (покупка, рассрочка, платёж или доход, досрочное погашение, обмен долларов) на одном прогнозе до выбранной даты; новый график кредита (SoT-018, 2026-12-10). Вместе с ним убраны маршруты второй модели риска и экранов, которых больше нет: `GET /cushion`, `GET /assets/options`, `GET /stress/scenarios`, `GET /stress/scenarios/{sc_id}`, `GET /debts/plan`, `GET /scenarios/catalog*`, `POST /scenarios/catalog/{sid}/run`, `POST /scenarios/tree`, `POST /scenarios/compare`, `GET /fx-position` | позже | M |
| `GET /money-plan/spend-check` | остаётся в v1 | — | «Могу ли я потратить»: сумма против дневного лимита, только чтение (вердикт, лимит до и после, нехватка, максимум на сегодня) | позже | S |
| `GET /subcategories` | остаётся в v1 | — | подкатегории внутри категорий: общие из каталога и свои (2026-12-16) | позже | S |
| `POST /subcategories/custom` | остаётся в v1 | — | своя подкатегория | позже | S |
| `PATCH /subcategories/custom/{sub_id}` | остаётся в v1 | — | переименовать или скрыть | позже | S |
| `DELETE /subcategories/custom/{sub_id}` | остаётся в v1 | — | удалить свою, операции остаются в категории | позже | S |
| `GET /subcategories/survey/next` | остаётся в v1 | — | короткий необязательный опрос: можно ли спросить сейчас | позже | S |
| `GET /subcategories/survey/{category}` | остаётся в v1 | — | карточки опроса по категории | позже | S |
| `POST /subcategories/survey/{category}/answer` | остаётся в v1 | — | ответ | позже | S |
| `POST /subcategories/survey/{category}/skip` | остаётся в v1 | — | пропуск | позже | S |
| `PUT /merchant-subs` | остаётся в v1 | — | к какой подкатегории относится место (личное) | позже | S |
| `PUT /transactions/{tx_id}/sub` | остаётся в v1 | — | отметка одной операции | позже | S |
| `GET /categories/{category}/breakdown` | остаётся в v1 | — | что внутри категории, с долей «по данным» и диапазоном | позже | S |
| `POST /categories/{category}/not-this` | остаётся в v1 | — | «это не так» | позже | S |
| `DELETE /scenarios/{scenario_id}` | `DELETE /scenarios/{id}` | implemented | единицы, обёртка meta, expectedVersion | 5 | S |
| `GET /transactions` | `GET /transactions` | partial | offset вместо cursor, limit до 10 000, нет итогов по всей выборке | 2 | M |
| `GET /transactions/totals` | `GET /transactions` (итоги выборки) | partial | доход, траты и переводы между своими счетами для тех же фильтров (дни, счёт, банк) по правилам `services/analytics`; экраны больше не складывают строки сами (точки истины, шаг 8, 2026-12-10). В v1 тот же ответ добавил `/money-plan` → `accounts`, `plan.payments`, `/obligations/dti-history` → `level`, `okBelow`, `riskFrom` | 2 | S |
| `POST /transactions` | `POST /transactions` | partial | нет идемпотентности и версии счёта | 2 | M |
| `POST /transactions/bulk-categorize` | `POST /transactions/bulk-categorize` | implemented | единицы, обёртка meta, expectedVersion | 2 | S |
| `DELETE /transactions/{tx_id}` | `POST /transactions/{id}/reversal` | partial | отметка voided вместо компенсирующей проводки; ручная операция удаляется физически | 2 | L |
| `PATCH /transactions/{tx_id}` | `POST /transactions/{id}/corrections`<br>`PATCH /transactions/{id}/classification` | partial<br>implemented | нет причины, автора и expectedVersion | 2 | M |
| `POST /transactions/{tx_id}/hint` | `PATCH /transactions/{id}/classification` | partial | подсказка общего реестра (SoT-016): принять = категория, выбранная человеком; «Не то» скрывает подсказку продавца. В v2 нет поля `hint` у операции и отдельного ответа «Не то» | 2 | S |
| `GET /transactions/{tx_id}/history` | `GET /transactions/{id}/history` | partial | нет автора и причины | 2 | M |
| `PATCH /transactions/{tx_id}/kind` | `PATCH /transactions/{id}/classification` | implemented | единицы, обёртка meta, expectedVersion | 2 | S |
| `POST /transactions/{tx_id}/restore` | `POST /transactions/{id}/reversal` | partial | отметка voided вместо компенсирующей проводки; ручная операция удаляется физически | 2 | L |
| `POST /transactions/{tx_id}/void` | `POST /transactions/{id}/reversal` | partial | отметка voided вместо компенсирующей проводки; ручная операция удаляется физически | 2 | L |
| `POST /transfers` | `POST /transfers` | partial | 422 вместо INSUFFICIENT_FUNDS; нет allocation | 2 | M |
| `GET /transfers/candidates` | `GET /transfers/candidates` | implemented | единицы, обёртка meta | 2 | S |
| `POST /transfers/link` | `POST /transfers/link` | implemented | единицы, обёртка meta, expectedVersion | 2 | S |
| `PUT /obligations/{ob_id}/amounts/{month}` | `PUT /recurring-rules/{id}/amounts/{month}` | partial | в v1 сумма числом, нет версии записи | 2 | S |
| `DELETE /obligations/{ob_id}/amounts/{month}` | `DELETE /recurring-rules/{id}/amounts/{month}` | partial | в v1 нет версии записи | 2 | S |
| `POST /goals/{goal_id}/contributions` | `POST /goals/{id}/contributions` | partial | в v1 вложение без счёта, не allocation; нет идемпотентности | 2 | S |
| `POST /goals/{goal_id}/withdrawals` | `POST /goals/{id}/withdrawals` | partial | в v1 снятие без счёта, запись со знаком минус; нет идемпотентности | 2 | S |
| `DELETE /goals/{goal_id}/contributions/{contribution_id}` | `DELETE /goals/{id}/contributions/{contributionId}` | partial | в v2 это освобождение распределения | 2 | S |
| `PUT /transactions/{tx_id}/goal` | `PUT /transactions/{id}/goal` | partial | в v2 goalId задаётся у перевода | 2 | S |
| `POST /transfers/pair` | `POST /transfers/pair` | partial | v1 принимает сумму числом в тенге и отвечает списком из двух операций | 2 | S |
| `POST /categories` | `POST /categories` | partial | v1 отвечает категорией без версии | 2 | S |
| `PATCH /categories/{category_id}` | `PATCH /categories/{category_id}` | partial | v1 без версии объекта | 2 | S |
| `DELETE /categories/{category_id}` | `DELETE /categories/{category_id}` | partial | v1 принимает категорию для переноса параметром moveTo | 2 | S |

## Новое в v2 (в v1 нет)

| v2 | Назначение | Пакет | Размер |
|---|---|---|---|
| `GET /onboarding` | Состояние шагов | 3 | L |
| `PATCH /onboarding` | Сохранить шаг | 3 | L |
| `GET /jobs/{id}` | Статус долгой задачи | 5 | M |
| `GET /imports` | Задачи импорта | 5 | L |
| `GET /imports/{id}` | Статус, строки, ошибки, дубли | 5 | L |
| `GET /budgets/{month}` | Лимиты месяца | 4 | M |
| `PUT /budgets/{month}` | Задать лимиты | 4 | M |
| `GET /allocations` | Распределения | 2 | M |
| `POST /allocations` | Назначить имеющиеся деньги | 2 | M |
| `POST /allocations/{id}/release` | Освободить распределение | 2 | M |
| `GET /month-plans` | Планы | 3 | L |
| `POST /month-plans` | Черновик месяца | 3 | L |
| `GET /month-plans/{id}` | План и версия | 3 | L |
| `PATCH /month-plans/{id}` | Изменить черновик | 3 | L |
| `POST /month-plans/{id}/activate` | Проверить готовность и активировать | 3 | L |
| `POST /month-plans/{id}/revise` | Новая версия активного плана | 3 | L |
| `POST /month-plans/{id}/close` | Сверить и закрыть | 3 | L |
| `POST /month-plans/{id}/rollover` | Черновик следующего месяца | 3 | L |
| `POST /scenarios/{id}/apply-to-plan` | Перенести в план | 5 | L |
| `POST /strategies/compare` | Сравнить распределение взносов | 5 | L |
| `GET /quests` | Задания | 6 | M |
| `POST /quests/{id}/complete` | Проверить основание награды | 6 | M |
| `POST /lessons/{id}/answers` | Проверить ответы | 6 | M |
| `POST /exports` | Экспорт | 6 | M |

## Инварианты BR-01…BR-09 в v1

| BR | Состояние | Что меняет v2 |
|---|---|---|
| BR-01 Единицы | частично | Строка минимальных единиц вместо числа, разбор без float |
| BR-02 Остатки | частично | Opening balance, статус pending, единое правило для операций после сверки |
| BR-03 Капитал | частично | Долг и его части учитывает сервер |
| BR-04 Распределения | нет | Allocations, обеспеченные остатком |
| BR-05 Двойной учёт | частично | Settlement с проверкой сумм для всех регулярных статей |
| BR-06 Даты | соблюдается | ADR-0011 |
| BR-07 Конкурентность | частично | Перевод: уникальный ключ команды, сверка тела, блокировка счёта — сделано. Версии объектов — в v2 |
| BR-08 Полнота | частично | Единые completeness и readiness |
| BR-09 Аудит | частично | Автор, причина, компенсирующая проводка |

## Другие расхождения с ТЗ

- **D03:** вероятности и индекс баланса и устойчивости ждут 90 дней истории (с 2026-12-25); полоса месячного прогноза `month-end` и сравнение вариантов порог не проверяют.
- **Индекс:** при нехватке месяцев компонент волатильности заменяется на 0,5; ТЗ требует не выдавать балл.
- **Точность предела:** `safeDaily` округляется вниз до тенге на сервере; ТЗ — до тиына, тенге только в интерфейсе.
- **Горизонт:** без подтверждённого дохода конец месяца берётся автоматически; ТЗ — пользователь выбирает явно.
- **Переводы:** v1 разрешает разные валюты с двумя суммами; ТЗ P0 — одна валюта. Оставлено (ADR-0010).
- **Миграции:** Alembic нет, есть только добавление таблиц и колонок.
- **Права на данные:** экспорт собирает клиент; удаление данных и аккаунта есть, отслеживаемой задачи нет.
- **FR-02:** восстановления доступа по почте нет.
- **Сверх ТЗ в v1:** курсы НБ РК и валютные счета, заморозка депозитов, правила расчёта сумм, ежедневные потребности, распределение поступлений, предложение отложить, база знаний подсказок. Все внесены в контракт v2.

## Проактивные накопления (только v1)

`GET /assistant/messages`, `POST /assistant/messages/{message_id}/actions`, `PUT /assistant/nudges`, `GET /assistant/plan`, `POST /assistant/plan/apply`, `POST /assistant/plan/done`: лента накоплений центра уведомлений и «План на зарплату». Места в v2 пока нет.
