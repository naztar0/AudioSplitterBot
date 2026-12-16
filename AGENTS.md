# AGENTS.md

Instructions for AI coding agents working in this repository. [README.md](README.md) explains what the bot does and
how it is configured, deployed and developed.

## Ground rules

- Keep changes small and reviewable: do what was asked, keep the existing structure, style and logic, point out every
  change in behavior, and propose larger refactors instead of making them.
- Never print, copy or commit secrets: `.env.development` and `.env.production` stay local. Check a value's presence
  or format without printing it. Stage files by name, never with `git add -A` or `git add .`.
- Unless the user confirms that `.env.development` holds a test bot, don't run `python manage.py startbot` (also
  `make set-webhook`): with `--lp` it deletes the bot's webhook, without it it re-registers the webhook. Don't run
  anything else that sends Telegram messages either.
- Commit only when the user asks, and never push without their explicit approval.

## Commands

Run these in the dev container (`.devcontainer/`, on `docker-compose.dev.yml`). It has Python 3.14, uv, gettext and the
dev dependencies in `/opt/venv`, but no `make`. From the host, while the dev stack runs, prefix a command with
`docker compose -f docker-compose.dev.yml exec bot`.

| Task                 | Command                                                                  |
|----------------------|--------------------------------------------------------------------------|
| Lint                 | `uv run ruff check .`                                                    |
| Format               | `uv run ruff format .`                                                   |
| Type check           | `uvx pyrefly@1.4.0 check --python-interpreter-path /opt/venv/bin/python` |
| Django system checks | `python manage.py check`                                                 |
| Missing migrations   | `python manage.py makemigrations --check --dry-run`                      |
| New migration        | `python manage.py makemigrations bot`                                    |
| Extract texts        | `python manage.py makemessages -l en -l ru -l uk`               |
| Compile texts        | `python manage.py compilemessages --ignore=.venv --ignore=venv`          |

Every `manage.py` command imports the bot, so it needs the complete environment from `.env.development`. The commands
in the table don't contact Telegram.

There is no automated test suite. Before you finish, make Ruff and Pyrefly pass and check for missing migrations, then
say what you couldn't test.

The Makefile runs on the host. Its Docker targets use the production compose file unless `ENV=dev` is given, for
example `make migrate ENV=dev`. `create-translations` and `compile-translations` always run in the running dev stack's
`bot` container. Don't run `uv run` or `uv sync` on the host: it creates a `.venv` the project doesn't use.

## How the code fits together

- `app/` is the Django project: settings read from environment variables with envparse, URLs and ASGI. `bot/` is the
  only app. Docker compose loads the variables from `.env.production` or `.env.development` when it creates a
  container (recreate it, don't just restart, after editing one); nothing reads a plain `.env`.
- `bot/__init__.py` creates the aiogram `Bot`, `Dispatcher`, `router` and `I18n`. Importing `bot.handlers` registers
  the handlers on the router; `bot/views.py` and the `startbot` command import it for that side effect.
- `bot/views.py` is the webhook. It checks the `X-Telegram-Bot-Api-Secret-Token` header, takes a per-chat PostgreSQL
  advisory lock so that the updates of one chat run one at a time across workers, and feeds the update to the
  dispatcher. A failed update goes to `utils.send_error_notification_message`: to `ERRORS_CHAT_ID` (in the forum topic
  `ERRORS_CHAT_THREAD_ID`) when it is set, otherwise to the first of `BOT_ADMINS`.
- Handlers are plain async functions, and the entry points in `bot/handlers/handle_*.py` route to them: inline buttons
  by their `utils.CallbackFuncs` id (`handle_callbacks.py`), text by `User.state` (`handle_texts.py`), and commands in
  `handle_commands.py`. `bot/handlers/menu.py` is the example: `/start`, the menu and its Help button.
- `utils.dependency_injection` calls a function with only the arguments it declares (`message`, `user`, `data`,
  `callback`, `created`, `i18n_middleware`), so a handler's signature names what it needs.
- The decorators in `bot/utils/middlewares.py`: `user_handler` creates or updates the `User` and ignores banned users,
  and `logger_middleware(Log.X)` stores a `Log` row.
- Keyboards: `utils.Keyboard(utils.ButtonSet.X, args, gt=...)` in `bot/utils/telegram.py`.
- `bot/utils/services.py` holds the business logic that isn't about Telegram: cutting a track into parts with
  ffmpeg, splitting them with lalal.ai (and capsolver.com for its captcha), and merging the results.
- `bot/daemons/worker.py` runs as a separate process (`python -m bot.daemons.worker`) that calls `django.setup()`
  itself; it needs a restart to see new translations. It claims the queued `Track` rows one at a time, downloads the
  Telegram file into a temporary directory and sends the user both results. Run a single instance: on start it
  requeues the tracks left in `processing`.
- `bot/management/commands/import_v1.py` is the one-time import of the V1 MySQL database. Delete it, and the
  `pymysql` dependency, once the move is done.
- The webhook subscribes only to the update types the router uses (`dp.resolve_used_update_types()`). A handler for a
  new update type needs `make set-webhook` after the deployment.

## Conventions

### Structure

- `app/` is the Django project and `bot/` its only app, in every bot. Handlers live in feature modules
  (`bot/handlers/<feature>.py`); only the entry points in `bot/handlers/handle_*.py` carry `@router` decorators, and
  they route to the feature functions through maps.
- Business logic that isn't about Telegram goes to `bot/utils/services.py`. Work that runs on a schedule or outlives a
  request goes to a daemon in `bot/daemons/`, a separate process, not to a task started from a handler.

### Handlers

- An entry point is decorated, in this order, with `@router.<event>(..., F.chat.type == 'private')`,
  `@utils.user_handler` and `@utils.logger_middleware(Log.X)`.
- A handler declares only the arguments it needs, by name (`message`, `user`, `data`, `callback`, `created`,
  `i18n_middleware`), and `utils.dependency_injection` passes them.
- An inline button is a `CallbackFuncs` member, `utils.set_callback(func, value)` and a line in the map in
  `handle_callbacks.py`. Telegram limits callback data to 64 bytes, so pass IDs, not objects.
- Text input is a `States` member: `await user.set_state(States.X)` (plus `user.update_state_data(...)` for what the
  next step needs), a line in the map in `handle_texts.py`, and `user.reset_state()` when the flow ends.
- A keyboard is a `ButtonSet` member plus its `case` in `Keyboard.__new__`; inline sets come after `ButtonSet.INL`.
  Once `__new__` grows past 50 statements, it gets `# noqa: PLR0915  # one statement block per button set`. Replace
  the message a button belongs to with `utils.edit_message`.

### Texts and languages

- Every user-facing text is a message ID, such as `_('help_message')`. Its text, English included, lives in
  `bot/locale/<lang>/LC_MESSAGES/bot.po` for every language of the bot. Model and admin labels live in the
  `django.po` files: `bot/locale/` for the app, `locale/` for `app/settings.py`. The admin runs in English
  (`LANGUAGE_CODE`), so those need only the English `msgstr`.
- After adding or renaming a message ID, run `makemessages`, fill in `msgstr` for every language and run
  `compilemessages`. `.mo` files are never committed; the Docker image compiles them.
- `_` is aiogram's `gettext`, in the language of the current update's user. To write to someone else, use
  `user.gettext`.
- Messages use legacy Markdown: escape user-provided values with `utils.esc_md`, and mention users with `user.tag`.
- A new language is a member of `Language` and its entry in `LANGUAGE_NAMES` (`bot/types.py`), a migration, its
  `-l <code>` in the `makemessages` commands, and its `.po` files.

### Database

- Handlers use the async ORM (`aget`, `acreate`, `aupdate`, `asave`). Their instances may be stale: save only the
  changed fields (`asave(update_fields=[...])`) and change counters and balances with `F()` expressions.
- Change a status atomically, `Model.objects.filter(id=..., status=old).aupdate(status=new)`, and stop when it
  updates nothing.
- Money is `Decimal`, never `float`.
- Every model change gets a migration, made with `makemigrations bot`. In a model the fields come first, then `Meta`,
  `__str__`, and then the other methods and properties (Ruff DJ012). Nullable text fields are fine (DJ001 is ignored).

### Configuration

- Every setting is an environment variable read with envparse in `app/settings.py`: without a default when the bot
  can't run without it, with one otherwise. A new variable also goes to `.env.example` (commented out when it is an
  optional number, as an empty one fails to parse) and to the README's table.
- Secrets live only in `.env.development` and `.env.production`: never commit, print or hardcode them.
- Tracebacks go through `utils.send_error_notification_message`, which picks `ERRORS_CHAT_ID` (with the forum topic
  `ERRORS_CHAT_THREAD_ID`) when it is set and the first of `BOT_ADMINS` otherwise. Daemons wrap their work in
  `utils.exec_protected`, which logs and reports a failure without stopping the loop.

### Python style

- Every Python file starts with `# Copyright (c) <year> <author>`, after the shebang if there is one.
- Ruff runs with `select = ["ALL"]` and the ignores in `pyproject.toml`, line length 120 and single quotes. Code must
  pass `ruff check` and `ruff format --check`, and Pyrefly must report 0 errors.
- Annotate every argument; return types are optional. Prefer precise types to `Any`.
- Log through a module logger, `logger = logging.getLogger(__name__)`, with `%s` arguments rather than f-strings, and
  use `logger.exception` inside `except` blocks.
- Assign an exception message to a variable before raising: `msg = f'...'`, then `raise ValueError(msg)`.
- Give magic numbers a name as module constants.
- Mark overridden methods with `@typing.override`; unused arguments are fine in them.
- Add a `# noqa` or `# pyrefly: ignore` only with a comment that says why.
- Comments explain why. They start in lowercase and have no final period.

### Git

- Work happens on `dev`; `master` is the main branch and the target of pull requests.
- Commit messages follow Conventional Commits, with a scope where one fits (`feat(menu): ...`, `fix(webhook): ...`).
  The body lists what changed and why in short bullet points.
- Commit only when asked, stage files by name, and never push without explicit approval.
