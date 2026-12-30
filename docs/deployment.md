# Развёртывание на VPS (Debian 13)

Один сервер: Caddy (HTTPS от Let's Encrypt) → фронтенд (SSR) и FastAPI → PostgreSQL, всё в Docker Compose. Workflow [CI/CD](../.github/workflows/ci-cd.yml) после пуша или merge в `main` прогоняет тесты (параллельно), публикует образы в GHCR с тегом SHA и по SSH обновляет сервер. На сервере ничего не собирается.

Ниже `SERVER_IP` — адрес вашего VPS. Секреты вводите только на сервере и в GitHub.

## 0. DNS

Создайте A-запись домена на `SERVER_IP`. AAAA-запись не создавайте, если на сервере не настроен IPv6. Проверка с Mac: `dig +short ваш-домен`. Без DNS сертификат не выпустится и первый деплой не пройдёт проверку.

## 1. Первый вход на сервер

Не закрывайте эту сессию, пока не проверите вход под новыми пользователями из второго окна. Если у провайдера есть веб-консоль, это запасной вход.

На Mac, если своего ключа ещё нет, создайте его и посмотрите публичную часть:

```bash
ssh-keygen -t ed25519
cat ~/.ssh/id_ed25519.pub
```

Войдите: `ssh root@SERVER_IP`. Дальше команды на сервере.

Обновление и пакеты:

```bash
apt update && apt full-upgrade -y
apt install -y sudo ufw unattended-upgrades ca-certificates curl
dpkg-reconfigure -plow unattended-upgrades
```

Ваш административный пользователь (замените `admin`, если хотите другое имя). `adduser` спросит пароль, он нужен для `sudo`:

```bash
adduser admin
usermod -aG sudo admin
install -d -m 700 -o admin -g admin /home/admin/.ssh
nano /home/admin/.ssh/authorized_keys   # вставьте строку из ~/.ssh/id_ed25519.pub с Mac
chown admin:admin /home/admin/.ssh/authorized_keys && chmod 600 /home/admin/.ssh/authorized_keys
```

Swap 2 ГБ (памяти на сервере 2 ГБ, разбор большой выписки берёт до 1 ГБ):

```bash
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
echo 'vm.swappiness=10' > /etc/sysctl.d/99-swap.conf && sysctl --system
```

Если `swapon --show` до этого уже показывал swap, шаг пропустите.

Firewall. Порты, опубликованные Docker, идут мимо ufw; наружу опубликованы только 80 и 443 (PostgreSQL не опубликован):

```bash
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw enable
```

Docker из официального репозитория ([инструкция Docker](https://docs.docker.com/engine/install/debian/)):

```bash
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
cat > /etc/apt/sources.list.d/docker.sources <<EOF_APT
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF_APT
apt update
apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
```

Автозапуск после перезагрузки обеспечивают включённая служба Docker и `restart: unless-stopped` у контейнеров.

## 2. Пользователь deploy и его ключ

Ключ для GitHub Actions отдельный, ваш личный не используется. Пользователь в группе `docker` фактически имеет права root на сервере, поэтому приватный ключ храните только в GitHub Secrets.

На Mac (без парольной фразы):

```bash
ssh-keygen -t ed25519 -N "" -C aitu-deploy -f ~/.ssh/aitu_deploy
cat ~/.ssh/aitu_deploy.pub
```

На сервере (под root):

```bash
adduser --disabled-password --gecos "" deploy
usermod -aG docker deploy
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
nano /home/deploy/.ssh/authorized_keys   # вставьте строку из aitu_deploy.pub
chown deploy:deploy /home/deploy/.ssh/authorized_keys && chmod 600 /home/deploy/.ssh/authorized_keys
```

Проверьте из второго окна на Mac, что оба входа работают:

```bash
ssh admin@SERVER_IP 'sudo -v && echo ok'
```

Если `sudo` пожалуется на отсутствие терминала, войдите обычным `ssh admin@SERVER_IP` и выполните `sudo -v`.

```bash
ssh -i ~/.ssh/aitu_deploy deploy@SERVER_IP docker ps
```

## 3. Отключить root и пароли по SSH

Только после успешной проверки. Имя файла начинается с `00-`, потому что SSH берёт первое встреченное значение, а провайдер мог положить свой файл с разрешёнными паролями.

```bash
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/00-hardening.conf
sshd -t && systemctl reload ssh
sshd -T | grep -Ei '^(permitrootlogin|passwordauthentication|kbdinteractive)'
```

Все три должны быть `no`.

## 4. Настройки приложения на сервере

Под `deploy` (`ssh -i ~/.ssh/aitu_deploy deploy@SERVER_IP`), заменив домен:

```bash
umask 077
mkdir -p ~/aitu-diploma
cat > ~/aitu-diploma/.env <<EOF_ENV
PUBLIC_HOST=diploma.example.com
JWT_SECRET=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 32)
EOF_ENV
```

Туда же можно добавить публичный ключ бэкапов `BACKUP_AGE_RECIPIENT` (см. «Бэкапы»). Без него бэкапы пишутся незашифрованными (`*.dump`), как раньше.

`CORS_ORIGINS` (`https://PUBLIC_HOST`), `APP_ENV=production` и `TRUSTED_PROXY=1` задаёт `docker-compose.prod.yml`, а `VITE_APP_ENV=production` — сборка образа в workflow. Пароль БД применяется при первом создании тома, потом менять его только внутри PostgreSQL.

## 5. Настройки GitHub

**Settings → Environments → New environment** `production`, разрешите деплой только из `main`. В нём:

| Тип | Имя | Значение |
| --- | --- | --- |
| Variable | `DEPLOY_HOST` | `SERVER_IP` |
| Variable | `DEPLOY_USER` | `deploy` |
| Secret | `DEPLOY_SSH_KEY` | весь файл `~/.ssh/aitu_deploy` (`pbcopy < ~/.ssh/aitu_deploy`) |
| Secret | `DEPLOY_KNOWN_HOSTS` | вывод команды ниже |

```bash
ssh-keyscan -t ed25519 SERVER_IP
```

Сверьте отпечаток: `ssh-keyscan -t ed25519 SERVER_IP | ssh-keygen -lf -` на Mac и `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` на сервере должны совпасть.

Затем **Settings → Secrets and variables → Actions → Variables** → переменная репозитория `DEPLOY_ENABLED=true`.

## 6. Первый деплой

Смержите изменения в `main`. Деплой сам входит в GHCR временным токеном workflow, отдельный токен на сервере не нужен.

Первый администратор (пароль спросит в терминале, см. [first-admin.md](first-admin.md)):

```bash
cd ~/aitu-diploma
docker compose -p aitu-diploma exec backend python -m app.make_admin you@example.com
```

## Схема БД (миграции)

Отдельного шага нет: бэкенд при старте создаёт недостающие таблицы и колонки. Поэтому изменения схемы должны быть только добавляющими. Перед каждым обновлением деплой делает дамп `diploma-<дата>-before-<sha>.dump.age`.

## Бэкапы

Сервис `backup` раз в сутки (дата по UTC) и перед каждым деплоем пишет дамп в `/var/backups/aitu-diploma` и хранит 14 дней (`BACKUP_KEEP_DAYS`, `BACKUP_DIR` в `.env`). Дамп сразу шифруется [age](https://github.com/FiloSottile/age): открытый текст на диск не попадает. На сервере лежит только публичный ключ, расшифровать дампы там нечем. Каталог получает права 750 (root и группа бэкенда, чтобы страница состояния видела дату), файлы 600.

### Ключ (один раз, на Mac, ДО выкатки)

```bash
brew install age
```

```bash
umask 077 && age-keygen -o ~/aitu-backup.key
```

Команда напечатает `Public key: age1...`. Содержимое `~/aitu-backup.key` (приватный ключ) сохраните в менеджере паролей. На сервер, в репозиторий и в чаты его не копируйте. **Без него дампы не восстановить.**

Публичный ключ впишите на сервере (`ssh -i ~/.ssh/aitu_deploy deploy@SERVER_IP`):

```bash
nano ~/aitu-diploma/.env   # строка BACKUP_AGE_RECIPIENT=age1...
```

### Проверка на сервере

```bash
docker exec aitu-diploma-backup-1 ls -l /backups
```

```bash
docker logs --tail 5 aitu-diploma-backup-1
```

### Копия вне сервера (на Mac)

Скрипт забирает новые зашифрованные дампы в `~/Backups/aitu-diploma` и хранит их 60 дней (`BACKUP_LOCAL_KEEP_DAYS`). Если дампа за сегодня или вчера нет, он завершается с ошибкой и ничего не удаляет. Из корня репозитория:

```bash
BACKUP_HOST=deploy@SERVER_IP deploy/pull-backups.sh
```

Чтобы копия делалась сама каждый день в 12:00 (пропущенный из-за сна запуск выполнится после пробуждения), скопируйте скрипт из `Documents` (туда фоновым задачам macOS доступ не даёт) и создайте задание, заменив `SERVER_IP`:

```bash
mkdir -p ~/.local/bin ~/Library/LaunchAgents && install -m 700 deploy/pull-backups.sh ~/.local/bin/aitu-pull-backups
```

```bash
cat > ~/Library/LaunchAgents/kz.aitu.backups.plist <<EOF_PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>kz.aitu.backups</string>
  <key>ProgramArguments</key><array><string>$HOME/.local/bin/aitu-pull-backups</string></array>
  <key>EnvironmentVariables</key><dict><key>BACKUP_HOST</key><string>deploy@SERVER_IP</string></dict>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>12</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/aitu-backups.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/aitu-backups.log</string>
</dict></plist>
EOF_PLIST
```

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/kz.aitu.backups.plist
```

### Проверка восстановления (на Mac, нужен Docker)

Делайте после первой выкатки и дальше раз в месяц. Скрипт восстанавливает дамп во временный контейнер без сети (данные только в памяти), печатает число строк по таблицам и удаляет контейнер. Боевую базу он не трогает.

```bash
deploy/restore-check.sh ~/Backups/aitu-diploma/ИМЯ.dump.age ~/aitu-backup.key
```

Сравните с боевой базой (небольшая разница возможна: записи, появившиеся после дампа):

```bash
ssh -i ~/.ssh/aitu_deploy deploy@SERVER_IP 'docker exec -i aitu-diploma-db-1 psql -X -At -F " " -U diploma -d diploma' < deploy/row-counts.sql
```

### Старые незашифрованные дампы

Сами удалятся через 14 дней. Чтобы не ждать, после успешной проверки восстановления зашифруйте их (на сервере под `deploy`):

```bash
docker exec aitu-diploma-backup-1 sh /backup.sh encrypt-old
```

### Восстановление боевой базы (заменяет текущие данные)

Расшифровка идёт на Mac, на сервер по SSH уходит поток, приватный ключ туда не попадает:

```bash
ssh -i ~/.ssh/aitu_deploy deploy@SERVER_IP 'docker stop aitu-diploma-backend-1'
```

```bash
age -d -i ~/aitu-backup.key ~/Backups/aitu-diploma/ИМЯ.dump.age | ssh -i ~/.ssh/aitu_deploy deploy@SERVER_IP 'docker exec -i aitu-diploma-db-1 pg_restore --clean --if-exists --no-owner --exit-on-error -U diploma --dbname=diploma'
```

```bash
ssh -i ~/.ssh/aitu_deploy deploy@SERVER_IP 'docker start aitu-diploma-backend-1'
```

## Сбор ошибок и мониторинг

**Ошибки.** Бэкенд отправляет их в Sentry, только если в `~/aitu-diploma/.env` есть `SENTRY_DSN`. Ошибки страницы браузер присылает на `/api/v1/client-errors`, а бэкенд передаёт дальше, поэтому DSN один и в сборку фронтенда не попадает.

1. Зарегистрируйтесь на [sentry.io](https://sentry.io/signup/), регион данных **European Union** (потом не меняется), тариф Developer (бесплатный).
2. Создайте проект: платформа **FastAPI**, имя `navigator`. Код из мастера настройки добавлять не нужно. Скопируйте DSN (Settings → Projects → navigator → Client Keys).
3. В настройках организации, Security & Privacy: включите Data Scrubber и Prevent Storing of IP Addresses.
4. На сервере под `deploy` впишите DSN и перезапустите бэкенд (деплоем или командой `up -d backend` из раздела «Откат»):

```bash
nano ~/aitu-diploma/.env   # добавьте строку SENTRY_DSN=...
```

Что уходит: тип ошибки, файлы, функции и строки трейсбека, адрес запроса без номеров, метод, номер запроса, числовой id пользователя, версия приложения. Тексты ошибок, тела запросов, заголовки и локальные переменные не уходят (`backend/app/core/monitoring.py`).

Строку из отчёта об ошибке с тем же `request_id` можно найти в логах сервера.

**Доступность.** Снаружи проверяется `https://ваш-домен/healthz`: он отвечает 503, если не отвечает база. В Sentry: Alerts → Create → Uptime Monitor, этот адрес, уведомление на почту (в бесплатном тарифе один монитор).

## fail2ban и LLMNR

Под `admin`. fail2ban на 10 минут блокирует адрес после 5 неудачных входов по SSH. Вместо `ВАШ_IP` впишите свой внешний адрес (`curl -4 ifconfig.me` на Mac) или уберите его, если он часто меняется.

```bash
sudo apt install -y fail2ban python3-systemd
```

```bash
printf '[sshd]\nenabled = true\nbackend = systemd\nignoreip = 127.0.0.1/8 ::1 ВАШ_IP\nmaxretry = 5\nfindtime = 10m\nbantime = 10m\n' | sudo tee /etc/fail2ban/jail.local
```

```bash
sudo systemctl enable fail2ban && sudo systemctl restart fail2ban && sudo fail2ban-client status sshd
```

Снять блокировку: `sudo fail2ban-client set sshd unbanip АДРЕС` (из веб-консоли провайдера или с другой сети).

LLMNR (порт 5355) серверу не нужен:

```bash
sudo mkdir -p /etc/systemd/resolved.conf.d && printf '[Resolve]\nLLMNR=no\n' | sudo tee /etc/systemd/resolved.conf.d/no-llmnr.conf && sudo systemctl restart systemd-resolved
```

## Stage (копия с реальными данными на поддомене)

Тот же сервер, отдельный Compose-проект `aitu-diploma-stage`: своя PostgreSQL, свои volume, свой `JWT_SECRET`, своя папка `~/aitu-diploma-stage`. Наружу stage портов не открывает: основной Caddy выпускает сертификат для `STAGE_HOST` и передаёт запросы шлюзу stage по сети `aitu-edge`. Кроме двух шлюзов, в этой сети никого нет, базы и бэкенды двух проектов друг друга не видят.

- Образы собираются из `dev` (тег `stage-<sha>`, без Google Analytics), прод по-прежнему из `main`.
- Весь поддомен закрыт паролем (basic auth в `deploy/stage/Caddyfile`), `X-Robots-Tag: noindex`, `robots.txt` всё запрещает.
- Режим как у прода (`APP_ENV=production`): нет демо и dev-пользователя, cookie `__Host-session` своя у поддомена. Sentry выключен, писем и внешних уведомлений приложение не шлёт.
- Данные: копия базы прода по кнопке (`deploy/stage-refresh.sh`). Пароли копируются, входите тем же e-mail и паролем. Сессии stage после копии сбрасываются.
- Память: stage добавляет ещё один бэкенд, фронтенд и PostgreSQL (около 0,5–0,7 ГБ). На сервере 2 ГБ нужен swap из раздела 1.

### 1. DNS

A-запись: имя `stage` (то есть `stage.ваш-домен`), значение `SERVER_IP` (тот же адрес, что у основного домена). AAAA не создавайте. Если DNS в Cloudflare, облако включайте только по разделу «Cloudflare» ниже (после него stage идёт через прокси, как и остальное). Проверка: `dig +short stage.ваш-домен`.

### 2. Настройки stage на сервере

Хэш пароля для basic auth (на Mac, нужен Docker; пароль придумайте и сохраните в менеджере паролей):

```bash
docker run --rm -it caddy:2-alpine caddy hash-password
```

Под `deploy`, заменив домен, имя и хэш. Кавычки вокруг хэша одинарные: в нём есть `$`.

```bash
umask 077
mkdir -p ~/aitu-diploma-stage
cat > ~/aitu-diploma-stage/.env <<EOF_ENV
STAGE_HOST=stage.diploma.example.com
JWT_SECRET=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 32)
STAGE_BASIC_USER=daniyar
EOF_ENV
echo "STAGE_BASIC_HASH='ВСТАВЬТЕ_ХЭШ'" >> ~/aitu-diploma-stage/.env
```

И включите поддомен в основном шлюзе (одна строка в `.env` прода, применится при следующем деплое прода):

```bash
echo 'STAGE_HOST=stage.diploma.example.com' >> ~/aitu-diploma/.env
```

### 3. Настройки GitHub

**Settings → Environments → New environment** `stage`, деплой только из `dev`. В нём те же `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, что у `production` (секреты окружений друг другу не видны). Затем переменная репозитория `STAGE_DEPLOY_ENABLED=true`.

Сейчас CI запускается только на PR в `main` и на пуш в `main` (экономия минут Actions), поэтому для выкатки stage добавьте `dev` в `on.push.branches` в `.github/workflows/ci-cd.yml`.

### 4. Порядок первого запуска

1. Деплой прода с этим изменением: он создаёт сеть `aitu-edge` и подключает к ней основной шлюз с блоком `STAGE_HOST`.
2. Пуш в `dev`: CI прогоняет тесты, публикует образы `stage-<sha>` и поднимает stage. Деплой проверяет, что без пароля stage отвечает 401.
3. Данные: **Actions → Refresh stage data → Run workflow**. То же с сервера:

```bash
bash ~/aitu-diploma-stage/current/deploy/stage-refresh.sh
```

Скрипт только читает прод (`pg_dump` в поток, на диск ничего не пишется), останавливает бэкенд stage, заменяет базу stage в одной транзакции и запускает бэкенд снова. Колонки, которых в проде ещё нет, бэкенд stage добавит сам при старте.

### Выключить stage

Под `deploy`:

```bash
cd ~/aitu-diploma-stage && IMAGE_REPOSITORY=unused IMAGE_TAG=unused docker compose -p aitu-diploma-stage --env-file .env -f current/docker-compose.yml -f current/docker-compose.stage.yml down -v
```

`-v` удаляет и копию данных. Затем уберите `STAGE_HOST` из `~/aitu-diploma/.env` и переменную `STAGE_DEPLOY_ENABLED` в GitHub.

## Cloudflare (бесплатный тариф, прокси)

Схема: браузер → Cloudflare → Caddy (`gateway`) → сервисы. Один Caddy обслуживает основной сайт (`nav.abikenov.com`), stage и второй сервис (`pm.abikenov.com`, `deploy/caddy-sites/pm.caddy`, контейнер входит в сеть `aitu-edge` с алиасом `pm-service`). Сервисы разделены поддоменами, не путями: у каждого свои cookie `__Host-session`, `sw.js` и пути `/assets`.

Что делает репозиторий: `Caddyfile` доверяет только диапазонам Cloudflare (`trusted_proxies`) и берёт адрес человека из `CF-Connecting-IP`; в бэкенд и в stage уходит `X-Forwarded-For` с этим адресом, иначе лимиты входа и регистрации сольются в один счётчик на адрес Cloudflare. Диапазоны проверяйте раз в полгода: https://www.cloudflare.com/ips-v4 и /ips-v6.

Настройки в Cloudflare: SSL/TLS Full (strict), Always Use HTTPS, минимум TLS 1.2. Cache Rules: правило «Bypass» для `/api/*`, `/healthz`, `/sw.js`, `/manifest.webmanifest`; HTML никогда не кэшируется (в CSP nonce на каждый запрос), `Cache Everything` не включать. Статика `/assets/*` кэшируется по умолчанию. Rocket Loader и подобные «ускорители» выключены.

Порядок включения (каждый шаг можно откатить серым облаком):

1. Деплой этого изменения (Caddy доверяет Cloudflare, пока трафик идёт напрямую, заголовок `CF-Connecting-IP` игнорируется).
2. Для второго сервиса: на сервере в `~/aitu-diploma/.env` строки `PM_HOST=pm.abikenov.com` (и `PM_UPSTREAM`, если алиас или порт другие), его compose-проект подключается к внешней сети `aitu-edge` с алиасом `pm-service`; деплой прода применяет `PM_HOST`.
3. В Cloudflare включить оранжевое облако у `nav` и `pm` (режим Full strict принимает текущий сертификат Let's Encrypt). Проверка: в ответе есть `cf-ray`, вход работает, в логе `app.events` у `login` не адреса `104.*`, `172.64.*`.
4. Ограничить 80 и 443 диапазонами Cloudflare. `ufw` порты Docker не фильтрует, поэтому правила идут в цепочку `DOCKER-USER`. Скрипт `/usr/local/sbin/cf-only.sh` скачивает список с cloudflare.com/ips-v4, кладёт его в цепочку `CF-ONLY` и подключает к `DOCKER-USER` для интерфейса `eth0`, портов 80 и 443; запускайте его при загрузке (юнит `After=docker.service`) и раз в неделю по таймеру. SSH правила не затрагивают. Откат: `sudo iptables -D DOCKER-USER -i eth0 -p tcp -m multiport --dports 80,443 -j CF-ONLY`.
5. По желанию позже: сертификат Cloudflare Origin CA вместо Let's Encrypt (`tls /etc/caddy/certs/origin.pem /etc/caddy/certs/origin.key`, каталог монтируется только на сервере). Переключать после шага 3, когда трафик уже идёт через прокси.

Что видит Cloudflare: он завершает TLS пользователя, то есть видит трафик расшифрованным (заголовки, cookie сессии, тела запросов, в том числе загружаемые выписки). Это принятый компромисс; в логах приложения нет тел запросов и токенов, дампы базы шифруются age.

## Откат версии приложения

В `~/aitu-diploma/releases` лежат конфигурации версий. Локальные образы хранятся 30 дней; более старые придётся скачать заново (`docker login ghcr.io` с токеном `read:packages`, если пакеты приватные).

```bash
cd ~/aitu-diploma
release='releases/<sha>-<run-id>-<run-attempt>'
export IMAGE_REPOSITORY=ghcr.io/daniyarabikenov/aitu-diploma
export IMAGE_TAG='<sha>'
docker compose -p aitu-diploma --env-file .env \
  -f "$release/docker-compose.yml" -f "$release/docker-compose.prod.yml" \
  `# при SCALE_ENABLED=true ещё: -f "$release/docker-compose.scale.yml"` \
  up --no-build --pull missing --wait --wait-timeout 120
```

## После переезда

В Render бэкенд всё ещё выкатывается из `main` по `render.yaml`. Когда новый адрес заработает, отключите автодеплой или удалите сервисы в Render и Vercel.

## Google Analytics 4

Счётчик включается только если в GitHub → Settings → Secrets and variables → Actions → Variables есть `GA_MEASUREMENT_ID` (`G-XXXXXXXXXX`): он попадает в образ фронтенда при сборке. Без него ничего от Google Analytics не загружается. Переменную добавляют до выкатки, потому что политика конфиденциальности уже описывает счётчик.

В самом ресурсе Google Analytics (это обещано в политике):

- Data retention: 2 месяца, «Reset user data on new activity» выключить;
- веб-поток → Enhanced measurement: выключить целиком (иначе GA сам читает адреса и клики);
- Google signals, user-provided data и связь с Google Ads не включать.

Отправляются `sign_up`, `onboarding_finish`, `tour_close`, `statement_import` и `page_view` с выдуманными адресами `/s/<экран>` (`frontend/src/lib/analytics.ts`). Чтобы видеть параметры в отчётах, заведите custom definitions: `bank`, `stage`, `result`, `how`, `duration_ms`.

## Метки ссылок: откуда пришёл человек

В каждый пост ставьте ссылку со своей меткой: `https://baiyz.kz/?src=instagram`, `https://baiyz.kz/?lang=kk&src=chat1`, для бота `https://t.me/<бот>?start=tiktok`. Метка: до 32 латинских строчных букв, цифр, `-` и `_`; для бота нельзя начинать её с `link_`. `utm_source` тоже читается.

Метка первой ссылки 30 дней хранится в браузере и при регистрации попадает в `users.came_from`. Сводка: /admin → «Обзор», «Откуда пришли, за 30 дней». Тех, кто зашёл и не зарегистрировался, она не считает.

## Почта (SMTP)

Письма не уходят, пока не выполнены три условия: в `.env` сервера есть данные почты, бэкенд их видит (после `up -d backend`) и администратор включил отправку в /admin → «Почта». Пока хоть одного нет, письма записываются в очередь как «пропущенные» и никому не отправляются. На stage данные почты не передаются, поэтому он ничего не шлёт.

```bash
# ~/aitu-diploma/.env (значения даёт почтовый сервис; пароль только здесь)
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_SECURITY=starttls   # или ssl (порт 465); none только вне продакшена
SMTP_USER=...
SMTP_PASSWORD=...
SMTP_FROM=noreply@ваш-домен
SMTP_FROM_NAME=Financial Life Navigator
```

Проверка перед включением (письмо уходит сразу, переключатель не нужен):

```bash
docker compose -f docker-compose.prod.yml exec backend python -m app.mail_cli status
docker compose -f docker-compose.prod.yml exec backend python -m app.mail_cli test you@example.com --lang kk
```

То же есть в /admin → «Почта», там же включается отправка. Очередь уходит в фоне (раз в 20 секунд). Неудачное письмо пробуют ещё трижды (через 1, 5 и 30 минут), потом помечают «не ушло» и пишут в журнал ошибок. Шаблоны (`test`, `welcome`, `password_changed`, `confirm_email`, `password_reset`; ru, en, kk) лежат в `backend/app/services/mail_templates.py`. SPF и DKIM для домена отправителя настраиваются у почтового сервиса, иначе письма уйдут в спам.

### Подтверждение почты и сброс пароля

При регистрации уходит письмо со ссылкой `APP_URL/confirm-email?token=…` (действует сутки, работает один раз); открытие ссылки ставит `users.email_verified_at`. «Забыли пароль?» на странице входа шлёт ссылку `APP_URL/reset-password?token=…` (час, один раз): новый пароль завершает все сессии и тоже подтверждает почту. Обоим нужны `APP_URL` и включённая отправка: без них страницы входа не показывают «Забыли пароль?», а письма не создаются. Токен хранится только хэшем (`email_tokens`), привязан к адресу аккаунта на момент письма. Аккаунты Telegram Mini App со служебной почтой `@telegram.invalid` писем не получают. Вход из Mini App по почте (`POST /auth/telegram/email`, `/auth/telegram/email/verify`): на адрес уходит шестизначный код (10 минут, 5 попыток, один на чат). Верный код доказывает владение ящиком: есть аккаунт с этим адресом, к нему подключается Telegram, нет, создаётся новый с подтверждённой почтой. Если почта аккаунта не была подтверждена (при регистрации её мог вписать кто угодно), владелец ящика забирает аккаунт: пароль, ключи доступа и сессии прежнего владельца аннулируются, новый пароль задаётся через «Забыли пароль?». Аккаунту Telegram со служебной почтой в профиле предлагается «Добавить почту» (`/me/email`, `/me/email/verify`); если адрес уже занят другим аккаунтом, человеку предлагается войти в тот аккаунт на сайте и нажать «Привязать Telegram»: бот предложит объединить аккаунты, когда один из них пуст (подробности и план для двух заполненных в `docs/account-merge.md`). Бот и сайт не отвязывают Telegram от аккаунта, у которого нет другого входа. Подтверждённая почта нужна как условие любой будущей склейки аккаунтов (вход через Google, привязка Telegram): непроверенный адрес ни с чем не связывается.

### Вход через Google

Включается, когда в `.env` заданы `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` и `APP_URL` (после `up -d backend`); пока их нет, кнопки нет, а `/auth/oauth/google/*` отвечает 404. Настройка в Google Cloud Console: проект → APIs & Services → OAuth consent screen (External, название, почта поддержки, домен сайта, scope `openid`, `email`, `profile`; статус «In production», иначе войдут только тестовые пользователи) → Credentials → Create credentials → OAuth client ID → Web application. Authorized redirect URI: `https://ваш-домен/api/v1/auth/oauth/google/callback` (точно, без слеша на конце). Client ID и Client secret кладутся в `.env`.

Как устроено: поток с кодом и PKCE; `state` лежит ещё и в куке браузера, который начал вход; сервер сам меняет код на ID-токен и проверяет подпись (ключи Google), издателя, аудиторию, срок и nonce. Используется только адрес, который Google называет подтверждённым, а человек опознаётся по `sub`, не по адресу. Есть аккаунт с этой почтой: Google подключается к нему; если почта аккаунта не была подтверждена, он переходит владельцу ящика (пароль, ключи доступа и сессии прежнего владельца аннулируются). Нет аккаунта: человек даёт согласие на странице `/oauth-consent`, и аккаунт создаётся с подтверждённой почтой. Из профиля («Безопасность») Google подключается и отключается; последний способ войти отключить нельзя. Cloudflare: `/api/*` уже в Bypass, отдельных правил не нужно.

Коннектор Claude (вход по OAuth, ADR-0013): `/.well-known/oauth-protected-resource*` и `/.well-known/oauth-authorization-server` отдаёт бэкенд (они уже в `@api` у Caddyfile). Если Cloudflare что-то фильтрует (Bot Fight, challenge), добавьте эти два пути в Bypass так же, как `/api/*`: клиент Claude не умеет проходить проверку браузера. Нужен заданный `APP_URL`: адреса в этих документах строятся из него.

## Логи бэкенда

В production каждая строка — JSON (`LOG_FORMAT=json`, локально текст). Уровень — `LOG_LEVEL` (по умолчанию INFO). Поля: `ts`, `level`, `logger`, `msg`, `request_id`, `user_id` и числовые поля события. Суммы, описания, email, IP, тела запросов и токены не пишутся.

- `app.access` — одна строка на запрос (маршрут без id, статус, мс, мс в БД, число запросов). Выключить: `ACCESS_LOG=0`.
- `app.events` — события: `login`, `login_failed`, `rate_limited`, `audit` и `staff_audit` (действия пользователей и персонала; само действие — в поле `reason`), `import_done` и `import_failed` (банк, число операций, пропущено, повторов, время; без содержимого), `job_*` (курсы, цены, напоминания).
- `app.slow` — запрос медленнее `SLOW_REQUEST_MS`.

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f --tail 200 backend | jq -R 'fromjson? // .'
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs backend | jq -R 'fromjson? | select(.request_id=="<id>")'
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs backend | jq -R 'fromjson? | select(.logger=="app.events")'
```

Ротация Docker: 5 файлов по 20 МБ на сервис. Старше этого логи исчезают; ошибки хранятся в БД (вкладка «Ошибки» в /admin), действия — в журнале аудита.

## Журнал ошибок для администратора

Каждая ошибка сервера (5xx) и отказ запроса (400, 403, 409, 413, 422) пишется в таблицу `error_log`: тип, стек вызовов, адрес (с номерами и без), параметры адреса, числовой id пользователя, версия, контекст. Человеку приходит короткий текст и код ошибки. Администратору в том же ответе приходит `debug` (тип, сообщение, стек), а в /admin → «Ошибки» есть список с фильтрами и сводка по частоте. Ошибки страницы из браузера попадают туда же. Не пишутся: тела запросов, заголовки, cookie, локальные переменные, пароли, токены, номера карт и ИИН; у ошибок импорта выписок остаются только места в коде, без текста. Хранится `errors.keep_days` дней (по умолчанию 30, меняется в /admin → «Системные переменные»).

## Напоминания (web push)

Напоминания недельного челленджа включаются ключом `VAPID_PRIVATE_KEY` в `.env` сервера. Новый ключ печатает
`docker compose exec backend python -m app.services.push`. Без ключа челлендж работает, напоминаний нет. Ключ не
меняют без нужды: после замены браузеры подписываются заново. В push не передаются данные, только сигнал показать
напоминание. На iPhone нужны iOS 16.4+ и приложение, добавленное на экран «Домой».

## Telegram-бот

Бот принимает выписки (PDF «Поделиться» → бот), спрашивает кнопками, в какой счёт добавить, и отвечает на `/limit`. Решения и угрозы: [ADR-0012](adr/0012-telegram-bot.md). Без токена бота нет, кнопки в профиле скрыты.

1. В @BotFather: `/newbot`, имя и username. Токен в `.env` сервера: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME` (без @), `TELEGRAM_WEBHOOK_SECRET` (`openssl rand -hex 24`: 16 и больше символов, буквы, цифры, `_`, `-`). Токен не вставлять в чаты, тикеты и git; при утечке: `/revoke` в @BotFather и новый токен.
2. Деплой. Бэкенд не стартует, если токен задан без username и секрета.
3. Webhook (на сервере, из `~/aitu-diploma`; бэкенд должен быть пересоздан после правки `.env`, то есть выкачена версия с ботом):
   ```
   cd ~/aitu-diploma
   tg() { IMAGE_REPOSITORY=unused IMAGE_TAG=unused docker compose -p aitu-diploma --env-file .env \
     -f current/docker-compose.yml -f current/docker-compose.prod.yml exec -T backend python -m app.telegram_cli "$@"; }
   tg set-webhook https://<ваш-домен>
   ```
   Проверка: `tg info` (поле `last_error_message` пустое). Telegram шлёт на `POST /api/v1/telegram/webhook`, только порт 443; секрет приходит в заголовке `X-Telegram-Bot-Api-Secret-Token`, без него ответ 403.
4. Cloudflare: правило, которое пропускает путь `/api/v1/telegram/webhook` мимо Managed Challenge, Bot Fight и ограничения частоты (все запросы идут с адресов Telegram, лимит по IP их заблокирует). Лимиты по чату есть в самом приложении.
5. Проверка: в профиле «Привязать Telegram», Start в боте, «Да, подключить», отправить PDF, нажать кнопку счёта.

Сводки и напоминания шлёт фоновый цикл в одном (лидер) воркере раз в 10 минут, пока задан токен. Человек включает и выключает темы в профиле; чат, заблокировавший бота, отвязывается сам. Рассылки по всем подряд нет.

Выписка ждёт ответа в таблице `telegram_pending` не дольше 30 минут и удаляется при ответе, отмене или по сроку. Отвязка: в профиле или `/stop` в боте; удаление данных стирает привязку и ожидающие файлы.


## Telegram Mini App
Нужен настроенный бот (раздел выше). По умолчанию выключено.
1. В окружении бэкенда `TELEGRAM_MINIAPP_ENABLED=1`, перезапуск.
2. В BotFather: `/mybots` → бот → Bot Settings → Menu Button → адрес `https://<сайт>/tg`. Для прямой ссылки `t.me/<бот>/app` создать Mini App (`/newapp`) с тем же адресом.
3. Проверка: открыть бота в Telegram на телефоне и в Telegram Web, нажать кнопку меню. Первый запуск: согласие и «Начать»; у привязанного бота человека вход без вопросов.
4. Заголовки: у `/tg` `frame-ancestors` разрешает Telegram, у остальных страниц DENY (`curl -I https://<сайт>/tg` и `/login`). Cloudflare не должен добавлять свой `X-Frame-Options`.
5. Один бот имеет один адрес меню: отдельная проверка на stage идёт через тестовый бот (свой токен и webhook).

## Смена домена (nav.abikenov.com → baiyz.kz)

Адрес сайта задаёт `PUBLIC_HOST` в `.env` сервера: из него берутся Caddy, `CORS_ORIGINS`, `APP_URL` (ссылки в письмах, redirect Google, MCP OAuth, RP ID passkey). Порядок, при котором ничего не падает:

1. DNS: A-записи нового домена на сервер, в Cloudflare «DNS only» (оранжевое облако только после шага 3).
2. Выкатить версию с `ALIAS_HOSTS`. В `.env` добавить `ALIAS_HOSTS=baiyz.kz`, `PUBLIC_HOST` пока старый, `up -d gateway`. Caddy выпустит сертификат на новое имя; проверить `https://baiyz.kz/healthz` и `/navigator`. Приложение на новом имени уже работает, но ссылки в письмах ещё старые.
3. В Google Cloud Console добавить redirect URI `https://baiyz.kz/api/v1/auth/oauth/google/callback` и origin `https://baiyz.kz`, старые не удалять.
4. Переключение: в `.env` поменять `PUBLIC_HOST=baiyz.kz`, убрать `ALIAS_HOSTS`, поставить `LEGACY_HOST=nav.abikenov.com`, `up -d backend gateway`. Старый адрес теперь отвечает редиректом 301 на новый с тем же путём. Вместе с `ALIAS_HOSTS` `LEGACY_HOST` держать нельзя: Caddy откажется стартовать («ambiguous site definition»).
5. Сразу после шага 4: в BotFather адрес меню и Mini App `https://baiyz.kz/tg`; `tg set-webhook https://baiyz.kz` и `tg info` (раздел «Telegram-бот»); правило Cloudflare для `/api/v1/telegram/webhook` на новой зоне; если в `.env` заданы `PASSKEY_RP_ID` и `PASSKEY_ORIGINS`, заменить.
6. Последствия, о которых надо предупредить: все входят заново (cookie привязана к хосту), ключи passkey со старого домена не работают (заходят паролем и добавляют ключ заново), push-подписки и подключённые ИИ-клиенты (`claude mcp add ...`) оформляются заново.
7. `SMTP_FROM` с адресом на новом домене менять только после замены записей SPF/DKIM/DMARC на записи почтового сервиса.

## Ассистент на локальной модели

Без настроек ассистент отвечает готовыми фразами с цифрами из расчётов. Чтобы их пересказывала локальная модель,
на той же машине нужен [Ollama](https://ollama.com) с моделью (`ollama pull qwen3:4b`, около 2,5 ГБ, Apache 2.0) и
переменная `OLLAMA_URL` в `.env` (для запуска без Docker `http://127.0.0.1:11434`, из контейнера адрес хоста).
Модели нужно порядка 4 ГБ свободной памяти. Администратор выключает её переменной `assistant.llm` в /admin.
API внешних провайдеров не используются.

## Несколько воркеров (WEB_CONCURRENCY)

Расчёты (лимит, прогноз, снимок данных) выполняются на Python и занимают одно ядро на процесс. Чтобы тяжёлые запросы шли параллельно, в `.env` на сервере задайте `WEB_CONCURRENCY=N` (по числу ядер VPS, но не больше 3–4) и перезапустите бэкенд (`docker compose ... up -d backend`). По умолчанию 1.

- Память ответов у каждого воркера своя; что устарело, воркеры узнают из таблицы `cache_versions` (счётчик на человека и общий): запись в одном воркере сбрасывает ответы во всех. Лишний запрос на каждое попадание в кэш — цена этого.
- Старт (миграции, справочники) идёт по одному воркеру за раз (advisory-блокировка PostgreSQL), периодические задачи (курсы, цены, напоминания, почта) — только в том воркере, который взял блокировку лидера. Если лидер упал, задачи не идут до перезапуска контейнера.
- Пул соединений у каждого воркера 10 + 20: при 4 воркерах это до 120 соединений, а у PostgreSQL по умолчанию `max_connections=100`. До 3 воркеров безопасно; больше — поднимите `max_connections` или уменьшите пул переменными `DB_POOL_SIZE` и `DB_MAX_OVERFLOW` (по умолчанию 10 и 20).
- Каждый воркер занимает несколько сотен МБ памяти: проверьте `free -h` перед увеличением.

## Масштабирование: реплики, воркер, общий кэш, проверка нагрузки

Один VPS и один процесс работают как раньше, пока сервер не запущен с `docker-compose.scale.yml`. Файл ничего не меняет сам по себе.

Что даёт файл:

- `backend` в нескольких копиях (`BACKEND_REPLICAS`, по умолчанию 2). Caddy из `deploy/scale/Caddyfile` находит копии по DNS-имени, балансирует `least_conn` и пропускает ту, что не отвечает на `/healthz`.
- `worker` (`python -m app.worker`): курсы, цены, напоминания, почта и Telegram идут в нём, а не в веб-процессах (`JOBS_IN_WEB=0`). Очередь почты уже таблица `email_outbox`, отдельный брокер не нужен. Второй воркер (`WORKER_REPLICAS=2`) ждёт и подхватывает задачи за `WORKER_RETRY_SECONDS` (30), если лидер упал, чего у задач внутри веб-процесса не было.
- `redis` как общий кэш ответов (`REDIS_URL`): ответ, собранный одной копией, отдают и другие. Что устарело, по-прежнему решают счётчики `cache_versions` в PostgreSQL, так что Redis можно сбросить в любой момент, ничего не потеряется. Любая ошибка Redis означает промах кэша, а не ошибку запроса.

Запуск на сервере (после слияния в `main`; на сервере сейчас ничего не меняется):

1. В `.env` добавить `REDIS_PASSWORD` (`openssl rand -hex 24`, без спецсимволов: он входит в URL).
2. В настройках репозитория (Settings, Variables) создать `SCALE_ENABLED=true`. Следующий выкат из `main` сам скопирует scale-файлы и поднимет прод с третьим `-f`; если `REDIS_PASSWORD` нет в `.env`, выкат остановится до перезапуска. Вернуться: поменять переменную на `false` (или удалить) и выкатить снова; `up --remove-orphans` уберёт redis и worker. Вручную: та же команда с `-f` на файлы релиза из `~/aitu-diploma/releases/<релиз>/`, и обязательно с теми же файлами, что в CI, иначе следующий выкат пересоздаст сервисы по-другому.

Бюджет соединений с PostgreSQL: `(BACKEND_REPLICAS × WEB_CONCURRENCY × (DB_POOL_SIZE + DB_MAX_OVERFLOW)) + воркеры × 5` должно быть меньше `max_connections` (100) с запасом на бэкап и админа. По умолчанию в scale-файле 2 × 1 × 15 + 5 = 35.

Память: Redis до 128 МБ, каждая копия бэкенда и воркер по несколько сотен МБ, проверьте `free -h` до включения.

Пулер соединений (PgBouncer) не добавлен намеренно. Блокировка лидера и старта это сессионные advisory-локи, а PgBouncer в режиме transaction их ломает; пока бюджет выше укладывается в `max_connections`, пулер ничего не даёт. Он понадобится при заметно больше 5–6 копиях: тогда веб идёт через PgBouncer, а `app/core/leader.py` через прямое соединение.

Проверка нагрузки: `python3 scripts/loadtest.py --base http://127.0.0.1:8080 --users 20 --seconds 60`. Виртуальные люди регистрируются, открывают тяжёлые экраны и время от времени меняют данные; печатается p50/p95/max по экранам, число 429 и 5xx, код возврата 1 при превышении порогов. Стек должен идти с `RATE_LIMIT=0` (в CI это `deploy/ci/load.yml`; на проде `RATE_LIMIT=0` запрещён). В CI это job `Load check` (`continue-on-error`, пока пороги не подобраны по первым прогонам) — по его таблице выбрать пороги и убрать `continue-on-error`.

## Где уходит время запроса (SERVER_TIMING, SLOW_REQUEST_MS)

Каждый запрос измеряется: всего, внутри базы, число запросов к БД, сколько других запросов шло одновременно. Запрос медленнее `SLOW_REQUEST_MS` (по умолчанию 1000) пишется в лог бэкенда строкой `slow …` (`docker compose logs backend | grep slow`). «Всего минус база» — это Python и ожидание (процессора, потока); много параллельных запросов при малом времени в базе значит очередь, а не медленный запрос.

С `SERVER_TIMING=1` в `.env` на сервере ответы получают заголовок `Server-Timing` (виден во вкладке Network → Timing). Заголовок выключен по умолчанию: он раскрывает внутренние тайминги, включайте на время диагностики. Рядом заголовок `X-Cache: hit|miss` у ответов, которые могут идти из памяти.

## Проверка модели прогноза на настоящих пользователях (evaluation/real_backtest.py)

Нужна, чтобы увидеть качество прогноза не на синтетике, а на людях приложения, не вынося их данные с сервера. Скрипт запускается на сервере, читает базу в режиме «только чтение» (транзакция read-only, ничего не коммитится), в памяти обезличивает каждого человека до того, как с ним работает модель (случайная метка вместо человека, безликие метки вместо продавцов, описаний, названий обязательств и своих категорий; суммы не меняются: наружу выходят только общие цифры, а случайный множитель сумм лишь давал разброс результата на 3–4 пункта между запусками), скрывает последние 30/60/90 дней на многих датах и сравнивает прогноз с фактом. Даты не сдвигаются: иначе ломаются дни недели, зарплатные числа, праздники и ряды инфляции и курса; наружу даты не выходят. Печатаются только общие цифры по всем людям вместе (промах, смещение, покрытие 80 % и 50 %, разница с простым средним с доверительным интервалом, число людей и стартов, оценка надёжности). Если людей меньше 5 или стартов меньше 30, не печатается ничего.

```
docker compose -f docker-compose.prod.yml cp evaluation backend:/tmp/evaluation
docker compose -f docker-compose.prod.yml exec -e PYTHONPATH=/app backend python /tmp/evaluation/real_backtest.py --save /tmp/real-backtest.md
```

Образ бэкенда не содержит `evaluation/`, поэтому папка копируется в контейнер на время запуска (исчезает при пересоздании контейнера). В расчёт идут все пользователи кроме служебных (demo, dev) и без операций, согласие на данные для модели не проверяется (решение владельца: согласились все). Результат отчёта (одна таблица цифр) можно переносить с сервера и вставлять в диплом.
