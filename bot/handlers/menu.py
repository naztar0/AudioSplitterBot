# Copyright (c) 2026 Nazar Taran
from aiogram import types
from aiogram.utils.i18n import gettext as _

from bot import models
from bot.utils import ButtonSet, Keyboard, edit_message, format_limits


async def send_menu_private(message: types.Message, user: models.User):
    await user.reset_state()
    await message.answer(_('start_message'), reply_markup=Keyboard(ButtonSet.INL_MENU))


async def edit_menu_private(message: types.Message, user: models.User):
    await user.reset_state()
    await edit_message(message, _('start_message'), reply_markup=Keyboard(ButtonSet.INL_MENU))


async def send_help(message: types.Message):
    await edit_message(message, _('help_message').format(**format_limits()), reply_markup=Keyboard(ButtonSet.INL_BACK))
