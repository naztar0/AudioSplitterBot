FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=0 \
    PATH="/root/.local/bin:$PATH"

WORKDIR /app

# gettext for compilemessages
RUN apt-get update && apt-get install -y --no-install-recommends \
    gettext \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

COPY . .

# .mo files are not tracked by git; DJANGO_SETTINGS_MODULE isn't set here, so this needs no app configuration
RUN /opt/venv/bin/django-admin compilemessages

# Optional: byte-compile for slightly faster startup
RUN python -m compileall -q .

FROM python:3.14-slim-trixie AS runtime

# no PYTHONOPTIMIZE: it strips assert statements, which some libraries use to validate data
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# ffmpeg and ffprobe for the worker, which cuts, re-encodes and merges the audio
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app /app

# the code stays read-only for the app user
RUN useradd -u 10001 -r -s /usr/sbin/nologin appuser
USER appuser

EXPOSE 8000

ENV DJANGO_SETTINGS_MODULE=app.settings

CMD ["uvicorn", "app.asgi:application", \
    "--host", "0.0.0.0", "--port", "8000", "--workers", "4", \
    "--lifespan", "on", "--proxy-headers", "--forwarded-allow-ips", "*"]
