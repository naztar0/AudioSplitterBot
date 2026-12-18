# Audio Splitter Bot

Generated with telegram-bot-scaffold-v2. See README.md and scaffold.json for the selected features.

## Local verification

Run `python checks.py` in the dev environment for offline SQLite tests and static checks. Use docker-compose.check.yml as described in README for PostgreSQL. Run `uv lock --check` before shipping. Keep uv.lock under version control. Never run startbot or make set-webhook without explicit confirmation that you can change that bot's webhook.

## How the bot's own parts fit together

- bot/handlers/menu.py shows the stems, bot/handlers/tracks.py takes the choice and the audio file. The choice waits in User.state_data under the state AWAIT_AUDIO.
- bot/services/tracks.py is the queue: submit() checks the limits and stores a Track, claim() gives the next due one to a worker. Every later change goes through owned(), so a worker that lost its claim changes nothing.
- bot/services/splitting.py is the worker's side: download, split, send, and what to do with each kind of failure. It uses bot/services/audio.py (ffmpeg) and bot/services/lalalai.py (lalal.ai and capsolver.com).
- Tests never call lalal.ai or capsolver.com either. The test runner points both URLs at a closed port, and bot/tests/test_lalalai.py has a fake server for them. The tests of the audio pipeline need ffmpeg and are skipped without it.
- bot/types.py exists only for migrations 0001 and 0002.

## Engineering conventions

- Keep one Django project and one bot app. Add features in bot/handlers/<feature>.py. Split growing features into packages. Use fresh router factories, register specialized handlers before generic ones and keep the fallback last.
- aiogram injects user, created and i18n from UserContext. Use handler flags for semantic log actions. For text state filters use MagicData(F.user.state == 'await_email') on a child router. Context loads before message filters on that router. Use typed CallbackData and stable explicit values that fit 64 bytes. Authenticate access in the service.
- Store only conversation state on User. Call await user.transition(step, payload) for one revision-checked replacement. If it returns False, reload or stop. Reset with await user.transition(). Use separate conversation rows when state must be independent across chats.
- Keep business rules in bot/services/. Use async ORM for single operations. Perform multi-row transitions in a synchronous transaction called via sync_to_async. Enforce unique business keys, use Decimal for money and F expressions for counters. Release database locks before network calls. Save only changed fields. Generate a migration for every schema change.
- Use aiogram gettext IDs for visible text, including English. Add translations in every selected bot.po. Use HTML and escape dynamic values. Keep Django admin labels in django.po. Add new settings to app/settings.py, .env.example and README.
- Use module loggers, parameterized logs and sanitized alerts. Keep development and production secrets private. Never contact Telegram from tests.
- Follow Ruff ALL and Pyrefly. Annotate parameters, explain any targeted suppression, and include the project's copyright header. Test failure and retry paths. Use conventional commits on dev targeting master. Stage explicit paths and commit or push only when requested.
