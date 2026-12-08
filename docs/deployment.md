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

Отдельного шага нет: бэкенд при старте создаёт недостающие таблицы и колонки. Поэтому изменения схемы должны быть только добавляющими. Перед каждым обновлением деплой делает дамп `diploma-<дата>-before-<sha>.dump`.

## Бэкапы

Сервис `backup` раз в сутки (дата по UTC) пишет дамп в `/var/backups/aitu-diploma` и хранит 14 дней (`BACKUP_KEEP_DAYS`, `BACKUP_DIR` в `.env`). Старые файлы удаляются только после удачного нового дампа.

```bash
sudo ls -lh /var/backups/aitu-diploma
docker logs aitu-diploma-backup-1
```

Копии лежат на том же сервере и пропадут вместе с ним. Время от времени забирайте свежую на Mac (в файле персональные данные, в репозиторий не кладите):

```bash
ssh admin@SERVER_IP 'sudo -S cat /var/backups/aitu-diploma/ИМЯ.dump' > ~/ИМЯ.dump
```

Команда ждёт пароль `sudo` строкой ввода.

Восстановление (заменяет текущие данные):

```bash
cd ~/aitu-diploma
dc() { IMAGE_REPOSITORY=ghcr.io/daniyarabikenov/aitu-diploma IMAGE_TAG="$(basename "$(readlink current)" | cut -d- -f1)" \
  docker compose -p aitu-diploma --env-file .env -f current/docker-compose.yml -f current/docker-compose.prod.yml "$@"; }
dc stop backend
dc exec -T backup pg_restore --clean --if-exists --no-owner --dbname=diploma /backups/ИМЯ.dump
dc start backend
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

## Откат версии приложения

В `~/aitu-diploma/releases` лежат конфигурации версий. Локальные образы хранятся 30 дней; более старые придётся скачать заново (`docker login ghcr.io` с токеном `read:packages`, если пакеты приватные).

```bash
cd ~/aitu-diploma
release='releases/<sha>-<run-id>-<run-attempt>'
export IMAGE_REPOSITORY=ghcr.io/daniyarabikenov/aitu-diploma
export IMAGE_TAG='<sha>'
docker compose -p aitu-diploma --env-file .env \
  -f "$release/docker-compose.yml" -f "$release/docker-compose.prod.yml" \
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
