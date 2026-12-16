# Copyright (c) 2026 Nazar Taran
from collections.abc import Callable
from typing import Any

from aiogram.types import CallbackQuery, Message, TelegramObject, User
from aiogram.utils.i18n import I18n, SimpleI18nMiddleware

from bot import models
from bot.types import Log

from .common import dependency_injection, get_instance


class DBI18nMiddleware(SimpleI18nMiddleware):
    def __init__(
        self,
        i18n: I18n,
        i18n_key: str | None = 'i18n',
        middleware_key: str = 'i18n_middleware',
    ) -> None:
        super().__init__(i18n=i18n, i18n_key=i18n_key, middleware_key=middleware_key)

    async def get_locale(self, event: TelegramObject, data: dict[str, Any]) -> str:
        event_from_user: User | None = data.get('event_from_user')
        if event_from_user is None:
            return self.i18n.default_locale
        try:
            user = await models.User.objects.aget(user_id=event_from_user.id)
            locale = user.language
            if not locale:
                locale = await super().get_locale(event=event, data=data)
                user.language = locale
                await user.asave(update_fields=['language'])
        except models.User.DoesNotExist:
            locale = await super().get_locale(event=event, data=data)
        return locale

    async def set_locale(self, user_id: int, locale: str):
        self.i18n.current_locale = locale
        await models.User.objects.filter(user_id=user_id).aupdate(language=locale)


def user_handler(function: Callable):
    async def decorator(message: Message, i18n: I18n, *args, **kwargs):
        locale = await SimpleI18nMiddleware(i18n).get_locale(message, kwargs)
        user, created = await models.User.objects.aget_or_create(
            user_id=message.from_user.id,
            defaults={
                'user_id': message.from_user.id,
                'username': message.from_user.username,
                'first_name': message.from_user.first_name or '',
                'last_name': message.from_user.last_name or '',
                'language': locale,
            },
        )
        if not created:
            if user.is_banned:
                return None
            user.username = message.from_user.username
            user.first_name = message.from_user.first_name or ''
            user.last_name = message.from_user.last_name or ''
            # save only the profile fields, a full save would overwrite concurrent changes of other fields
            await user.asave(update_fields=['username', 'first_name', 'last_name'])
        kwargs.update(user=user, created=created, message=message, i18n=i18n)
        return await dependency_injection(function, *args, **kwargs)

    return decorator


def logger_middleware(log_type: Log, content: str | None = None):
    def wrapper(function: Callable):
        # message: the callback query itself for Log.INLINE_BUTTON
        async def decorator(message: Message | CallbackQuery, *args, **kwargs):
            type_ = kwargs.get('log_type', log_type)
            user = kwargs.get('user') or get_instance(args, models.User)
            button = None
            if type_ == Log.INLINE_BUTTON:
                callback = get_instance(args, CallbackQuery) or kwargs.get('callback') or message
                if callback.message.reply_markup:
                    key = callback.message.reply_markup.model_dump(include={'inline_keyboard'})['inline_keyboard']
                    button = next(
                        (
                            res[0]
                            for res in (
                                [button['text'] for button in row if button.get('callback_data') == callback.data]
                                for row in key
                            )
                            if res
                        ),
                        None,
                    )
            await models.Log.objects.acreate(user=user, type=type_, content=content or button or message.text)
            return await dependency_injection(function, *args, message=message, **kwargs)

        return decorator

    return wrapper


__all__ = ['DBI18nMiddleware', 'logger_middleware', 'user_handler']
