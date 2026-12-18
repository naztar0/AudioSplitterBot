# Copyright (c) 2026 Nazar Taran
import logging
from collections.abc import Awaitable, Callable
from typing import Any, override

from aiogram import BaseMiddleware
from aiogram.dispatcher.flags import get_flag
from aiogram.types import CallbackQuery, Message, TelegramObject
from aiogram.utils.i18n import I18n, SimpleI18nMiddleware
from django.db import DatabaseError

from bot.models import Log
from bot.services.users import load_user

logger = logging.getLogger(__name__)
Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


class UserContext(BaseMiddleware):
    def __init__(self, i18n: I18n):
        self.i18n = i18n
        self.detect = SimpleI18nMiddleware(i18n)

    @override
    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        actor = data.get('event_from_user')
        if actor is None or actor.is_bot:
            return None
        locale = await self.detect.get_locale(event, data)
        user, created = await load_user(actor.id, actor.username, actor.first_name, actor.last_name or '', locale)
        if user.is_banned:
            return None
        data.update(user=user, created=created, i18n=self.i18n)
        language = user.language if user.language in self.i18n.available_locales else 'en'
        with self.i18n.context(), self.i18n.use_locale(language):
            return await handler(event, data)


class ActionLog(BaseMiddleware):
    @override
    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        action = get_flag(data, 'action')
        if action and 'user' in data:
            if isinstance(event, CallbackQuery):
                kind = Log.Kind.BUTTON
            elif isinstance(event, Message) and event.audio:
                kind = Log.Kind.MEDIA
            else:
                kind = Log.Kind.COMMAND
            try:
                await Log.objects.acreate(user=data['user'], type=kind, content=action)
            except DatabaseError:
                logger.exception('Could not log %s', action)
        return await handler(event, data)
