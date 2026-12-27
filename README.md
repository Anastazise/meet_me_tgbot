# Meet Me

Telegram-бот и Mini App помогают группе выбрать время встречи. Каждый отмечает свободные интервалы, а календарь показывает их пересечение. Например, для 09:00–12:00 и 10:00–13:00 общее время будет 10:00–12:00.

## Как пользоваться

1. Добавьте бота в группу. Откройте приглашение и нажмите **Старт** в личном чате.
2. Нажмите **Открыть календарь**, выберите команду и отметьте время. Можно добавить свои интервалы.
3. Посмотрите общее время в приложении или через `/calendar` в группе. В боте доступны и стандартные интервалы.

Участники команды видят расписание друг друга в Mini App. Ссылка-приглашение даёт доступ к команде, поэтому не публикуйте её открыто. Выход из команды удаляет ваши отметки и личные интервалы этой команды.

## Запуск на VPS

Нужны токен от [BotFather](https://t.me/BotFather), Docker с Compose v2 или новее и домен с DNS-записью на сервер. Откройте порты 80 и 443. Caddy получает сертификат HTTPS автоматически.

Из корня проекта на сервере при первом запуске выполните

```bash
cp .env.example .env
chmod 600 .env
openssl rand -hex 32
```

Заполните три поля в `.env`. Если файл уже есть, обновите его без перезаписи.

| Поле | Что указать |
|---|---|
| BOT_TOKEN | Токен бота |
| DOMAIN | Домен без протокола и пути, например meet.example.org |
| POSTGRES_PASSWORD | Пароль из команды выше, только латинские буквы и цифры |

Compose формирует DATABASE_URL и WEBAPP_URL сам. Остановите другие экземпляры бота с тем же токеном перед запуском.

```bash
docker compose up -d --build --wait
docker compose ps
curl -fsS https://meet.example.org/ready
```

Подставьте свой домен. Ответ `{"status":"ok"}` подтверждает доступ API к PostgreSQL. Укажите адрес приложения с HTTPS в BotFather. Проверьте приглашение и пересечение времени с двух аккаунтов.

**Публикация через GitHub Actions** запускается вручную из main. [Настройка SSH, секретов и перенос SQLite](docs/HOSTING.md).

## Обслуживание

```bash
docker compose logs --tail=80 api bot caddy
docker compose exec -T postgres pg_dump -U meetme -Fc meetme > meetme.dump
```

Храните дамп вне репозитория. Перед обновлением сделайте резервную копию. Данные живут в томе PostgreSQL. Команда `docker compose down -v` удаляет тома. Смена пароля в файле не меняет пароль в существующей базе.

## Локальная разработка

Используйте Python 3.11, Node.js 22 и отдельную базу PostgreSQL. В локальном `.env` укажите BOT_TOKEN, DATABASE_URL и публичный HTTPS-адрес WEBAPP_URL. Для разработки подойдёт туннель к порту 5173, например `cloudflared tunnel --url http://localhost:5173`.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.txt
npm ci --prefix webapp
```

Запустите процессы в отдельных терминалах из корня проекта.

| Процесс | Команда |
|---|---|
| API | `.venv/bin/uvicorn api.main:app --reload --no-access-log` |
| Mini App | `npm run dev --prefix webapp` |
| Бот | `.venv/bin/python bot.py` |

Vite перенаправляет запросы API на порт 8000. Для авторизации открывайте приложение из Telegram.

## Проверки

```bash
.venv/bin/python -m unittest discover -s tests -v
npm run build --prefix webapp
docker build -t meet-me .
```

Для интеграционных тестов задайте TEST_DATABASE_URL с адресом отдельной тестовой PostgreSQL. Без неё эти тесты пропускаются. В CI база создаётся автоматически.

Мобильные сценарии проверяются в Chrome с имитацией Telegram и API. После сборки клиента запустите

```bash
browser_dir=$(mktemp -d)
npm install --prefix "$browser_dir" --ignore-scripts playwright-core@1.55.0
NODE_PATH="$browser_dir/node_modules" node tests/frontend-mobile.cjs
```

Если Chrome установлен в нестандартной папке, укажите путь к исполняемому файлу через CHROME_BIN.
