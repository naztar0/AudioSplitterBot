# Use bash for shell commands
SHELL=/usr/bin/env bash

# Docker targets run the production stack (docker-compose.yml, external database) by default,
# ENV=dev runs the local one (docker-compose.dev.yml), e.g. make start ENV=dev. Only the command
# line sets it: an ENV variable of the shell (sh reads its startup file from it) is ignored.
# The containers read .env.production or .env.development; --env-file also fills the ${...} values of docker-compose.yml
ENV = prod
COMPOSE_prod = docker compose --env-file .env.production
COMPOSE_dev = docker compose -f docker-compose.dev.yml
COMPOSE = $(COMPOSE_$(ENV))
ifeq ($(COMPOSE),)
$(error ENV must be prod or dev, not "$(ENV)")
endif
MANAGE = $(COMPOSE) run --rm bot python manage.py

# pg_dump and psql: the pgtools container reaches the external database, the dev stack has its own db
DB_CLIENT_prod = run --rm
DB_SERVICE_prod = pgtools
DB_CLIENT_dev = exec -e PGUSER=audio_splitter_bot -e PGDATABASE=audio_splitter_bot
DB_SERVICE_dev = db

# Default target: rebuild the image and (re)start the containers
all: update start

# Rebuild the image (dependencies, translations and static files are baked into it)
update:
	@$(COMPOSE) build

# Start the containers, recreating the ones whose image has changed
start:
	@$(COMPOSE) up -d

restart:
	@$(COMPOSE) restart

stop:
	@$(COMPOSE) down

logs:
	@$(COMPOSE) logs -f --tail=100

# Apply database migrations and create the cache table (both are no-ops when up to date)
migrate:
	@$(MANAGE) migrate
	@$(MANAGE) createcachetable

createsuperuser:
	@$(MANAGE) createsuperuser

# Dump the database into backups/. Restore (replaces the current data):
#   docker compose --env-file .env.production run --rm -T pgtools sh -c 'pg_restore --clean --if-exists --no-owner -d "$PGDATABASE"' < backups/<file>
#   docker compose -f docker-compose.dev.yml exec -T db pg_restore -U audio_splitter_bot --clean --if-exists --no-owner -d audio_splitter_bot < backups/<file>
db-backup:
	@mkdir -p backups
	@$(COMPOSE) $(DB_CLIENT_$(ENV)) -T $(DB_SERVICE_$(ENV)) pg_dump -Fc > backups/audio-splitter-bot-$(ENV)-$$(date +%Y%m%d-%H%M%S).dump

# psql session on the database
db-shell:
	@$(COMPOSE) $(DB_CLIENT_$(ENV)) $(DB_SERVICE_$(ENV)) psql

# Register the webhook (needed after WEBHOOK_DOMAIN, WEBHOOK_BASE_PATH or WEBHOOK_SECRET change)
set-webhook:
	@$(MANAGE) startbot

# Development: these run in the bot container of the running dev stack (the dev container, or make start ENV=dev),
# which has the dependencies and gettext, so the host needs no Python environment. Its uvicorn reloads on new .mo files
DEV_EXEC = docker compose -f docker-compose.dev.yml exec -T bot

create-translations:
	@$(DEV_EXEC) python manage.py botmessages

compile-translations:
	@$(DEV_EXEC) python manage.py botmessages --verify
	@$(DEV_EXEC) python manage.py compilemessages --ignore=.venv --ignore=venv

# Clean up Python cache files
clean:
	@find . -path ./.venv -prune -o -name "*.py[co]" -exec rm -f {} +
	@find . -path ./.venv -prune -o -name "__pycache__" -type d -prune -exec rm -rf {} +

# Show help message
help:
	@echo -e "\033[1mUsage:\033[0m"
	@echo "  make [target]          Docker targets on docker-compose.yml (production, external database)"
	@echo "  make [target] ENV=dev  Docker targets on docker-compose.dev.yml (local stack with its own database)"
	@echo ""
	@echo -e "\033[1mDocker targets:\033[0m"
	@echo "  all                  Rebuild the image and (re)start the containers"
	@echo "  update               Rebuild the image"
	@echo "  start                Start the containers"
	@echo "  restart              Restart the containers"
	@echo "  stop                 Stop and remove the containers"
	@echo "  logs                 Follow the container logs"
	@echo "  migrate              Apply database migrations and create the cache table"
	@echo "  createsuperuser      Create a superuser"
	@echo "  db-backup            Dump the database into backups/"
	@echo "  db-shell             Open psql on the database"
	@echo "  set-webhook          Register the Telegram webhook"
	@echo ""
	@echo -e "\033[1mDevelopment targets (in the running dev stack):\033[0m"
	@echo "  create-translations  Create translation files"
	@echo "  compile-translations Compile translation files"
	@echo ""
	@echo -e "\033[1mOther targets:\033[0m"
	@echo "  clean                Clean up Python cache files"
	@echo "  help                 Show this help message"


# Declare phony targets
.PHONY: all update start restart stop logs migrate createsuperuser db-backup db-shell set-webhook \
	create-translations compile-translations clean help
