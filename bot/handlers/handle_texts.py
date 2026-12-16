# Copyright (c) 2026 Nazar Taran
from typing import TYPE_CHECKING

from aiogram import F, types

from bot import models, router
from bot.utils import States, dependency_injection, user_handler

from .menu import send_menu_private

if TYPE_CHECKING:
    from collections.abc import Callable


@router.message(F.text, F.chat.type == 'private')
@user_handler
async def distribute_state_text_handler_private(message: types.Message, user: models.User, **kwargs):
    if not user.state:
        await main_text_handler_private(message, user)
        return
    # a state that waits for text and the function that takes it
    state_funcs: dict[States, Callable] = {}
    if state_funcs.get(States(user.state)):
        await dependency_injection(state_funcs[States(user.state)], message=message, user=user, **kwargs)
    else:
        await main_text_handler_private(message, user)


async def main_text_handler_private(message: types.Message, user: models.User):
    # any other text opens the menu, so a user who is lost or waited too long can start over
    await send_menu_private(message, user)
