# Copyright (c) 2026 Nazar Taran
from typing import TYPE_CHECKING

from aiogram import F, types

from bot import models, router, utils
from bot.types import Log

from .menu import send_menu_private
from .track import accept_audio_private

if TYPE_CHECKING:
    from collections.abc import Callable


@router.message(F.audio, F.chat.type == 'private')
@utils.user_handler
@utils.logger_middleware(Log.MEDIA)
async def distribute_state_audio_handler_private(message: types.Message, user: models.User, **kwargs):
    # a state that waits for an audio file and the function that takes it
    state_funcs: dict[utils.States, Callable] = {
        utils.States.AUDIO: accept_audio_private,
    }
    if user.state and state_funcs.get(utils.States(user.state)):
        await utils.dependency_injection(state_funcs[utils.States(user.state)], message=message, user=user, **kwargs)
    else:
        await send_menu_private(message, user)
