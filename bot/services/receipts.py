# Copyright (c) 2026 Nazar Taran
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any, override
from uuid import UUID, uuid4

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import TelegramObject, Update
from django.utils.timezone import now

from bot.models import Receipt

LEASE = timedelta(minutes=2)
RETENTION = timedelta(days=2)


class BusyError(Exception):
    pass


async def claim(key: int) -> UUID | None:
    token = uuid4()
    current = now()
    values = {'until': current + LEASE, 'owner': token}
    row, created = await Receipt.objects.aget_or_create(pk=key, defaults=values)
    if created:
        return token
    if row.done:
        return None
    if await Receipt.objects.filter(pk=key, done=False, until__lte=current).aupdate(**values):
        return token
    raise BusyError


class Deduplicate(BaseMiddleware):
    @override
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ):
        if not isinstance(event, Update):
            return await handler(event, data)
        token = await claim(event.update_id)
        if token is None:
            return None
        owned = Receipt.objects.filter(pk=event.update_id, owner=token)
        try:
            result = await handler(event, data)
        except TelegramForbiddenError:
            await owned.aupdate(done=True, until=now() + RETENTION)
            raise
        except TelegramRetryAfter as exc:
            await owned.aupdate(until=now() + timedelta(seconds=exc.retry_after))
            raise
        except Exception:
            await owned.adelete()
            raise
        if not await owned.aupdate(done=True, until=now() + RETENTION):
            raise BusyError
        return result
