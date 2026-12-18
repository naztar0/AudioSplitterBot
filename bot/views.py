# Copyright (c) 2026 Nazar Taran
import hmac

from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import Update
from django.conf import settings
from django.core.handlers.asgi import ASGIRequest
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from bot.runtime import Runtime, incident
from bot.services.receipts import BusyError


@csrf_exempt
@require_POST
async def update(request: ASGIRequest) -> HttpResponse:
    header = request.headers.get('X-Telegram-Bot-Api-Secret-Token', '')
    if not header or not hmac.compare_digest(header.encode(), settings.WEBHOOK_SECRET.encode()):
        return HttpResponse(status=403)
    runtime: Runtime = request.scope['state']['runtime']
    try:
        event = Update.model_validate_json(request.body, context={'bot': runtime.bot})
    except ValueError:
        return HttpResponse(status=400)
    try:
        await runtime.dispatcher.feed_update(runtime.bot, event)
    except BusyError:
        return HttpResponse(status=503)
    except TelegramRetryAfter as exc:
        return HttpResponse(status=503, headers={'Retry-After': str(exc.retry_after)})
    except TelegramForbiddenError:
        return HttpResponse(status=204)
    except Exception as exc:  # noqa: BLE001  # report and preserve delivery retries at the HTTP boundary
        await incident(runtime.bot, exc)
        return HttpResponse(status=503)
    return HttpResponse()
