# Copyright (c) 2026 Nazar Taran
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from asgiref.sync import async_to_sync
from django.db import connection, connections
from django.test import TransactionTestCase, override_settings

from bot.models import Track, User
from bot.services import tracks
from bot.services.receipts import BusyError, claim


@skipUnless(connection.vendor == 'postgresql', 'requires independent PostgreSQL sessions')
class ConcurrentTests(TransactionTestCase):
    def test_only_one_writer(self):
        User.objects.create(user_id=1)
        gate = Barrier(2, timeout=10)

        def compete(value: int) -> tuple[bool, bool]:
            try:
                user = User.objects.get(pk=1)
                gate.wait()
                changed = async_to_sync(user.transition)('input', {'value': value})
                try:
                    acquired = async_to_sync(claim)(1) is not None
                except BusyError:
                    acquired = False
                return changed, acquired
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(compete, [1, 2]))
        self.assertEqual(sum(pair[0] for pair in outcomes), 1)
        self.assertEqual(sum(pair[1] for pair in outcomes), 1)

    def together(self, call: Callable[[int], object]) -> list:
        gate = Barrier(2, timeout=10)

        def run(number: int) -> object:
            try:
                gate.wait()
                return call(number)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(run, [1, 2]))

    @override_settings(MAX_USER_PROCESSES=1)
    def test_audio_files_sent_together_stay_within_the_limit(self):
        choice = {'stem': 'bass', 'level': 1}
        User.objects.create(user_id=1, state=tracks.AWAIT_AUDIO, state_data=choice)
        outcomes = self.together(lambda number: async_to_sync(tracks.submit)(1, number, 'file', 'title'))
        self.assertEqual(outcomes.count(tracks.Submission.QUEUED), 1)
        self.assertEqual(Track.objects.count(), 1)

    def test_workers_claim_different_tracks(self):
        user = User.objects.create(user_id=1)
        for number in (1, 2):
            Track.objects.create(user=user, message_id=number, file_id='file', title='title', stem='bass')
        claimed = self.together(lambda _number: async_to_sync(tracks.claim)())
        self.assertEqual(len({track.pk for track in claimed}), 2)
