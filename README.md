# Meet Me — Telegram Mini App

Telegram Mini App for coordinating meetups. Members of a Telegram group can mark
their available times in a calendar, see each other's availability, and find
overlapping time ranges.

The project contains:

- an `aiogram` bot that registers Telegram groups and shares Mini App invitations;
- a FastAPI backend that authenticates Telegram users and exposes the calendar API;
- a React + TypeScript Mini App;
- a PostgreSQL database shared by the bot and API.

## Features

- Month-grid calendar with a 30-day availability window.
- Past dates and dates outside the window cannot be selected.
- Default intervals: 09:00–12:00, 12:00–17:00, and 17:00–21:00.
- Personal custom intervals that can be reused across dates.
- Participant availability and common time ranges.
- Group invitations and leaving a group.
- Russian and English UI.
- Light and dark themes, using Telegram/device preference by default.

## Requirements

- Python 3.11 or newer.
- Node.js 20 or newer and npm.
- PostgreSQL 14 or newer.
- A Telegram bot token from @BotFather.
- An HTTPS URL for testing the Mini App inside Telegram. A local development
  server can be exposed with an HTTPS tunnel.

Docker is not required for the local setup described below.

## Local setup

### 1. Prepare PostgreSQL

Start your local PostgreSQL service, then create a user and database. For
example, if PostgreSQL command-line tools are on `PATH`:

```bash
createuser -P meetme
createdb -O meetme meetme
```

Set a password when prompted and use that password in `DATABASE_URL` below.

### 2. Configure Python

From the repository root:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set:

- `BOT_TOKEN` — token from @BotFather.
- `DATABASE_URL` — for example,
  `postgresql://meetme:your-password@127.0.0.1:5432/meetme`.
- `WEBAPP_URL` — the HTTPS URL used by Telegram. For friend testing, use the
  HTTPS address provided by your tunnel.
- `SQLITE_MIGRATION_PATH` — normally leave this as `meet_me.db`.

Never put a real bot token in `.env.example`, frontend code, or Git. Keep it in
the ignored `.env` file. If a token was previously exposed, revoke it with
@BotFather and replace it.

### 3. Preserve existing SQLite data

The old bot stores data in `meet_me.db`. To copy its groups, members, and default
availability to PostgreSQL, run this once before starting the bot or API:

```bash
python -m scripts.migrate_sqlite_to_postgres
```

The script reads SQLite without modifying it and can be run again safely. Keep
the SQLite file as a backup until you have verified the imported data.

### 4. Start the API, frontend, and bot

Use three terminal windows, all from the repository root.

Terminal 1 — API:

```bash
source .venv/bin/activate
uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — Mini App:

```bash
cd webapp
npm install
npm run dev -- --host 0.0.0.0
```

Terminal 3 — Telegram bot:

```bash
source .venv/bin/activate
python bot.py
```

The API health check is at `http://127.0.0.1:8000/health`. The Vite development
server proxies `/api` requests to the local API.

### 5. Open it in Telegram

Telegram needs an HTTPS address to open the Mini App. Expose the Vite server on
port `5173` with an HTTPS tunneling tool, then:

1. Put the tunnel's HTTPS URL in `WEBAPP_URL` in `.env`.
2. Configure that URL as the bot's Main Mini App URL in @BotFather.
3. Restart the bot so it reads the updated `.env`.
4. Add the bot to a test group. The bot posts a group invitation link.
5. A participant opens that link, starts the bot in private chat, and presses
   **Open calendar**. The invite is validated by the API and associates that
   Telegram account with the group.
6. Other participants repeat the invite flow. They can then mark availability
   and see the shared calendar.

For already registered members, opening the Main Mini App from the bot lets
them select one of their groups. Each participant needs to open the app with
their own Telegram account.

The `WEBAPP_URL` tunnel address may change when the tunnel restarts. Update
`.env` and the Main Mini App URL in @BotFather when that happens.

## Tests

Run the backend unit tests:

```bash
source .venv/bin/activate
python -m unittest discover -s tests -v
```

Build and type-check the frontend:

```bash
cd webapp
npm run build
```

## SQLite migration details

The migration maps the old slot identifiers to their existing time ranges.
PostgreSQL tables are initialized automatically when the bot or API starts.
Leaving a group removes that member's availability from PostgreSQL; it does not
delete the Telegram group or other members.

## Project structure

- `bot.py` — Telegram polling process.
- `handlers/` — existing bot commands, group registration, and inline fallback.
- `api/main.py` — FastAPI routes and local serving of a built frontend.
- `api/auth.py` — validation of Telegram Mini App `initData`.
- `database.py` — shared PostgreSQL operations used by bot and API.
- `intervals.py` — common time-range calculation.
- `scripts/migrate_sqlite_to_postgres.py` — one-way SQLite data importer.
- `webapp/src/` — React Mini App, Telegram bridge, API client, and styles.
