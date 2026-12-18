# Copyright (c) 2026 Nazar Taran
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.i18n import I18n
from aiogram.utils.i18n import gettext as _
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.languages import LANGUAGE_NAMES, Language
from bot.models import User

from .menu import back_button, edit, show_menu


class PickLanguage(CallbackData, prefix='lang1'):
    code: Language


def keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for code in Language:
        builder.button(text=LANGUAGE_NAMES[code], callback_data=PickLanguage(code=code))
    builder.adjust(2)
    builder.row(back_button())
    return builder.as_markup()


async def language(message: Message) -> None:
    await message.answer(_('select_language'), reply_markup=keyboard())


async def picker(query: CallbackQuery) -> None:
    if isinstance(query.message, Message):
        await edit(query.message, _('select_language'), keyboard())


async def choose(query: CallbackQuery, callback_data: PickLanguage, user: User, i18n: I18n) -> None:
    if not isinstance(query.message, Message):
        return
    if user.language != callback_data.code:
        user.language = callback_data.code
        await user.asave(update_fields=['language'])
    with i18n.use_locale(user.language):
        await show_menu(query.message, user, replace=True)


def router() -> Router:
    feature = Router(name='language')
    feature.message.register(language, Command('language'), flags={'action': 'language.command'})
    feature.callback_query.register(picker, F.data.in_({'lang:open', '@:4:null'}), flags={'action': 'language.open'})
    # v1 language choices reopen a fresh picker without evaluating untrusted JSON
    feature.callback_query.register(picker, F.data.startswith('@:4:"'), flags={'action': 'language.legacy'})
    feature.callback_query.register(choose, PickLanguage.filter(), flags={'action': 'language.choose'})
    return feature
