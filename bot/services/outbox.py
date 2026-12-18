# Copyright (c) 2026 Nazar Taran
from datetime import timedelta
from uuid import uuid4

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError, TelegramRetryAfter
from aiogram.utils.i18n import I18n
from asgiref.sync import sync_to_async
from django.db import transaction
from django.utils.timezone import now

from bot.models import Delivery, User

MAX_ATTEMPTS = 6


@sync_to_async
@transaction.atomic
def claim() -> Delivery | None:
    job = (
        Delivery.objects.select_for_update(skip_locked=True)
        .filter(finished=None, due__lte=now())
        .order_by('due', 'pk')
        .first()
    )
    if job is None:
        return None
    if job.attempts >= MAX_ATTEMPTS:
        job.failed = True
        job.finished = now()
        job.save(update_fields=['failed', 'finished'])
        return None
    job.attempts += 1
    job.owner = uuid4()
    job.due = now() + timedelta(minutes=2)
    job.save(update_fields=['owner', 'attempts', 'due'])
    return job


async def deliver(bot: Bot, i18n: I18n) -> bool:
    job = await claim()
    if job is None:
        return False
    owned = Delivery.objects.filter(pk=job.pk, owner=job.owner)
    recipient = await User.objects.aget(pk=job.recipient_id)
    locale = recipient.language if recipient.language in i18n.locales else 'en'
    body = i18n.gettext(job.message_id, locale=locale)
    if recipient.is_banned or body == job.message_id:
        await owned.aupdate(finished=now(), failed=True)
        return True
    try:
        await bot.send_message(recipient.pk, body, request_timeout=30)
    except (TelegramForbiddenError, TelegramBadRequest):
        await owned.aupdate(finished=now(), failed=True)
    except (TelegramRetryAfter, TelegramNetworkError, TimeoutError) as exc:
        delay = exc.retry_after if isinstance(exc, TelegramRetryAfter) else 2**job.attempts
        if job.attempts >= MAX_ATTEMPTS:
            await owned.aupdate(finished=now(), failed=True)
        else:
            await owned.aupdate(due=now() + timedelta(seconds=delay))
    else:
        await owned.aupdate(finished=now())
    return True
