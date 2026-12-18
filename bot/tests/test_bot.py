# Copyright (c) 2026 Nazar Taran
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import InlineKeyboardMarkup
from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib import admin
from django.contrib.auth.models import User as Staff
from django.core.exceptions import ImproperlyConfigured
from django.test import AsyncRequestFactory, TestCase, override_settings
from django.utils.timezone import now

from app.languages import Language
from bot.handlers.language import PickLanguage
from bot.models import Log, Receipt, User
from bot.models.tracks import Stem
from bot.runtime import Runtime, build_dispatcher, make_bot, translations, validate_webhook
from bot.services.receipts import claim
from bot.services.tracks import limits
from bot.services.users import load_user
from bot.views import update

ACTOR = {'id': 111, 'is_bot': False, 'first_name': 'Ada', 'language_code': 'en'}
CHAT = {'id': 111, 'type': 'private'}


def message(text: str = '/start') -> dict:
    return {'message_id': 10, 'date': 1700000000, 'chat': CHAT, 'from': ACTOR, 'text': text}


def button(value: str) -> dict:
    return {
        'callback_query': {'id': '1', 'from': ACTOR, 'chat_instance': '1', 'data': value, 'message': message('menu')}
    }


class BotCase(TestCase):
    def setUp(self):
        self.translations = translations()
        self.runtime = Runtime(make_bot(), build_dispatcher(self.translations))
        self.send = AsyncMock(return_value=True)
        self.enterContext(patch.object(self.runtime.bot.session, 'make_request', self.send))

    async def post(self, key: int, body: dict, secret: str | None = None) -> int:
        request = AsyncRequestFactory().post(
            '/test',
            {'update_id': key, **body},
            content_type='application/json',
            headers={'X-Telegram-Bot-Api-Secret-Token': settings.WEBHOOK_SECRET if secret is None else secret},
        )
        self.assertIsInstance(request.scope, dict)
        if isinstance(request.scope, dict):
            request.scope['state'] = {'runtime': self.runtime}
        return (await update(request)).status_code

    def methods(self) -> list:
        return [call.args[1] for call in self.send.await_args_list]


class BotTests(BotCase):
    async def test_secret(self):
        self.assertEqual(await self.post(1, {}, 'incorrect'), 403)
        with override_settings(WEBHOOK_SECRET=''):
            self.assertEqual(await self.post(1, {}), 403)
            with self.assertRaises(ImproperlyConfigured):
                validate_webhook()
        self.send.assert_not_awaited()

    async def test_bad_request(self):
        request = AsyncRequestFactory().get('/test')
        with self.assertLogs('django.request', level='WARNING'):
            self.assertEqual((await update(request)).status_code, 405)
        self.assertEqual(await self.post(1, {'message': {'chat': 'invalid'}}), 400)
        self.send.assert_not_awaited()

    async def test_menu_replay_and_markup_free_help(self):
        for _attempt in range(2):
            self.assertEqual(await self.post(1, {'message': message()}), 200)
        self.assertEqual(await Log.objects.acount(), 1)
        self.send.assert_awaited_once()
        start = self.methods()[0]
        self.assertIsInstance(start, SendMessage)
        self.assertEqual(start.text, self.translations.gettext('start_message', locale='en'))
        self.assertEqual(start.chat_id, ACTOR['id'])
        markup = start.reply_markup
        if not isinstance(markup, InlineKeyboardMarkup):
            self.fail('missing inline menu')
        buttons = [x.callback_data or '' for row in markup.inline_keyboard[:-1] for x in row]
        stems = [x for x in buttons if x.startswith('stem1:')]
        self.assertCountEqual(stems, [f'stem1:{x}' for x in Stem.values])
        key = markup.inline_keyboard[-1][0].callback_data or ''
        self.assertEqual(await self.post(2, button(key)), 200)
        self.assertEqual(
            [x.__api_method__ for x in self.methods()], ['sendMessage', 'editMessageText', 'answerCallbackQuery']
        )
        text = self.translations.gettext('help_message', locale='en').format(**limits())
        self.assertEqual(self.methods()[1].text, text)
        self.assertTrue(await Log.objects.filter(content='menu.help').aexists())

    async def test_legacy_and_inaccessible_buttons(self):
        self.assertEqual(await self.post(1, button('@:3:null')), 200)
        self.assertEqual(self.methods()[0].__api_method__, 'editMessageText')
        self.send.reset_mock()
        old = button('menu:help')
        old['callback_query']['message'] = {'chat': CHAT, 'message_id': 123, 'date': 0}
        self.assertEqual(await self.post(2, old), 200)
        self.assertEqual([x.__api_method__ for x in self.methods()], ['answerCallbackQuery'])

    async def test_languages(self):
        for idx, code in enumerate(Language, 1):
            self.assertEqual(await self.post(idx, button(PickLanguage(code=code).pack())), 200)
            self.assertEqual((await User.objects.aget()).language, code)
            self.assertEqual(self.methods()[-2].text, self.translations.gettext('start_message', locale=code))
        self.send.reset_mock()
        self.assertEqual(await self.post(99, button('lang1:invalid')), 200)
        self.assertEqual([x.__api_method__ for x in self.methods()], ['answerCallbackQuery'])

    async def test_ban(self):
        await User.objects.acreate(user_id=111, is_banned=True)
        await self.post(1, {'message': message()})
        self.send.assert_not_awaited()
        self.assertFalse(await Log.objects.aexists())

    async def test_busy_then_expired(self):
        await claim(1)
        self.assertEqual(await self.post(1, {'message': message()}), 503)
        self.send.assert_not_awaited()
        await Receipt.objects.aupdate(until=now())
        self.assertEqual(await self.post(1, {'message': message()}), 200)
        self.send.assert_awaited_once()

    async def test_rate_limit(self):
        self.send.side_effect = [
            TelegramRetryAfter(method=EditMessageText(text='a'), message='wait', retry_after=5),
            True,
        ]
        self.assertEqual(await self.post(1, button('menu:help')), 503)
        self.assertEqual([x.__api_method__ for x in self.methods()], ['editMessageText', 'answerCallbackQuery'])

    async def test_failure_is_retryable(self):
        with (
            patch.object(self.runtime.dispatcher, 'feed_update', side_effect=RuntimeError),
            self.assertLogs('bot.runtime'),
        ):
            self.assertEqual(await self.post(1, {'message': message()}), 503)

    def test_unchanged_profile_uses_one_read(self):
        User.objects.create(user_id=111, first_name='Ada')
        with self.assertNumQueries(1):
            async_to_sync(load_user)(111, None, 'Ada', '', 'en')

    async def test_stale_transition(self):
        user = await User.objects.acreate(user_id=111)
        stale = await User.objects.aget(pk=user.pk)
        self.assertTrue(await user.transition('email', {'stage': 1}))
        self.assertFalse(await stale.transition('done'))
        await stale.arefresh_from_db()
        self.assertEqual(stale.state_data, {'stage': 1})

    def test_staff_permissions(self):
        request = AsyncRequestFactory().get('/admin/')
        request.user = Staff.objects.create(username='viewer', is_staff=True)
        self.assertFalse(admin.site._registry[User].has_change_permission(request))
