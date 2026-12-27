# Настройка публикации через GitHub Actions

### 1. Подготовить сервер

1. Создайте VPS с Ubuntu 22.04 или 24.04.
2. Купите домен или используйте уже имеющийся. В DNS добавьте запись `A`,
   указывающую на публичный IPv4-адрес сервера. Например, домен может быть
   `meet.example.com`. В DNS указывается только имя, без `https://`.
3. Установите Docker Engine и Docker Compose по
   [официальной инструкции Docker для Ubuntu](https://docs.docker.com/engine/install/ubuntu/).
4. В настройках firewall провайдера разрешите входящие подключения к портам
   `22` (SSH), `80` (HTTP) и `443` (HTTPS).
5. Создайте отдельного пользователя для публикаций. Команды выполняются на
   сервере от пользователя с правами администратора:

   ```bash
   sudo adduser --disabled-password --gecos "" meetme-deploy
   sudo usermod -aG docker meetme-deploy
   sudo install -d -o meetme-deploy -g meetme-deploy -m 700 /home/meetme-deploy/.ssh
   sudo install -d -o meetme-deploy -g meetme-deploy -m 750 /opt/meet-me
   ```

   Пользователь из группы `docker` фактически получает права администратора
   сервера. Не используйте для этого root-аккаунт и берегите SSH-ключ.

### 2. Создать SSH-ключ для GitHub

На Mac выполните:

```bash
ssh-keygen -t ed25519 -C "meet-me-github-actions" -f ~/.ssh/meet-me-deploy -N ""
```

Команда создаст два файла:

- `~/.ssh/meet-me-deploy.pub` — открытый ключ. Его нужно добавить на сервер.
- `~/.ssh/meet-me-deploy` — закрытый ключ. Его нужно сохранить в GitHub Secrets.

Покажите открытый ключ:

```bash
cat ~/.ssh/meet-me-deploy.pub
```

Скопируйте его. На сервере откройте файл:

```bash
sudo nano /home/meetme-deploy/.ssh/authorized_keys
```

Вставьте ключ одной строкой, сохраните файл и выполните:

```bash
sudo chown meetme-deploy:meetme-deploy /home/meetme-deploy/.ssh/authorized_keys
sudo chmod 600 /home/meetme-deploy/.ssh/authorized_keys
```

Закрытый ключ никому не отправляйте и не добавляйте в Git.

### 3. Сохранить настройки в GitHub

В репозитории откройте **Settings → Secrets and variables → Actions**.
Добавьте следующие **секреты репозитория (Repository secrets)**:

| Имя | Что указать |
| --- | --- |
| `SSH_PRIVATE_KEY` | Полное содержимое файла `~/.ssh/meet-me-deploy`, не `.pub` |
| `SSH_KNOWN_HOSTS` | Проверенный ключ сервера, см. ниже |
| `SERVER_HOST` | IP-адрес или имя сервера для SSH |
| `SERVER_USER` | `meetme-deploy` |
| `DEPLOY_PATH` | `/opt/meet-me` |
| `BOT_TOKEN` | Токен бота от @BotFather |
| `POSTGRES_PASSWORD` | Новый пароль, состоящий из английских букв и цифр |

Добавьте **переменную репозитория (Repository variable)** с именем `DOMAIN`. Значение — домен без
`https://` и без пути, например `meet.example.com`.

Создайте надёжный пароль PostgreSQL на Mac:

```bash
openssl rand -hex 32
```

Скопируйте полученный результат в секрет `POSTGRES_PASSWORD`. Настройка
публикации сама составит адрес приложения из `https://` и значения `DOMAIN`.

Чтобы получить ключ сервера для `SSH_KNOWN_HOSTS`, на Mac выполните команду,
подставив IP или имя сервера:

```bash
ssh-keyscan -H YOUR_SERVER_HOST 2>/dev/null
```

Перед сохранением сверьте отпечаток ключа с консолью сервера или информацией
от провайдера:

```bash
ssh-keyscan YOUR_SERVER_HOST 2>/dev/null | ssh-keygen -lf -
```

В `SSH_KNOWN_HOSTS` сохраните результат первой команды после проверки
отпечатка. Закрытый ключ можно скопировать в буфер обмена командой:

```bash
pbcopy < ~/.ssh/meet-me-deploy
```

Затем вставьте его в секрет `SSH_PRIVATE_KEY` на GitHub. Не вставляйте
значения секретов в файл автоматической публикации или исходный код.

После слияния в main откройте Actions → CI/CD → Run workflow и выберите main. Push запускает только проверки. Перед обновлением сделайте резервную копию базы.

### Перенос старых данных

Новая рабочая база будет пустой. GitHub Actions не копирует базу с Mac.
Не отправляйте файл базы в GitHub.

Если данные остались в старой SQLite-базе, её можно перенести напрямую на
сервер:

```bash
scp meet_me.db meetme-deploy@YOUR_SERVER_HOST:/opt/meet-me/meet_me.db.migration
ssh meetme-deploy@YOUR_SERVER_HOST
cd /opt/meet-me
docker compose run --rm \
  -v /opt/meet-me/meet_me.db.migration:/tmp/meet_me.db:ro \
  -e SQLITE_MIGRATION_PATH=/tmp/meet_me.db \
  api python -m scripts.migrate_sqlite_to_postgres
```

Этот способ подходит только для старой SQLite-базы. Если данные уже находятся
в локальном PostgreSQL, их нужно отдельно экспортировать и перенести перед
тем, как пользователи начнут работать с версией на сервере.
