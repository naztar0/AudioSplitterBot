# Copyright (c) 2026 Nazar Taran
from aiogram import F, types
from aiogram.filters import Command, CommandStart

from bot import models, router, utils
from bot.types import Log

from .language import send_change_language_private
from .menu import send_menu_private


@router.message(CommandStart(), F.chat.type == 'private')
@utils.user_handler
@utils.logger_middleware(Log.COMMAND)
async def start_handler_private(message: types.Message, user: models.User):
    await send_menu_private(message, user)


@router.message(Command('language'), F.chat.type == 'private')
@utils.user_handler
@utils.logger_middleware(Log.COMMAND)
async def language_handler_private(message: types.Message):
    await send_change_language_private(message)
