# Copyright (c) 2026 Nazar Taran
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramNetworkError
from aiogram.methods import SendAudio
from django.test import TestCase
from django.utils.timezone import now

from bot.models import Delivery, Track, User
from bot.models.tracks import Status
from bot.runtime import translations
from bot.services import splitting
from bot.services.audio import SplitError
from bot.services.lalalai import CaptchaError
from bot.services.outbox import deliver
from bot.services.tracks import MAX_ATTEMPTS, claim

METHOD = SendAudio(chat_id=1, audio='file')


class SplittingTests(TestCase):
    def setUp(self):
        self.i18n = translations()
        self.bot = AsyncMock(spec=Bot)
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.result = splitting.Result(folder / 'stem.mp3', folder / 'rest.mp3', 150)
        self.split = self.enterContext(patch.object(splitting, 'split', AsyncMock(return_value=self.result)))
        self.user = User.objects.create(user_id=1, language='uk')
        self.track = Track.objects.create(user=self.user, message_id=1, file_id='file', title='Song', stem='bass')

    async def run_next(self) -> bool:
        return await splitting.split_next(self.bot, self.i18n)

    async def test_sends_both_results(self):
        self.assertTrue(await self.run_next())
        self.assertEqual(self.bot.download.await_args.args[0], 'file')
        sent = [x.kwargs for x in self.bot.send_audio.await_args_list]
        captions = [self.i18n.gettext(x, locale='uk') for x in ('result_stem', 'result_no_stem')]
        self.assertEqual([x['caption'] for x in sent], captions)
        self.assertEqual({(x['title'], x['duration']) for x in sent}, {('Song', 150)})
        await self.track.arefresh_from_db()
        self.assertEqual(self.track.status, Status.DONE)
        self.assertFalse(await self.run_next())

    async def test_passing_failures_are_retried(self):
        self.split.side_effect = CaptchaError
        for attempt in range(1, MAX_ATTEMPTS):
            with self.assertLogs('bot.services.splitting', 'WARNING'):
                self.assertTrue(await self.run_next())
            await self.track.arefresh_from_db()
            self.assertEqual((self.track.status, self.track.attempts), (Status.QUEUED, attempt))
            self.assertFalse(await self.run_next())  # not due yet
            await Track.objects.aupdate(due=now())
        with self.assertRaises(CaptchaError):
            await self.run_next()
        await self.track.arefresh_from_db()
        self.assertEqual(self.track.status, Status.FAILED)
        self.assertEqual(await Delivery.objects.acount(), 1)

    async def test_lasting_failure_tells_the_user(self):
        self.split.side_effect = SplitError
        with self.assertRaises(SplitError):
            await self.run_next()
        await self.track.arefresh_from_db()
        self.assertEqual((self.track.status, self.track.attempts), (Status.FAILED, 1))
        self.assertTrue(await deliver(self.bot, self.i18n))
        self.assertEqual(self.bot.send_message.await_args.args, (1, self.i18n.gettext('error_processing', locale='uk')))

    async def test_blocked_bot(self):
        self.bot.send_audio.side_effect = TelegramForbiddenError(method=METHOD, message='blocked')
        self.assertTrue(await self.run_next())
        await self.track.arefresh_from_db()
        self.assertEqual(self.track.status, Status.FAILED)
        self.assertFalse(await Delivery.objects.aexists())

    async def test_sending_is_retried_without_splitting_again(self):
        self.bot.send_audio.side_effect = [TelegramNetworkError(method=METHOD, message='reset'), None, None]
        with patch.object(splitting.asyncio, 'sleep', AsyncMock()), self.assertLogs('bot.services.splitting'):
            self.assertTrue(await self.run_next())
        self.split.assert_awaited_once()
        self.assertEqual(self.bot.send_audio.await_count, 3)

    async def test_track_of_a_killed_worker(self):
        for attempt in range(1, MAX_ATTEMPTS + 1):
            track = await claim()
            self.assertEqual(track and track.attempts, attempt)
            self.assertIsNone(await claim())
            await Track.objects.aupdate(due=now())
        self.assertIsNone(await claim())
        await self.track.arefresh_from_db()
        self.assertEqual(self.track.status, Status.FAILED)
        self.assertEqual((await Delivery.objects.aget()).message_id, 'error_processing')

    async def test_claim_is_renewed(self):
        track = await claim()
        if track is None:
            self.fail('nothing to claim')
        # the real function would close the connection that holds the transaction of this test
        with patch.multiple(splitting, RENEW_SECONDS=0.01, close_old_connections=lambda: None):
            async with splitting.keep_claim(track):
                await Track.objects.aupdate(due=now())
                await asyncio.sleep(0.2)
        self.assertIsNone(await claim())

    async def test_lost_claim_changes_nothing(self):
        other = uuid4()

        async def lose(*_args):
            await Track.objects.aupdate(owner=other)
            raise SplitError

        self.split.side_effect = lose
        with self.assertRaises(SplitError):
            await self.run_next()
        await self.track.arefresh_from_db()
        self.assertEqual((self.track.status, self.track.owner), (Status.PROCESSING, other))
        self.assertFalse(await Delivery.objects.aexists())
