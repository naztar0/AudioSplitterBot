# Copyright (c) 2026 Nazar Taran
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.i18n import gettext as _
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.languages import Language
from bot.models.core import User
from bot.models.tracks import Stem
from bot.services.tracks import limits


class PickStem(CallbackData, prefix='stem1'):
    stem: Stem


def menu_keyboard() -> InlineKeyboardMarkup:
    stems = (
        (_('btn_vocals'), Stem.VOCALS),
        (_('btn_voice'), Stem.VOICE),
        (_('btn_drum'), Stem.DRUM),
        (_('btn_bass'), Stem.BASS),
        (_('btn_guitar'), Stem.GUITAR),
        (_('btn_electric_guitar'), Stem.ELECTRIC_GUITAR),
        (_('btn_acoustic_guitar'), Stem.ACOUSTIC_GUITAR),
        (_('btn_piano'), Stem.PIANO),
        (_('btn_synthesizer'), Stem.SYNTHESIZER),
        (_('btn_strings'), Stem.STRINGS),
        (_('btn_wind'), Stem.WIND),
    )
    builder = InlineKeyboardBuilder()
    for text, stem in stems:
        builder.button(text=text, callback_data=PickStem(stem=stem))
    builder.adjust(2, 3, 2)
    builder.row(InlineKeyboardButton(text='­', callback_data='-'))
    row = [InlineKeyboardButton(text=_('btn_help'), callback_data='menu:help')]
    if len(Language) > 1:
        row.append(InlineKeyboardButton(text=_('btn_language'), callback_data='lang:open'))
    builder.row(*row)
    return builder.as_markup()


def back_button() -> InlineKeyboardButton:
    return InlineKeyboardButton(text=_('btn_back'), callback_data='menu:home')


async def edit(message: Message, text: str, markup: InlineKeyboardMarkup) -> None:
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as exc:
        reason = exc.message.lower()
        if 'message is not modified' in reason:
            return
        if "message can't be edited" in reason or 'message to edit not found' in reason:
            await message.answer(text, reply_markup=markup)
            return
        raise


async def show_menu(message: Message, user: User, *, replace: bool = False) -> None:
    if (user.state or user.state_data) and not await user.transition():
        await message.answer(_('unknown_action'))
        return
    if replace:
        await edit(message, _('start_message'), menu_keyboard())
    else:
        await message.answer(_('start_message'), reply_markup=menu_keyboard())


async def start(message: Message, user: User) -> None:
    await show_menu(message, user)


async def home(query: CallbackQuery, user: User) -> None:
    if isinstance(query.message, Message):
        await show_menu(query.message, user, replace=True)


async def help_clicked(query: CallbackQuery) -> None:
    if isinstance(query.message, Message):
        text = _('help_message').format(**limits())
        await edit(query.message, text, InlineKeyboardMarkup(inline_keyboard=[[back_button()]]))


def router() -> Router:
    menu = Router(name='menu')
    menu.message.register(start, CommandStart(), flags={'action': 'menu.start'})
    menu.callback_query.register(home, F.data.in_({'menu:home', '@:2:null'}), flags={'action': 'menu.home'})
    menu.callback_query.register(help_clicked, F.data.in_({'menu:help', '@:3:null'}), flags={'action': 'menu.help'})
    return menu
