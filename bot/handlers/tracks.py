# Copyright (c) 2026 Nazar Taran
from aiogram import F, Router
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.i18n import gettext as _
from aiogram.utils.keyboard import InlineKeyboardBuilder
from django.conf import settings

from bot.models import User
from bot.models.tracks import Level, Stem
from bot.services.lalalai import Options
from bot.services.tracks import AWAIT_AUDIO, Submission, limits, submit

from .menu import PickStem, back_button, edit, show_menu

TITLE_LENGTH = 256


class PickLevel(CallbackData, prefix='level1'):
    level: Level


class PickDereverb(CallbackData, prefix='echo1'):
    level: Level
    dereverb: bool


def level_keyboard() -> InlineKeyboardMarkup:
    levels = (
        (_('btn_level_low'), Level.LOW),
        (_('btn_level_middle'), Level.MIDDLE),
        (_('btn_level_high'), Level.HIGH),
    )
    builder = InlineKeyboardBuilder()
    for text, level in levels:
        builder.button(text=text, callback_data=PickLevel(level=level))
    builder.adjust(1)
    builder.row(back_button())
    return builder.as_markup()


def dereverb_keyboard(level: Level) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for text, dereverb in ((_('btn_dereverb_on'), True), (_('btn_dereverb_off'), False)):
        builder.button(text=text, callback_data=PickDereverb(level=level, dereverb=dereverb))
    builder.adjust(1)
    to_levels = PickStem(stem=Stem.VOICE).pack()
    builder.row(InlineKeyboardButton(text=_('btn_back'), callback_data=to_levels))
    return builder.as_markup()


async def ask_audio(message: Message, user: User, options: Options) -> None:
    choice = {'stem': options.stem.value, 'level': options.level.value, 'dereverb': options.dereverb}
    if not await user.transition(AWAIT_AUDIO, choice):
        await message.answer(_('unknown_action'))
        return
    await edit(message, _('send_audiofile'), InlineKeyboardMarkup(inline_keyboard=[[back_button()]]))


async def choose_stem(query: CallbackQuery, callback_data: PickStem, user: User) -> None:
    if not isinstance(query.message, Message):
        return
    if callback_data.stem == Stem.VOICE:
        await edit(query.message, _('choose_level'), level_keyboard())
    else:
        await ask_audio(query.message, user, Options(callback_data.stem))


async def choose_level(query: CallbackQuery, callback_data: PickLevel) -> None:
    if isinstance(query.message, Message):
        await edit(query.message, _('choose_dereverb'), dereverb_keyboard(callback_data.level))


async def choose_dereverb(query: CallbackQuery, callback_data: PickDereverb, user: User) -> None:
    if isinstance(query.message, Message):
        await ask_audio(query.message, user, Options(Stem.VOICE, callback_data.level, callback_data.dereverb))


async def accept_audio(message: Message, user: User) -> None:
    audio = message.audio
    if audio is None:
        return
    if user.state == AWAIT_AUDIO:
        problem = None
        if (audio.file_size or 0) > settings.MAX_FILE_SIZE:
            problem = _('file_too_big')
        elif audio.duration > settings.MAX_AUDIO_DURATION:
            problem = _('file_too_long')
        elif audio.duration < settings.MIN_AUDIO_DURATION:
            problem = _('file_too_short')
        if problem:
            await message.reply(problem.format(**limits()))
            return
    title = audio.title or audio.file_name or str(int(message.date.timestamp()))
    result = await submit(user.pk, message.message_id, audio.file_id, title[:TITLE_LENGTH])
    if result == Submission.QUEUED:
        await message.answer(_('processing'))
    elif result == Submission.LIMIT:
        await message.answer(_('max_processes').format(**limits()))
    else:
        await show_menu(message, user)


def router() -> Router:
    feature = Router(name='tracks')
    feature.callback_query.register(choose_stem, PickStem.filter(), flags={'action': 'track.stem'})
    feature.callback_query.register(choose_level, PickLevel.filter(), flags={'action': 'track.level'})
    feature.callback_query.register(choose_dereverb, PickDereverb.filter(), flags={'action': 'track.dereverb'})
    feature.message.register(accept_audio, F.audio, flags={'action': 'track.audio'})
    return feature
