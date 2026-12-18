# Copyright (c) 2026 Nazar Taran
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import SendMessage
from django.test import override_settings
from django.utils.timezone import now

from bot.handlers.menu import PickStem
from bot.handlers.tracks import PickDereverb, PickLevel
from bot.models import Log, Receipt, Track, User
from bot.models.tracks import Level, Status, Stem
from bot.services.tracks import limits

from .test_bot import ACTOR, CHAT, BotCase, button, message


def audio(message_id: int = 20, **kwargs) -> dict:
    values = {'file_id': f'file-{message_id}', 'file_unique_id': 'u', 'duration': 200, 'file_size': 5_000_000}
    body = {'message_id': message_id, 'date': 1700000000, 'chat': CHAT, 'from': ACTOR}
    return {'message': {**body, 'audio': {**values, 'title': 'Пісня <b>', **kwargs}}}


class TrackTests(BotCase):
    def text(self, message_id: str) -> str:
        return self.translations.gettext(message_id, locale='en').format(**limits())

    def replies(self) -> list[str]:
        return [x.text for x in self.methods() if hasattr(x, 'text') and x.__api_method__ != 'answerCallbackQuery']

    async def choose(self, key: int, stem: Stem = Stem.BASS) -> None:
        self.assertEqual(await self.post(key, button(PickStem(stem=stem).pack())), 200)

    async def test_voice_asks_for_the_level_and_dereverb(self):
        await self.choose(1, Stem.VOICE)
        self.assertEqual((await User.objects.aget()).state, '')
        await self.post(2, button(PickLevel(level=Level.HIGH).pack()))
        self.assertEqual((await User.objects.aget()).state, '')
        await self.post(3, button(PickDereverb(level=Level.HIGH, dereverb=True).pack()))
        user = await User.objects.aget()
        choice = {'stem': 'voice', 'level': 2, 'dereverb': True}
        self.assertEqual((user.state, user.state_data), ('audio', choice))
        self.assertEqual(await self.post(4, audio()), 200)
        texts = ('choose_level', 'choose_dereverb', 'send_audiofile', 'processing')
        self.assertEqual(self.replies(), [self.text(x) for x in texts])
        track = await Track.objects.aget()
        self.assertEqual((track.stem, track.level, track.status), (Stem.VOICE, Level.HIGH, Status.QUEUED))
        self.assertTrue(track.dereverb)
        self.assertEqual((track.title, track.file_id, track.message_id), ('Пісня <b>', 'file-20', 20))
        await user.arefresh_from_db()
        self.assertEqual((user.state, user.state_data), ('', {}))
        self.assertTrue(await Log.objects.filter(type=Log.Kind.MEDIA, content='track.audio').aexists())

    async def test_dereverb_can_be_left_off(self):
        await self.post(1, button(PickDereverb(level=Level.LOW, dereverb=False).pack()))
        await self.post(2, audio())
        track = await Track.objects.aget()
        self.assertEqual((track.stem, track.level, track.dereverb), (Stem.VOICE, Level.LOW, False))

    async def test_other_stems_have_no_options(self):
        await self.choose(1, Stem.GUITAR)
        await self.post(2, audio())
        track = await Track.objects.aget()
        self.assertEqual((track.stem, track.level, track.dereverb), (Stem.GUITAR, Level.MIDDLE, False))

    async def test_file_limits(self):
        await self.choose(1)
        self.send.reset_mock()
        await self.post(2, audio(file_size=21 * 1024 * 1024))
        await self.post(3, audio(duration=361))
        await self.post(4, audio(duration=2))
        expected = [self.text(x) for x in ('file_too_big', 'file_too_long', 'file_too_short')]
        self.assertEqual(self.replies(), expected)
        self.assertFalse(await Track.objects.aexists())
        self.assertEqual((await User.objects.aget()).state, 'audio')

    @override_settings(MAX_USER_PROCESSES=1)
    async def test_user_limit(self):
        for key in (1, 3):
            await self.choose(key)
            await self.post(key + 1, audio(message_id=key))
        self.assertEqual(await Track.objects.acount(), 1)
        self.assertEqual(self.replies()[-1], self.text('max_processes'))
        await Track.objects.aupdate(status=Status.DONE)
        await self.post(5, audio(message_id=5))
        self.assertEqual(await Track.objects.acount(), 2)

    async def test_redelivered_audio_is_queued_once(self):
        await self.choose(1)
        self.send.side_effect = TelegramRetryAfter(
            method=SendMessage(chat_id=1, text='a'), message='wait', retry_after=5
        )
        self.assertEqual(await self.post(2, audio()), 503)
        self.send.side_effect = None
        await Receipt.objects.aupdate(until=now())
        self.assertEqual(await self.post(2, audio()), 200)
        self.assertEqual(await Track.objects.acount(), 1)
        self.assertEqual(self.replies()[-1], self.text('processing'))

    async def test_audio_without_a_stem_opens_the_menu(self):
        await self.post(1, audio())
        self.assertEqual(self.replies(), [self.text('start_message')])
        self.assertFalse(await Track.objects.aexists())

    async def test_text_while_waiting_opens_the_menu(self):
        await self.choose(1)
        await self.post(2, {'message': message('hello')})
        self.assertEqual(self.replies()[-1], self.text('start_message'))
        self.assertEqual((await User.objects.aget()).state, '')

    async def test_buttons_of_v1_open_the_menu(self):
        for key, data in enumerate(('@:0:"uk"', '@:1:"vocals"', '@:2:1'), 1):
            self.assertEqual(await self.post(key, button(data)), 200)
            self.assertEqual(self.methods()[-2].text, self.text('start_message'))
