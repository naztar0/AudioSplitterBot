# Copyright (c) 2026 Nazar Taran
import logging
from typing import cast

from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.callback_answer import CallbackAnswerMiddleware
from aiogram.utils.i18n import I18n
from django.conf import settings

from bot.misc import locales_dir

logging.basicConfig(level=settings.LOG_LEVEL)

storage = MemoryStorage()

try:
    i18n = I18n(path=locales_dir, default_locale='en', domain='bot')
except RuntimeError:
    i18n = cast('I18n', ...)  # compile-time stub, before compilemessages there are no .mo files

router = Router()
router.callback_query.middleware(CallbackAnswerMiddleware())

dp = Dispatcher(storage=storage)
dp.include_router(router)

bot = Bot(settings.TG_TOKEN, default=DefaultBotProperties(parse_mode='Markdown', link_preview_is_disabled=True))
