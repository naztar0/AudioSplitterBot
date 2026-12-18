# Copyright (c) 2026 Nazar Taran
from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from bot.models import User

from .menu import home, show_menu


async def text(message: Message, user: User) -> None:
    # any other text opens the menu, also when the bot waits for an audio file
    await show_menu(message, user)


async def stale(_query: CallbackQuery) -> None:
    # the callback middleware acknowledges stale buttons without performing an unknown action
    return


def router() -> Router:
    last = Router(name='fallback')
    last.message.register(text, F.text)
    # the stem, level and language buttons of the V1 bot, which chats still have, open the new menu
    last.callback_query.register(home, F.data.startswith('@:'), flags={'action': 'menu.legacy'})
    last.callback_query.register(stale)
    return last
