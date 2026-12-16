# Copyright (c) 2026 Nazar Taran
import json
import typing
from collections.abc import Callable
from contextlib import suppress

from aiogram.exceptions import TelegramAPIError
from aiogram.filters import callback_data
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from aiogram.utils.i18n import gettext
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from pydantic import ValidationError

from bot.types import LANGUAGE_NAMES, Language, Level, Stem

from .common import ButtonSet, CallbackFuncs


class CallbackData(callback_data.CallbackData, prefix='@'):
    func: int | None
    value: str | None


class Keyboard:
    # args: what the button set needs (a callback value, a URL, a list of items...)
    @typing.overload
    def __new__(
        cls,
        btn_set: typing.Literal[ButtonSet.REMOVE],
        args: object = None,
        row_width: int = 1,
        gt: Callable[[str], str] | None = None,
    ) -> ReplyKeyboardRemove: ...

    @typing.overload
    def __new__(
        cls,
        btn_set: typing.Literal[ButtonSet.BACK, ButtonSet.INL],
        args: object = None,
        row_width: int = 1,
        gt: Callable[[str], str] | None = None,
    ) -> ReplyKeyboardMarkup: ...

    @typing.overload
    def __new__(
        cls,
        btn_set: ButtonSet,
        args: object = None,
        row_width: int = 1,
        gt: Callable[[str], str] | None = None,
    ) -> InlineKeyboardMarkup: ...

    def __new__(
        cls,
        btn_set: ButtonSet,
        args: object = None,
        row_width: int = 1,
        gt: Callable[[str], str] | None = None,
    ) -> InlineKeyboardMarkup | ReplyKeyboardMarkup | ReplyKeyboardRemove:
        _ = gt or gettext
        if btn_set == ButtonSet.REMOVE:
            return ReplyKeyboardRemove()

        if btn_set.value > ButtonSet.INL.value:  # ButtonSet is a plain Enum, its members are not orderable
            builder: typing.Any = InlineKeyboardBuilder()
        else:
            builder: typing.Any = ReplyKeyboardBuilder()

        match btn_set:
            case ButtonSet.BACK:
                builder.add(KeyboardButton(text=_('btn_back_reply')))

            case ButtonSet.INL_MENU:
                row_width = 2
                stems = (
                    (_('btn_vocals'), Stem.VOCALS),
                    (_('btn_voice'), Stem.VOICE),
                    (_('btn_drum'), Stem.DRUM),
                    (_('btn_bass'), Stem.BASS),
                    (_('btn_electric_guitar'), Stem.ELECTRIC_GUITAR),
                    (_('btn_acoustic_guitar'), Stem.ACOUSTIC_GUITAR),
                    (_('btn_piano'), Stem.PIANO),
                    (_('btn_synthesizer'), Stem.SYNTHESIZER),
                    (_('btn_strings'), Stem.STRINGS),
                    (_('btn_wind'), Stem.WIND),
                )
                builder.add(
                    *(
                        InlineKeyboardButton(text=text, callback_data=set_callback(CallbackFuncs.STEM, stem))
                        for text, stem in stems
                    )
                )
                builder.add(InlineKeyboardButton(text=_('btn_help'), callback_data=set_callback(CallbackFuncs.HELP)))
                if len(Language) > 1:
                    builder.add(
                        InlineKeyboardButton(text=_('btn_language'), callback_data=set_callback(CallbackFuncs.LANGUAGE))
                    )

            case ButtonSet.INL_BACK:
                # args: the screen the button goes back to, the menu by default
                back_to = args if isinstance(args, CallbackFuncs) else CallbackFuncs.MENU
                builder.add(InlineKeyboardButton(text=_('btn_back'), callback_data=set_callback(back_to)))

            case ButtonSet.INL_LANGUAGE:
                row_width = 2
                builder.add(
                    *(
                        InlineKeyboardButton(
                            text=LANGUAGE_NAMES[x], callback_data=set_callback(CallbackFuncs.LANGUAGE, x)
                        )
                        for x in Language
                    )
                )
                builder.add(InlineKeyboardButton(text=_('btn_back'), callback_data=set_callback(CallbackFuncs.MENU)))

            case ButtonSet.INL_LEVEL:
                levels = (
                    (_('btn_level_low'), Level.LOW),
                    (_('btn_level_middle'), Level.MIDDLE),
                    (_('btn_level_high'), Level.HIGH),
                )
                builder.add(
                    *(
                        InlineKeyboardButton(text=text, callback_data=set_callback(CallbackFuncs.LEVEL, level))
                        for text, level in levels
                    )
                )
                builder.add(InlineKeyboardButton(text=_('btn_back'), callback_data=set_callback(CallbackFuncs.MENU)))

        # noinspection PyArgumentList
        return builder.adjust(row_width, repeat=True).as_markup(resize_keyboard=True)


def set_callback(func: int, data: object = None):
    return CallbackData(func=func, value=json.dumps(data, separators=(',', ':'))).pack()


def get_callback(data: str):
    try:
        cd = CallbackData.unpack(data)
    except (ValueError, TypeError):
        return None
    if cd.value is None or cd.func is None:
        return None
    return cd.func, json.loads(cd.value)


async def edit_message(message: Message, text: str, **kwargs):
    try:
        return await message.edit_text(text, **kwargs)
    except (TelegramAPIError, ValidationError):
        with suppress(TelegramAPIError):
            await message.delete()
        return await message.answer(text, **kwargs)


__all__ = [
    'ButtonSet',
    'Keyboard',
    'edit_message',
    'get_callback',
    'set_callback',
]
