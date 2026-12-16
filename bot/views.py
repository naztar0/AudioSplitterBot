# Copyright (c) 2026 Nazar Taran
import hmac
import logging
from contextlib import suppress

from aiogram.types import Update
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import OperationalError, connection
from django.http import HttpRequest, HttpResponse
from django.views.decorators.csrf import csrf_exempt

from bot import (
    bot,
    dp,
    handlers,  # noqa: F401  # registers the handlers on the router
)
from bot.utils import send_error_notification_message

CHAT_LOCK_TIMEOUT_SECONDS = 30

logger = logging.getLogger(__name__)


def _get_chat_id(update_obj: Update) -> int | None:
    with suppress(Exception):
        event = update_obj.event
        chat = getattr(event, 'chat', None) or getattr(getattr(event, 'message', None), 'chat', None)
        return chat.id
    return None


def _acquire_lock(key: int) -> bool:
    # PostgreSQL advisory lock: held by the DB session (so it's released even if the worker dies)
    # and scoped to the database; lock_timeout makes waiting for it give up after a while
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('lock_timeout', %s, false)", [f'{CHAT_LOCK_TIMEOUT_SECONDS}s'])
        try:
            cursor.execute('SELECT pg_advisory_lock(%s)', [key])
        except OperationalError:
            return False
        else:
            return True
        finally:
            cursor.execute('RESET lock_timeout')


def _release_lock(key: int):
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_unlock(%s)', [key])


@csrf_exempt
async def update(request: HttpRequest):
    secret = request.headers.get('X-Telegram-Bot-Api-Secret-Token', '')
    if not hmac.compare_digest(secret.encode(), settings.WEBHOOK_SECRET.encode()):
        return HttpResponse(status=403)
    try:
        update_json = Update.model_validate_json(request.body.decode())
    except ValueError:
        return HttpResponse(b'JSON decode error', status=400)

    # updates of one chat are processed one by one (across all workers), otherwise concurrent updates
    # work with stale copies of the same rows and overwrite each other's changes
    chat_id, locked = _get_chat_id(update_json), False
    if chat_id is not None:
        locked = await sync_to_async(_acquire_lock)(chat_id)
        if not locked:
            logger.warning('Chat %s lock timeout, processing the update without it', chat_id)
    try:
        await dp.feed_update(bot, update_json)
    except Exception:
        logger.exception('Update processing failed')
        with suppress(Exception):
            await send_error_notification_message()
    finally:
        if locked and chat_id is not None:  # locked implies a chat
            with suppress(Exception):
                await sync_to_async(_release_lock)(chat_id)
    return HttpResponse()
