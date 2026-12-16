# Copyright (c) 2026 Nazar Taran
from bot import i18n, router
from bot.utils.middlewares import DBI18nMiddleware

from .handle_callbacks import callback_handler_private
from .handle_commands import language_handler_private, start_handler_private
from .handle_media import distribute_state_audio_handler_private
from .handle_texts import distribute_state_text_handler_private

DBI18nMiddleware(i18n=i18n).setup(router)

# importing the package registers these handlers on the router
__all__ = [
    'callback_handler_private',
    'distribute_state_audio_handler_private',
    'distribute_state_text_handler_private',
    'language_handler_private',
    'start_handler_private',
]
