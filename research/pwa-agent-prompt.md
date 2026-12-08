# Задание агенту: сделать фронтенд установимой PWA

Ты работаешь в репозитории `~/Documents/AITU/diploma/AITU-Diploma` (дипломный проект Financial Life Navigator: личные финансы, Казахстан, интерфейс на русском). Контекста прошлых разговоров у тебя нет, всё нужное здесь. Описание снято с `dev` на коммите `b44d935` (2026-12-08). Перед работой сверь его с кодом: если расходится, прав код. Прочитай также `AGENTS.md` в корне (не коммитится) и `frontend/AGENTS.md`.

## 1. Цель

Приложение ставится на телефон и компьютер как обычное: своя иконка, окно без адресной строки, быстрые действия, понятный экран без интернета, а на Android PDF-выписку можно отправить в приложение через «Поделиться» из приложения банка. Это не офлайн-режим: **никакие данные пользователя не кэшируются**.

## 2. Правила работы (обязательны)

- База: локальная ветка `dev`. Работай в отдельном worktree: `git worktree add -b pwa ../wt-pwa dev`.
- Основная папка общая с другими сессиями, там чужие незакоммиченные файлы. В ней нельзя делать `checkout`, `stash`, `reset`, `git add -A`, `git add .`. В коммит добавляй только свои пути поимённо.
- Коммиты на русском, в стиле `git log`, **без строк Claude и без Co-Authored-By**.
- Когда тесты и сборка зелёные: в своём worktree `git rebase dev`, затем в основной папке `git merge --ff-only pwa`, после этого удали worktree и ветку. Если merge не проходит из-за чужих незакоммиченных правок, ничего не откатывай, напиши владельцу.
- **Не пушить и не открывать PR.** Репозиторий публичный, push в `main` выкатывает прод.
- Не тестировать на `demo@zapas.kz`, на реальном аккаунте и на БД из docker volume. Не пересобирать контейнеры владельца. Тестовый пользователь: `navigator-test@example.com` из `python -m app.dev_user` на scratch-SQLite.
- Не коммитить `.env`, `docker-compose.override.yml`, реальные выписки, скриншоты с данными.
- Новые зависимости не нужны. Особенно не ставь `vite-plugin-pwa`/Workbox: сборка идёт через `@lovable.dev/vite-tanstack-config` + TanStack Start + Nitro, service worker напиши руками.

## 3. Как устроен фронтенд

- `frontend/`: React 19, TypeScript, TanStack Start/Router/Query, Vite 8, Bun 1.3.14. **Файла `index.html` нет**: HTML рендерит сервер, `<head>` задаётся в `src/routes/__root.tsx` (`head()` → `meta`, `links`; оболочка `RootShell`).
- Серверный вход `src/server.ts` (подключён в `vite.config.ts`). Плагины из lovable-конфига повторно не добавлять.
- Рабочий экран один: `/navigator` (`src/routes/navigator.tsx`, `ssr: false`). Публичные: `/`, `/login`, `/register`, `/onboarding`, `/privacy`, `/consent`; ещё `/admin`, `/observer`. Старые `/dashboard`, `/expenses` и т.п. только редиректят.
- Состояние Navigator в адресе: `?tab=` (`home`, `month`, `dates`, `payments`, `transactions`, `goals`, …, полный список в `components/navigator/model.ts`), разбор в `components/navigator/url-state.ts`. `/login?next=` принимает только `/navigator` и `/onboarding`, query теряется.
- Режимы: «Демо» (вымышленные данные в localStorage, `?mode=demo`) и «Мои данные» (`?mode=live`), выбор в `components/navigator/Navigator.tsx`. При `VITE_APP_ENV=production` демо нет.
- Телефон (≤650px): нижняя панель из 5 кнопок (`NavigatorFrame.tsx`, `shell.css`), «Ещё» открывает лист; круглый «+» над панелью.
- `public/`: `favicon.svg`, `favicon-32.png`, `favicon.ico`, `apple-touch-icon.png` (180×180), `robots.txt`. Манифеста и service worker нет.
- Значок: компас. В `favicon.svg` фон `#b5dfd4` (скругление 9 из 32), штрих `#005245`.
- Цвета: только роли `var(--nv-*)` из `components/navigator/tokens.css`, hex в компонентах и CSS экранов запрещён. Белый фон `--nv-ground`, тёмная панель `--nv-rail: oklch(0.225 0 0)`, действие `--nv-deep: oklch(0.39 0.075 178)`. Hex допустим только там, где переменные не работают: манифест, `meta theme-color`, SVG иконок, статический `offline.html`.
- Тексты интерфейса: `src/i18n/ru.ts`. Чистая логика: `src/lib/*.ts` с тестом рядом.
- Safe-area уже частично есть (`shell.css`, `dialog.css`, `.nav-offline`), в viewport уже стоит `viewport-fit=cover`. Поля ввода уже 16px в основных местах.

## 4. API, вход и то, что нельзя кэшировать

- Все запросы идут через `src/api/client.ts` (`api`, `q`) и `src/lib/auth.ts`. База `VITE_API_URL`, по умолчанию `/api/v1` (тот же origin, Caddy проксирует на FastAPI). API может быть и на другом origin.
- Вход: JWT на 12 часов в заголовке `Authorization`, хранится в **`sessionStorage`** (`fs_session`). Следствие: установленное приложение после полного закрытия просит войти заново. **Это не меняй** (перенос токена — отдельное решение владельца), только упомяни в отчёте.
- 401 → `dropSession()`; выход — `signOut()`. Есть «вход от имени» администратора (`session.back`) и роль `observer`, они не импортируют выписки.
- Бэкенд уже отдаёт `Cache-Control: no-store` на всё.
- Потеря связи уже обработана: `lib/connection.ts`, `components/ConnectionBanner.tsx` (плашка «Нет соединения, показаны последние данные», автоповтор), `lib/query-client.ts`. Не дублируй и не ломай.
- Service worker **никогда** не перехватывает и не кладёт в кэш: `/api/*`, `/healthz`, любые запросы с `Authorization`, любые чужие origin (API, Google Fonts, аналитика), любые не-GET (кроме POST `/share-target`), HTML-страницы.

## 5. Импорт выписки (нужен для Share Target и shortcuts)

- Формат только **PDF**. CSV и XLS не поддерживаются, не добавляй их.
- Компонент `components/navigator/live/ImportPanel.tsx`. Используется в `LiveTransactions.tsx` (кнопка «импорт», состояние `importing`; панель открыта сама, если операций нет) и в `AccountWays.tsx` (онбординг и профиль).
- Поток: выбор банка (`Kaspi Bank`, `Halyk Bank`, `Freedom Bank`, `ForteBank`, `Eurasian Bank`) и файла → `api.previewStatement(bank, file)` = `POST /api/v1/imports/preview` (multipart `bank`, `file`; ничего не сохраняет) → пользователь подтверждает счёт → `api.importStatement(bank, file, accountId)` = `POST /api/v1/imports` (`accountId`: `auto` | `new` | id). Банк сервер определяет по самому PDF, выбранный — запасной вариант.
- Лимит 10 МБ (`lib/http-errors.ts`: `uploadSizeError`, таймаут 150 с). 40 разборов на человека за 15 минут.
- Дедупликация на сервере (`backend/app/services/imports.py`, `dedup_key`): повторный импорт операций не добавляет. На фронте ничего для этого делать не надо.
- Бэкенд менять не нужно.

## 6. Сервер, деплой, CSP

- Nginx нет. Прод: один VPS, Docker Compose: `gateway` (Caddy, `Caddyfile`: `/api/*` и `/healthz` → backend, остальное → frontend:8080) → `frontend` (Node, Nitro `node-server`, `frontend/Dockerfile`). Файлы: `docker-compose.yml`, `docker-compose.prod.yml`, `.github/workflows/ci-cd.yml`, `docs/deployment.md`. Есть и `frontend/vercel.json` (`NITRO_PRESET=vercel bun run build`), сборка под него тоже не должна сломаться.
- CSP ставит `src/server.ts` (`withSecurityHeaders`, только в PROD): `default-src 'self'`; `script-src 'self' 'nonce-…'`; `style-src 'self' 'unsafe-inline' https://fonts.googleapis.com`; `font-src 'self' https://fonts.gstatic.com`; `img-src 'self' data: blob:`; `connect-src 'self' [origin API]`; `object-src 'none'`; `base-uri 'none'`; `form-action 'self'`; `frame-ancestors 'none'`. Плюс nosniff, X-Frame-Options, Referrer-Policy, Permissions-Policy, HSTS.
- Для SW и манифеста ослаблять ничего не нужно. Добавь явно `worker-src 'self'` и `manifest-src 'self'`. Без `unsafe-inline` в `script-src`, регистрацию SW делай из кода приложения, не inline-скриптом.
- Заголовки API (`backend/app/core/middleware.py`) не трогать.
- Статику из `public/` Nitro, вероятно, отдаёт мимо `server.ts` (без CSP). Проверь `curl -I` после сборки: тип `application/manifest+json` у манифеста, JavaScript у `/sw.js`, и что `/sw.js` не кэшируется надолго. Если кэшируется, задай `Cache-Control: no-cache` в `Caddyfile`.

## 7. Согласие и аналитика

В `dev` на момент написания Google Analytics нет. Он лежит в невлитой ветке `usage-analytics` (`lib/analytics.ts`, `components/AnalyticsGate.tsx`, баннер согласия `.nav-consent` внизу справа на `bottom: 76px + safe-area`, правки CSP в `server.ts`, а также `__root.tsx`, `ImportPanel.tsx`, `ru.ts`). Сам эту ветку не вливай. Проверь `git log dev`: если её уже влили, сохрани её CSP-источники и согласие, не отправляй ничего в аналитику из SW и сделай так, чтобы твои плашки не перекрывали баннер согласия. Если не влили, делай правки в общих файлах маленькими, чтобы потом не было больших конфликтов. Тексты `i18n/legal.ts` и `CONSENT_VERSION` не менять.

## 8. Фичи

Делай по порядку, каждую отдельным коммитом с тестами.

### 8.1 Манифест, иконки, shortcuts

Файлы: новый `frontend/public/manifest.webmanifest`, `frontend/public/icons/*`, правки `routes/__root.tsx`, `components/navigator/live/LiveNavigator.tsx`, `LiveTransactions.tsx`.

- Манифест: `id: "/navigator"`, `start_url: "/navigator"`, `scope: "/"`, `display: "standalone"`, `lang: "ru"`, `name: "Financial Life Navigator"`, `short_name: "Navigator"`, `description` по-русски, `background_color: "#ffffff"`, `theme_color` — hex, совпадающий с тем, что видно сверху экрана (по умолчанию белый).
- Иконки PNG 192 и 512 (`purpose: "any"`) и 192, 512 `maskable` (отдельные файлы: фон `#b5dfd4` на всю площадь без скругления, компас внутри центрального круга 80%). Сгенерируй из `favicon.svg` разовым скриптом вне репозитория (headless Chrome или временный `sharp` в scratch-папке); в репозиторий только PNG. Текущие favicon и apple-touch-icon не заменяй.
- В `head`: `rel="manifest"`, `meta theme-color`, `apple-mobile-web-app-capable`, `mobile-web-app-capable`, `apple-mobile-web-app-title`, `apple-mobile-web-app-status-bar-style="default"`.
- Shortcuts: «Загрузить выписку» → `/navigator?tab=transactions&import=1&mode=live`; «Добавить операцию» → `/navigator?tab=transactions&add=1&mode=live`; «Даты платежей» → `/navigator?tab=dates&mode=live`.
- `import=1` открывает `ImportPanel`, `add=1` открывает существующий `TxDialog` (`txOpen` в `LiveNavigator`). Параметр после использования убирай из адреса (`writeUrl(..., "replace")`). Без входа действие просто не выполняется, показывается обычный экран входа.

Готово, когда: Chrome DevTools → Application → Manifest без ошибок и предупреждений об установимости, maskable-иконка не обрезает компас, каждый shortcut открывает нужное, назад/перезагрузка не открывают диалог повторно.

### 8.2 Service worker и баннер обновления

Файлы: шаблон `frontend/sw/sw.js`, `frontend/scripts/stamp-sw.mjs`, `package.json` (`"build": "node scripts/stamp-sw.mjs && vite build"`, так же `build:dev`), `.gitignore` (генерируемый `public/sw.js`), новые `lib/pwa.ts` и `components/UpdateBanner.tsx`, `routes/__root.tsx`, `i18n/ru.ts`, `server.ts`. Проверь, что `Dockerfile` копирует новые папки (`COPY . .`, `.dockerignore`).

- `stamp-sw.mjs` пишет `public/sw.js` с новой версией сборки: без изменения байтов файла браузер не увидит обновление.
- Регистрация только в PROD и только в браузере.
- Кэши: прекэш — `offline.html` и иконки; во время работы cache-first только для своих GET `/assets/*` с хэшем в имени (проверь, что сборка кладёт их туда). Ответы не 200 не кэшировать. В `activate` удалять кэши прошлых версий, ограничить число записей.
- Навигации: только сеть; при сетевой ошибке — `offline.html`. HTML не кэшировать (в нём nonce CSP).
- Не вызывать `skipWaiting()` сразу. Если есть новый ожидающий worker и страница уже под управлением старого, показать «Доступна новая версия» с кнопками «Обновить» и «Позже». «Обновить» → `postMessage` → `skipWaiting` → один `reload` по `controllerchange`. Проверять `registration.update()` при возвращении во вкладку и раз в час. Автоматической перезагрузки без нажатия нет: человек может заполнять форму.

Готово, когда: в Application → Service Workers воркер активен; в Cache Storage после входа и обхода всех разделов нет ни одного `/api/`, `/healthz`, HTML кроме `offline.html` и чужих origin; после второй сборки появляется баннер и «Обновить» подхватывает новую версию; в консоли нет нарушений CSP.

### 8.3 Офлайн-экран

Файлы: `frontend/public/offline.html`.

Статическая страница без внешних ресурсов и без скриптов (стили inline): компас, «Нет интернета», «Данные не хранятся на устройстве. Подключитесь и повторите», ссылка-кнопка «Повторить» на `/navigator`. Читается на 320px, учитывает safe-area. Внутри уже открытого приложения остаётся существующий `ConnectionBanner`.

Готово, когда: DevTools → Network → Offline и перезагрузка показывают эту страницу; после включения сети «Повторить» открывает приложение.

### 8.4 Share Target (Android, desktop Chrome)

Файлы: манифест, `sw/sw.js`, новый `lib/shared-file.ts` (+ тест), `LiveNavigator.tsx`, `LiveTransactions.tsx`, `ImportPanel.tsx` (проп `initialFile`), `lib/auth.ts` (очистка при выходе), `i18n/ru.ts`.

- Манифест: `share_target`: `action: "/share-target"`, `method: "POST"`, `enctype: "multipart/form-data"`, `params.files: [{ name: "file", accept: ["application/pdf", ".pdf"] }]`.
- SW ловит POST `/share-target`, проверяет, что это PDF до 10 МБ, кладёт один файл в **IndexedDB** (не в Cache Storage) с временем и отвечает `303` на `/navigator?tab=transactions&mode=live&shared=1`. Не-PDF и слишком большой файл не сохраняются, в адресе код ошибки, человек видит понятный текст. Файл никуда не отправляется из SW.
- Приложение при открытии `LiveNavigator` с входом проверяет IndexedDB (по самому хранилищу, не по query: после `/login` параметры пропадают), переходит на «Операции», открывает `ImportPanel`, передаёт файл в его `start()`. Дальше обычный предпросмотр с подтверждением, автоимпорта нет.
- Удаляй запись сразу после того, как файл взят в память; запись старше 15 минут удаляй без показа; очищай при `signOut()`. Наблюдателю и при «входе от имени» (`session.back`) файл не показывать, а удалять.
- Если не вошёл: на экране входа в Navigator строка «Войдите, чтобы загрузить выписку».
- POST `/share-target`, дошедший до сервера (SW ещё не активен), должен редиректить 303 в `/navigator?tab=transactions&import=1`, а не давать 404 (обработай в `server.ts`, тело не читать и не логировать).
- iOS Share Target не поддерживает: это нормально, там остаётся выбор файла.

Готово, когда: тесты покрывают выбор/отклонение файла, срок 15 минут и очистку; в браузере форма `multipart` на `/share-target` с синтетическим PDF приводит к предпросмотру, в том числе через вход; после этого IndexedDB пуста. Настоящее «Поделиться» на Android проверяется только на HTTPS или через `adb reverse`; если телефона нет, так и напиши.

### 8.5 Подсказка установки

Файлы: `lib/pwa.ts`, новый `components/navigator/InstallPrompt.tsx`, `live/ProfileGeneral.tsx` (постоянная кнопка), `NavigatorFrame.tsx` (пункт в листе «Ещё»), `i18n/ru.ts`.

- Chrome/Edge/Android: перехватить `beforeinstallprompt`, показать свою кнопку «Установить приложение», вызывать `prompt()` только по нажатию.
- iOS/iPadOS Safari: инструкция «Поделиться → На экран „Домой“ → Добавить» в обычном диалоге (`components/ui/dialog.tsx`, кнопки в `DialogActions`).
- Не показывать, если уже запущено как приложение (`display-mode: standalone` или `navigator.standalone`) или браузер установку не поддерживает.
- Сама по себе подсказка всплывает не раньше второго визита вошедшего пользователя, не во время обучающего тура и онбординга; «Не сейчас» запоминается в localStorage на 30 дней. Кнопка в профиле остаётся всегда, когда установка возможна.

### 8.6 Мобильные мелочи в standalone

Файлы: `shell.css`, `navigator.css`, `screens.css`, `dialog.css`, `PublicFrame` и его стили.

- `env(safe-area-inset-*)` сверху и по бокам у шапок, нижней панели, круглого «+», тостов, плашек и листов, включая альбомную ориентацию.
- `overscroll-behavior` так, чтобы лист и диалог не прокручивали страницу под собой; системное «назад» на Android не ломает приложение.
- В standalone есть путь назад со страниц `/privacy`, `/consent`, «Откуда это число».
- Отчёт для банка печатается через iframe (`live/BankReport.tsx`): проверь в установленном окне, не переписывай без нужды, о проблеме напиши.
- Плашки (офлайн, обновление, установка, согласие) не перекрывают друг друга и нижнюю панель.

Готово, когда: на 320×568, 390×844 и в альбомной ориентации нет горизонтальной прокрутки и перекрытий, вид на десктопе не изменился.

## 9. Чего не делать

Не кэшировать API и данные; не делать офлайн-редактирование, очередь запросов, background sync, push-уведомления; не переносить токен из `sessionStorage`; не менять бэкенд, схему БД и формулы; не ослаблять CSP; не добавлять CSV/XLS; не делать TWA и сторы; не переделывать дизайн; не рефакторить постороннее.

## 10. Сборка, тесты, проверка

```bash
cd frontend && bun install --frozen-lockfile && bun run test && bun run build
```

Vitest + jsdom, тесты `src/**/*.test.ts(x)`. Всё должно быть зелёным. Чистую логику SW (какой запрос кэшировать, какой файл принять) вынеси так, чтобы её можно было тестировать, и покрой тестом «`/api` и чужой origin не кэшируются».

Проверка в браузере на своих портах (8000, 8080, 5173, 5174 заняты):

1. Backend на scratch-БД: `DATABASE_URL=sqlite:///<scratch>/dev.db SEED_DEMO=0 JWT_SECRET=<32+ случайных символа>`, порт 8011; `python -m app.dev_user`; затем `uvicorn app.main:app --port 8011`. `backend/.venv` может быть сломан — сделай venv в scratch из `requirements-dev.txt`.
2. Frontend: `VITE_API_MODE=real VITE_API_URL=/api/v1 NITRO_PRESET=node-server bun run build`, запуск `PORT=5181 node .output/server/index.mjs`.
3. Перед ними временный прокси на Node в scratch-папке (порт 5190): `/api/*` и `/healthz` → 8011, остальное → 5181. Так всё на одном origin, как за Caddy. Открывай `http://localhost:5190`.
4. Синтетическую выписку сгенерируй из `backend/tests/kaspi_fixture.py` (`build_pdf()`; нужен шрифт DejaVuSans, путь в `FIXTURE_FONT`).
5. Повтори сборку с `VITE_APP_ENV=production` и убедись, что она проходит и демо не появляется.

DevTools: Application (Manifest, Service Workers, Cache Storage, IndexedDB), Network → Offline, Console (CSP). Категории PWA в современном Lighthouse нет, на неё не ссылайся; Lighthouse можно запустить только чтобы убедиться, что Performance и Best Practices не просели по сравнению с `dev`.

## 11. Отчёт

По-русски, коротко и просто: что сделано по пунктам 8.1–8.6, что проверено и как, что проверить не удалось (настоящий iPhone/Android), хеш коммита в локальной `dev`, и открытый вопрос про повторный вход в установленном приложении из-за `sessionStorage`. Напомни, что без push в `main` на сайте ничего не появится.
