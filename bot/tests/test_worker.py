# Copyright (c) 2026 Nazar Taran
from unittest.mock import AsyncMock

from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import SendMessage
from django.contrib import admin
from django.test import TestCase
from django.utils.timezone import now

from bot.models import Delivery, User
from bot.runtime import translations
from bot.services.outbox import claim, deliver


class WorkerTests(TestCase):
    def test_failure_visibility(self):
        config = admin.site._registry[Delivery]
        self.assertIn('failed', config.list_display)
        self.assertIn('finished', config.readonly_fields)

    async def test_recover_expired_lease(self):
        actor = await User.objects.acreate(user_id=1)
        item = await Delivery.objects.acreate(key='one', recipient=actor, message_id='help_message')
        self.assertIsNotNone(await claim())
        self.assertIsNone(await claim())
        await Delivery.objects.aupdate(due=now())
        client = AsyncMock(spec=Bot)
        self.assertTrue(await deliver(client, translations()))
        client.send_message.assert_awaited_once()
        await item.arefresh_from_db()
        self.assertIsNotNone(item.finished)
        self.assertFalse(item.failed)
        self.assertFalse(await deliver(client, translations()))

    async def test_deferred_send(self):
        actor = await User.objects.acreate(user_id=1)
        item = await Delivery.objects.acreate(key='two', recipient=actor, message_id='help_message')
        client = AsyncMock(spec=Bot)
        client.send_message.side_effect = TelegramRetryAfter(
            method=SendMessage(chat_id=1, text='a'), message='wait', retry_after=60
        )
        await deliver(client, translations())
        await item.arefresh_from_db()
        self.assertGreater(item.due, now())
        self.assertIsNone(item.finished)
