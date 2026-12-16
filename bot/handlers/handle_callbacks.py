# Copyright (c) 2026 Nazar Taran
from typing import TYPE_CHECKING

from aiogram import F, types

from bot import models, router, utils
from bot.types import Log

from .language import accept_language_private
from .menu import edit_menu_private, send_help
from .track import choose_level_private, choose_stem_private

if TYPE_CHECKING:
    from collections.abc import Callable


@router.callback_query(F.message.chat.type == 'private')
@utils.user_handler
@utils.logger_middleware(Log.INLINE_BUTTON)
async def callback_handler_private(message: types.CallbackQuery, user: models.User, **kwargs):
    data = utils.get_callback(message.data or '')
    if data is None:
        return
    func, data = data
    callback_funcs: dict[int, Callable] = {
        utils.CallbackFuncs.MENU: edit_menu_private,
        utils.CallbackFuncs.HELP: send_help,
        utils.CallbackFuncs.LANGUAGE: accept_language_private,
        utils.CallbackFuncs.STEM: choose_stem_private,
        utils.CallbackFuncs.LEVEL: choose_level_private,
    }
    if callback_funcs.get(func):
        await utils.dependency_injection(
            callback_funcs[func],
            message=message.message,
            callback=message,
            user=user,
            data=data,
            **kwargs,
        )
