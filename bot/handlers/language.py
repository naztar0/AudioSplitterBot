# Copyright (c) 2026 Nazar Taran
from aiogram import types
from aiogram.utils.i18n import gettext as _

from bot import models
from bot.types import Language
from bot.utils import ButtonSet, DBI18nMiddleware, Keyboard, edit_message

from .menu import edit_menu_private


async def send_change_language_private(message: types.Message):
    await message.answer(_('select_language'), reply_markup=Keyboard(ButtonSet.INL_LANGUAGE))


async def accept_language_private(
    message: types.Message, user: models.User, i18n_middleware: DBI18nMiddleware, data: str | None
):
    # the button without a value opens the picker, the picker's buttons carry the language
    if not data or data not in tuple(Language):
        await edit_message(message, _('select_language'), reply_markup=Keyboard(ButtonSet.INL_LANGUAGE))
        return
    user.language = data
    await i18n_middleware.set_locale(user.user_id, data)
    await edit_menu_private(message, user)
