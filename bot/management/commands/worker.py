# Copyright (c) 2026 Nazar Taran
import asyncio
from collections.abc import Awaitable, Callable
from typing import override

from aiogram import Bot
from aiogram.utils.i18n import I18n
from asgiref.sync import sync_to_async
from django.core.management.base import BaseCommand, CommandParser
from django.db import close_old_connections

from bot.runtime import incident, make_bot, translations
from bot.services.outbox import deliver
from bot.services.splitting import split_next

# does one item of work and returns False if there was none
Job = Callable[[Bot, I18n], Awaitable[bool]]


class Command(BaseCommand):
    @override
    def add_arguments(self, parser: CommandParser):
        parser.add_argument('--once', action='store_true')

    @override
    def handle(self, *args, **options):
        asyncio.run(self.run_worker(options['once']))

    async def run_worker(self, once: bool) -> None:
        i18n = translations()
        async with make_bot() as bot:
            # side by side: a track takes minutes, and the messages shouldn't wait for it
            await asyncio.gather(*(self.repeat(job, bot, i18n, once) for job in (deliver, split_next)))

    async def repeat(self, job: Job, bot: Bot, i18n: I18n, once: bool) -> None:
        while True:
            try:
                await sync_to_async(close_old_connections)()
                found = await job(bot, i18n)
            except Exception as exc:
                if once:
                    raise
                await incident(bot, exc)
                found = False
            if once:
                return
            if not found:
                await asyncio.sleep(2)
