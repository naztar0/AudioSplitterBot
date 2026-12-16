# Copyright (c) 2026 Nazar Taran
import asyncio
import sys
from typing import override

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser

from bot import (
    bot,
    dp,
    handlers,  # noqa: F401  # registers the handlers on the router
)


class Command(BaseCommand):
    @override
    def add_arguments(self, parser: CommandParser):
        parser.add_argument('--lp', action='store_true')

    @override
    def handle(self, *args, **options):
        # a single event loop for all calls: the bot session is bound to the loop it was created in
        asyncio.run(self.start(options['lp']))

    @staticmethod
    async def start(lp: bool) -> None:
        # aiogram 3 has no skip_updates, pending updates are dropped here instead
        await bot.delete_webhook(drop_pending_updates=lp)
        if lp:
            await dp.start_polling(bot)
        else:
            # allowed_updates: some update types (chat_member...) are not delivered unless requested explicitly
            await bot.set_webhook(
                settings.WEBHOOK_URL,
                secret_token=settings.WEBHOOK_SECRET,
                allowed_updates=dp.resolve_used_update_types(),
            )
            sys.stdout.write(f'{await bot.get_webhook_info()}\n')
            await bot.session.close()
