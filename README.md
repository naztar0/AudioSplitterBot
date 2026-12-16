# Audio Splitter Bot

Splits songs into stems such as vocals, drums, bass or guitar with lalal.ai, without its one-minute limit.

Built with Django 6.1 (webhook endpoint, ORM, admin), aiogram 3 and PostgreSQL 18, and run with uv and Docker.

lalal.ai splits only a minute of a song for free. The bot cuts the song into parts of a minute that overlap by a
second, has lalal.ai split every part (solving its captcha with capsolver.com), crossfades the results back together
with ffmpeg and sends the user two files: the chosen part alone and the song without it.

## Features

- **Splitting** into vocals, voice & noise (with a choice of noise canceling level), drum, bass, electric or
  acoustic guitar, piano, synthesizer, strings or wind.
- **Limits** on the file size, the duration and the number of songs a user has in progress at a time.
- **Menu** with help and a language picker.
- **Languages**: English, Russian and Ukrainian.
- **Django admin** for the users (with a ban switch), their tracks and a log of their commands and button presses.

## Architecture

| Service  | Command                        | What it does                                                            |
|----------|--------------------------------|-------------------------------------------------------------------------|
| `bot`    | `uvicorn app.asgi:application` | Django: the Telegram webhook (`bot/views.py`) and the admin             |
| `worker` | `python -m bot.daemons.worker` | Splits the queued tracks one by one and sends the results; one instance |

The webhook only queues a track (a `Track` row with the Telegram `file_id`), so it answers at once. The worker
downloads the file into a temporary directory, which is deleted when the track is finished.

The PostgreSQL database is also the Django cache. The webhook processes the updates of one chat one at a time, across
all workers, with a PostgreSQL advisory lock. That lock lives in the database session, so connect to the database
directly or through a session-mode pooler, never through a transaction-mode one (PgBouncer, the "pooled" URLs of
managed databases).

```
app/                    Django project: settings, URLs, ASGI
bot/
  __init__.py           aiogram Bot, Dispatcher, router and i18n
  views.py              the webhook endpoint
  handlers/             entry points (handle_*.py) and the handlers they route to
  daemons/worker.py     the worker
  utils/                keyboards and callbacks (telegram.py), splitting with lalal.ai and ffmpeg (services.py),
                        handler decorators (middlewares.py), helpers (common.py)
  models/               Django models
  admin/                Django admin
  locale/               bot texts (bot.po) and model labels (django.po)
  management/commands/  startbot (webhook or polling), makemessages (two gettext domains),
                        import_v1 (the one-time move from V1)
locale/                 translations of the project-level strings (admin menu)
staticfiles/            static files served by the app
templates/              admin template override
```

## Requirements

- Docker with Compose v2, and GNU make with bash for the Makefile (Linux, macOS or WSL)
- A bot token from [@BotFather](https://t.me/BotFather)
- A [capsolver.com](https://www.capsolver.com) API key with some balance
- A PostgreSQL database for production (the dev stack runs its own)
- A domain with HTTPS and a reverse proxy (for example nginx) in front of the `bot` container

## Configuration

Settings come from environment variables, which docker compose loads from `.env.production` (production stack) or
`.env.development` (dev stack and dev container). Copy `.env.example` to the one you need and fill it in. Both files
are ignored by git; never commit them. Containers read the file when they are created, so after editing it run
`make start` (or `make start ENV=dev`) to recreate them; `make restart` keeps the old values.

| Variable                                  | Description                                                                         |
|-------------------------------------------|-------------------------------------------------------------------------------------|
| `SECRET_KEY`                              | Django secret key                                                                   |
| `DEBUG`                                   | `True` only for development                                                         |
| `LOG_LEVEL`                               | Python log level; `WARNING` by default, `DEBUG` when `DEBUG=True`                   |
| `TG_TOKEN`, `TG_USERNAME`                 | Bot token and username (without `@`)                                                |
| `WEBHOOK_DOMAIN`                          | Public domain of the bot, also used for `ALLOWED_HOSTS` and CSRF                    |
| `WEBHOOK_BASE_PATH`                       | First segment of the webhook path                                                   |
| `WEBHOOK_SECRET`                          | Random string of A-Z, a-z, 0-9, `_` and `-`; Telegram sends it back in a header     |
| `ADMIN_PATH`                              | URL path of the admin, with a trailing slash; `admin/` by default                   |
| `POSTGRESQL_*`                            | `HOST`, `PORT`, `USER`, `PASSWORD`, `DB` and `SSLMODE` of the database              |
| `BOT_ADMINS`                              | Comma-separated Telegram user IDs; the first one gets tracebacks of failed updates  |
| `ERRORS_CHAT_ID`, `ERRORS_CHAT_THREAD_ID` | Optional: send the tracebacks to this chat instead, in this forum topic if it's set |
| `CAPSOLVER_API_KEY`                       | capsolver.com API key, for the captcha lalal.ai asks for                            |
| `SERVICE_TURNSTILE_URL`, `SERVICE_TURNSTILE_TOKEN` | Optional: lalal.ai's page and its captcha site key, if lalal.ai changes them |
| `MAX_USER_PROCESSES`                      | Optional: tracks a user can have in progress at a time, 2 by default                |
| `MAX_FILE_SIZE`                           | Optional: in bytes, 20 MB by default (the most Telegram lets bots download)         |
| `MAX_AUDIO_DURATION`, `MIN_AUDIO_DURATION` | Optional: in seconds, 360 and 3 by default                                         |
| `APP_PORT`                                | Host port of the `bot` container, 8000 by default (`DB_PORT` too in the dev stack)  |

`POSTGRESQL_HOST=host.docker.internal` reaches a database that runs on the Docker host itself.

## Production

`docker-compose.yml` runs `bot` and `worker` and connects to an external PostgreSQL database. The Makefile wraps the usual
commands; `make help` lists them all.

1. Copy `.env.example` to `.env.production` and fill it in. The Makefile runs `docker compose --env-file
   .env.production`, which also fills the `${...}` values of `docker-compose.yml` (`APP_PORT`, the pgtools database
   settings); pass the same option when you run `docker compose` yourself.
2. Build the image: `make update`.
3. Create the tables and the cache table: `make migrate`. Create an admin account: `make createsuperuser`.
4. Start the containers: `make start`.
5. Point the reverse proxy for `https://<WEBHOOK_DOMAIN>` at `127.0.0.1:<APP_PORT>`. The port is published on
   localhost only.
6. Register the webhook: `make set-webhook`.

To deploy a new version: `git pull`, `make update`, `make migrate`, `make start`. Run `make set-webhook` again after
changing `WEBHOOK_DOMAIN`, `WEBHOOK_BASE_PATH` or `WEBHOOK_SECRET`, or after adding handlers for a new kind of
Telegram update.

| Command                      | What it does                                               |
|------------------------------|------------------------------------------------------------|
| `make logs`                  | Follow the container logs                                  |
| `make restart` / `make stop` | Restart the containers / stop and remove them              |
| `make db-backup`             | Dump the database into `backups/audio-splitter-bot-<env>-<date>.dump` |
| `make db-shell`              | Open `psql` on the database                                |

The admin is at `https://<WEBHOOK_DOMAIN>/<ADMIN_PATH>`. A banned user is ignored by the bot.

### Moving from V1

V1 kept its data in MariaDB (MySQL). `python manage.py import_v1` copies its users and audio files into the V2
database once:

| V1                                                   | V2                                                                |
|------------------------------------------------------|-------------------------------------------------------------------|
| `users`: `id`, `user_id`, `locale`, `created_at`     | `User`: the Telegram ID is the primary key, `language`, `created` |
| Several `users` rows with one Telegram ID            | One user with the earliest `created`, who keeps all their tracks  |
| `audiofiles`: `title`, `stem`, `level`, `created_at` | `Track`, with the same ID                                         |
| Status `complete` or `cleared`                       | `done` (V1 replaced the outcome with `cleared` with the files)    |
| Status `error`, `init` or `await`                    | `failed` (no files are carried over, so nothing can continue)     |

The command refuses to write into a database that already has users or tracks. With `--dry-run` it imports
everything in a transaction and rolls it back, so you see what it would do.

1. Stop V1, the bot and the updater daemon, so nothing changes in its database.
2. Set V2 up as above up to `make migrate`, but don't start it yet.
3. Add the `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` and `MYSQL_DB` lines of the V1 `.env` to
   `.env.production`. `MYSQL_HOST=127.0.0.1` would be the container itself: for MariaDB on the Docker host use
   `host.docker.internal` (the default), and let MariaDB accept that user from the Docker network.
4. Check the import, then run it:

   ```bash
   docker compose --env-file .env.production run --rm bot python manage.py import_v1 --dry-run
   ```

   ```bash
   docker compose --env-file .env.production run --rm bot python manage.py import_v1
   ```

5. Remove the `MYSQL_*` lines again, then `make start` and `make set-webhook`.

Once V2 runs on the imported data, delete `bot/management/commands/import_v1.py` and the `pymysql` dependency.

## Development

The dev stack, `docker-compose.dev.yml`, is a separate compose project, `audio-splitter-bot-dev`. It runs its own
PostgreSQL 18 (user, password and database `audio_splitter_bot`) and mounts the code at `/app`, where its `bot` service reloads
on changes. Everything apart from the database comes from `.env.development`; fill it with a test bot rather than the
production one.

- **Dev container**: open the folder in VS Code and choose **Reopen in Container**. It starts the dev stack with the
  `bot` container idle, so you can run commands in its terminal, and installs the Python, Ruff, Pyrefly and gettext
  extensions.
- **Without VS Code**: `make start ENV=dev`. Every Docker target of the Makefile works on the dev stack with `ENV=dev`,
  for example `make migrate ENV=dev` and `make createsuperuser ENV=dev`. The admin is at
  `http://localhost:8000/<ADMIN_PATH>`. If ports 8000 or 5432 are taken, set `APP_PORT` and `DB_PORT` in the shell.
- **Receiving updates**: Telegram can't reach a local webhook, so use long polling in the `bot` container:
  `python manage.py startbot --lp`. It deletes the bot's webhook, so only do it with a test bot.

The dev container has no `make`, so run the Python commands below directly in it. On the host, `make
create-translations` and `make compile-translations` run in the dev stack's `bot` container, so the host needs no
Python environment; start the dev stack first.

### Checks

```bash
uv run ruff check .
```

```bash
uv run ruff format .
```

```bash
uvx pyrefly@1.4.0 check --python-interpreter-path /opt/venv/bin/python
```

```bash
python manage.py makemigrations --check --dry-run
```

Ruff runs with `select = ["ALL"]` (see `pyproject.toml`), and every Python file starts with a copyright notice.
Pyrefly reads the Django types from `django-stubs` in the dev dependencies, so run it in the dev container.

### Translations

Texts in the code are message IDs, such as `_('help_message')`. The text for every language, English included, lives
in `bot/locale/<lang>/LC_MESSAGES/bot.po`; model and admin labels live in the `django.po` files. After adding or
changing a message ID, update the `.po` files, fill in the new entries for every language and compile them:

```bash
python manage.py makemessages -l en -l ru -l uk
```

```bash
python manage.py compilemessages --ignore=.venv --ignore=venv
```

The `.mo` files aren't tracked by git. The production image compiles them during the build, and the dev container
compiles them when it is created. Django and aiogram load them once per process, so after compiling, the dev stack's
`bot` service restarts uvicorn by itself, as it watches `*.mo` files as well as code (in the dev container, where you
start uvicorn yourself, add `--reload-include '*.mo'` to your command). The `worker` service needs a restart.

## License

This project is licensed under the CC BY-NC-SA 4.0 License, see [LICENSE.txt](LICENSE.txt).
