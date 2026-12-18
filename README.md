# Audio Splitter Bot

Splits songs into stems such as vocals, drums, bass or guitar with lalal.ai, without its one-minute limit.

lalal.ai splits only a minute of a song for free. The bot cuts the song into parts of a minute that overlap by a second, has lalal.ai split every part (capsolver.com solves its captcha), crossfades the results back together with ffmpeg and sends two files, the chosen part alone and the song without it.

## Included features

- Splitting into vocals, voice & noise, drum, bass, guitar (any, electric or acoustic), piano, synthesizer, strings or wind. Voice & noise has a choice of noise cancelling level and of De-Echo, which removes echo and reverberation.
- Limits on the file size, the duration and the number of songs a user has in progress.
- Private /start menu with the stems, Help and language selection with /language. Any other text opens the menu too.
- Django admin with user bans, the tracks and an action log.
- Languages — en, ru, uk.
- Add-ons — worker.
- The worker service runs python manage.py worker. It splits the queued tracks one by one and, next to that, sends the queued text messages (Delivery), such as the one about a failed track. See "How splitting works".

## Development

Use Docker Compose v2 and GNU Make with bash. The generator creates .env.development. For a fresh clone copy .env.example, generate separate random SECRET_KEY and WEBHOOK_SECRET values, and set WEBHOOK_DOMAIN to localhost. Install uv and run `uv lock` if there is no uv.lock. Commit the lock alongside your code.

1. Put a dedicated test bot's TG_TOKEN and TG_USERNAME from BotFather into .env.development.
2. Run `make migrate ENV=dev`, `make start ENV=dev` and `make createsuperuser ENV=dev`. Open http://localhost:8000/admin/. The dev database and app bind only to localhost. To resolve port conflicts set DB_PORT and APP_PORT in the shell.
3. For local polling use `docker compose -f docker-compose.dev.yml exec bot python manage.py startbot --lp`. This removes the webhook on that bot without discarding pending updates. Polling is for local development. Use webhooks for delivery retries.
4. The VS Code dev container starts an idle bot shell. Run commands there directly. Recreate containers after environment changes.

## Checks

```sh
uv lock --check
uv run --locked python checks.py
```

Local checks use SQLite and fake Telegram responses. PostgreSQL tests use a separate stack with no development or production credentials. Run these commands from the project directory with a distinct project name for each concurrent run.

```sh
docker compose -p audio-splitter-bot-check --env-file .env.example -f docker-compose.check.yml build check
docker compose -p audio-splitter-bot-check --env-file .env.example -f docker-compose.check.yml up -d --wait db
docker compose -p audio-splitter-bot-check --env-file .env.example -f docker-compose.check.yml run --rm --no-deps check python checks.py
docker compose -p audio-splitter-bot-check --env-file .env.example -f docker-compose.check.yml down -v
```

## Production

Copy .env.example to .env.production. Use DEBUG=False, a strong Django SECRET_KEY, an independent WEBHOOK_SECRET generated with secrets.token_urlsafe(32), a BotFather token and username, public WEBHOOK_DOMAIN and external POSTGRESQL_HOST, PORT, USER, PASSWORD, DB and SSLMODE under the POSTGRESQL_ prefix. Set ADMIN_PATH with a trailing slash. BOT_ADMINS accepts comma-separated IDs. ERRORS_CHAT_ID and optional ERRORS_CHAT_THREAD_ID override the first admin for sanitized incident notices. Keep detailed logs restricted and configure LOG_LEVEL as needed.

The bot's own settings:

| Variable | Description |
| --- | --- |
| CAPSOLVER_API_KEY | capsolver.com API key with some balance. Nothing can be split without it |
| SERVICE_TURNSTILE_URL, SERVICE_TURNSTILE_TOKEN | Optional. lalal.ai's page and its captcha site key, if lalal.ai changes them |
| MAX_USER_PROCESSES | Optional. Unfinished tracks per user, 2 by default |
| MAX_FILE_SIZE | Optional. Bytes, 20 MB by default, the most Telegram lets bots download |
| MAX_AUDIO_DURATION, MIN_AUDIO_DURATION | Optional. Seconds, 360 and 3 by default |

Run `make update`, `make migrate`, `make createsuperuser` on first deploy and `make start`. Proxy HTTPS to 127.0.0.1 on APP_PORT (8000 by default), preserving the Telegram secret header. Run `make set-webhook` after deployment or changes to domain, path, secret or update types. WEBHOOK_BASE_PATH is a fixed route, with authentication in the header only. Use `make db-backup` before schema changes.

## How splitting works

The webhook only stores a Track with the Telegram file_id, so it answers at once. One track belongs to one message, which keeps a redelivered update from queueing it twice, and the user's row is locked while their unfinished tracks are counted.

The worker claims a due track for two minutes and renews the claim while it works on it. If the worker is killed, for example by a deployment, the track is free again two minutes later and starts over. Timeouts, network errors and unsolved captchas put it back in the queue, up to three attempts in all. What can't pass, such as a file ffmpeg can't read, fails the track at once. The user gets a message about a failed track and the admins get an incident notice. The files live in a temporary directory that is deleted after every attempt.

Run more workers with `docker compose --env-file .env.production up -d --scale worker=2` if the queue grows. A worker killed while it sends the results can send them twice.

## How updates work

Uvicorn starts one runtime per ASGI worker. Each update ID gets a short database claim. Completed duplicates are acknowledged. Busy claims and transient failures receive 503. Schedule `python manage.py prune_receipts` daily to remove old receipts. Retention is two days. The claim protects against duplicate delivery within that window. Distinct actions still require business constraints. Network sends can repeat after an interrupted request. Keep handlers shorter than the two-minute lease and put slow work in a durable queue. Updates may finish out of order even within a chat. Serialize outbound delivery separately for features that require strict ordering.

## Texts

Use `make create-translations` in a running dev stack to update bot.po. Fill each language and run `make compile-translations`. Within the container use `python manage.py botmessages` and `python manage.py botmessages --verify`. For admin labels run `python manage.py makemessages -l en` and `python manage.py compilemessages --ignore=.venv`. Restart long-running workers after compiling. Add languages via app/languages.py. Keep the callable used by historical migrations available.

## License

This project is licensed under the CC BY-NC-SA 4.0 License, see [LICENSE.txt](LICENSE.txt).
