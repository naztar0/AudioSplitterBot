# Copyright (c) 2026 Nazar Taran
import asyncio
from typing import override

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from bot.runtime import build_dispatcher, make_bot, translations, validate_webhook


class Command(BaseCommand):
    @override
    def add_arguments(self, parser: CommandParser):
        parser.add_argument('--lp', action='store_true')

    @override
    def handle(self, *args, **options):
        asyncio.run(self.start(options['lp']))

    async def start(self, polling: bool) -> None:
        dp = build_dispatcher(translations())
        async with make_bot() as bot:
            if polling:
                await bot.delete_webhook(drop_pending_updates=False)
                await dp.start_polling(bot, close_bot_session=False, handle_as_tasks=False)
                return
            validate_webhook()
            if settings.WEBHOOK_DOMAIN in ('', 'localhost', 'example.com'):
                msg = 'Configure WEBHOOK_DOMAIN for registration'
                raise CommandError(msg)
            await bot.set_webhook(
                settings.WEBHOOK_URL,
                secret_token=settings.WEBHOOK_SECRET,
                allowed_updates=dp.resolve_used_update_types(),
            )
            self.stdout.write('Webhook registered')
