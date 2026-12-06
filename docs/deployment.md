# Развёртывание на VPS

Workflow [CI/CD](../.github/workflows/ci-cd.yml) публикует два образа в GitHub Container Registry после успешных проверок коммита в `main`. Для исходного репозитория это `ghcr.io/daniyarabikenov/aitu-diploma-backend` и `ghcr.io/daniyarabikenov/aitu-diploma-frontend`. Тег обоих образов равен полному SHA коммита.

## Подготовка сервера

1. Используйте Linux VPS (x86-64) с Docker Engine, Docker Compose 2.24.4 или новее, Bash, OpenSSH и curl. Отдельный пользователь для деплоя должен иметь доступ к Docker. Порты TCP 80 и 443 должны быть доступны снаружи. Направьте DNS домена на VPS для выпуска сертификата Caddy.
2. Под этим пользователем создайте серверный файл `~/aitu-diploma/.env`. Подставьте свой домен и два независимых значения из `openssl rand -hex 32`.

   ```bash
   umask 077
   mkdir -p ~/aitu-diploma
   cat > ~/aitu-diploma/.env <<EOF_ENV
   PUBLIC_HOST=diploma.example.com
   JWT_SECRET=$(openssl rand -hex 32)
   POSTGRES_PASSWORD=$(openssl rand -hex 32)
   EOF_ENV
   ```

   Compose использует пароль в URL подключения, поэтому используйте hex. Сохраните его при следующих деплоях. PostgreSQL применяет `POSTGRES_PASSWORD` при первичной инициализации тома, а смена пароля существующей роли выполняется в самой БД.
3. Пакетам GHCR можно дать публичный доступ на чтение. Для приватных пакетов выполните на сервере `docker login ghcr.io` под пользователем деплоя с токеном доступа к этим пакетам (`read:packages`). Первую публикацию можно провести до включения деплоя.

## Настройки GitHub

Создайте окружение `production` в **Settings → Environments** и разрешите деплой из ветки `main`. В окружении задайте следующие значения.

| Тип | Имя | Значение |
| --- | --- | --- |
| Variable | `DEPLOY_HOST` | DNS-имя или IPv4 сервера для SSH |
| Variable | `DEPLOY_USER` | Пользователь сервера |
| Secret | `DEPLOY_SSH_KEY` | Приватный ключ для этого пользователя, без парольной фразы |
| Secret | `DEPLOY_KNOWN_HOSTS` | Строка known_hosts с проверенным публичным ключом сервера для `DEPLOY_HOST` |

Затем добавьте **переменную репозитория** `DEPLOY_ENABLED=true` в **Settings → Secrets and variables → Actions → Variables**. Следующий пуш в `main` после успешных тестов и публикации образов запустит деплой через SSH на порт 22. GitHub автоматически выдаёт workflow токен для записи образов в GHCR.

Деплой запускает Compose под постоянным именем проекта `aitu-diploma`, ждёт готовности PostgreSQL, FastAPI и SSR, затем проверяет страницу и API по HTTPS. Ссылка `~/aitu-diploma/current` указывает на каталог последней версии, прошедшей эти проверки. База PostgreSQL и сертификаты Caddy сохраняются в томах Docker.

## Откат версии приложения

В каталоге `~/aitu-diploma/releases` хранятся конфигурации версий. Выберите предыдущий каталог и укажите SHA из его имени. Используйте совместимую схему PostgreSQL. Для восстановления данных нужен отдельный бэкап.

```bash
cd ~/aitu-diploma
release='releases/<sha>-<run-id>-<run-attempt>'
export IMAGE_REPOSITORY=ghcr.io/daniyarabikenov/aitu-diploma
export IMAGE_TAG='<sha>'
docker compose -p aitu-diploma --env-file .env \
  -f "$release/docker-compose.yml" -f "$release/docker-compose.prod.yml" pull
docker compose -p aitu-diploma --env-file .env \
  -f "$release/docker-compose.yml" -f "$release/docker-compose.prod.yml" \
  up --no-build --pull never --wait --wait-timeout 120
```
