# Copyright (c) 2026 Nazar Taran
import logging
import re
from dataclasses import dataclass
from uuid import uuid4

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.utils.callback_answer import CallbackAnswerMiddleware
from aiogram.utils.i18n import I18n
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from app.languages import LANGUAGE_NAMES
from bot.handlers import fallback, language, menu, tracks
from bot.middleware import ActionLog, UserContext
from bot.services.receipts import Deduplicate

logger = logging.getLogger(__name__)


def validate_webhook() -> None:
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,256}', settings.WEBHOOK_SECRET) or not settings.WEBHOOK_PATH:
        msg = 'Configure WEBHOOK_SECRET and WEBHOOK_BASE_PATH before serving updates'
        raise ImproperlyConfigured(msg)


def translations() -> I18n:
    i18n = I18n(path=settings.BASE_DIR / 'bot' / 'locale', default_locale='en', domain='bot')
    missing = set(LANGUAGE_NAMES) - set(i18n.available_locales)
    if missing:
        msg = f'Missing compiled catalogs {sorted(missing)}'
        raise ImproperlyConfigured(msg)
    for code, catalog in i18n.locales.items():
        if code != 'en':
            catalog.add_fallback(i18n.locales['en'])
    return i18n


def make_bot() -> Bot:
    return Bot(
        settings.TG_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True)
    )


def build_dispatcher(i18n: I18n) -> Dispatcher:
    dp = Dispatcher(disable_fsm=True)
    dp.update.outer_middleware(Deduplicate())
    root = Router(name='private')
    root.message.filter(F.chat.type == 'private')
    root.callback_query.filter(F.message.chat.type == 'private')
    root.callback_query.middleware(CallbackAnswerMiddleware())
    # private child routers can filter on persisted state before handler selection
    private = Router(name='features')
    private.message.outer_middleware(UserContext(i18n))
    private.callback_query.middleware(UserContext(i18n))
    private.message.middleware(ActionLog())
    private.callback_query.middleware(ActionLog())
    root.include_router(private)
    private.include_routers(menu.router(), language.router(), tracks.router(), fallback.router())
    dp.include_router(root)
    return dp


@dataclass
class Runtime:
    bot: Bot
    dispatcher: Dispatcher


async def incident(bot: Bot, exc: Exception) -> None:
    key = uuid4().hex[:12]
    logger.error('Incident %s', key, exc_info=exc)
    chat = settings.ERRORS_CHAT_ID or next(iter(settings.DEVS), None)
    if chat:
        try:
            await bot.send_message(
                chat_id=chat,
                text=f'{key} {type(exc).__name__}',
                parse_mode=None,
                message_thread_id=(settings.ERRORS_CHAT_THREAD_ID or None) if settings.ERRORS_CHAT_ID else None,
                request_timeout=3,
            )
        except (TelegramAPIError, TimeoutError):
            logger.warning('Could not send incident %s', key)
