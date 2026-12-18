# Copyright (c) 2026 Nazar Taran
import json
from unittest.mock import AsyncMock, patch

from aiogram.client.session.aiohttp import AiohttpSession
from asgiref.testing import ApplicationCommunicator
from django.conf import settings
from django.test import TransactionTestCase

from app.asgi import application

from .test_bot import message


class TransportTests(TransactionTestCase):
    async def test_lifespan_and_post(self):
        state: dict = {}
        life = ApplicationCommunicator(application, {'type': 'lifespan', 'state': state})
        await life.send_input({'type': 'lifespan.startup'})
        self.assertEqual((await life.receive_output(timeout=10))['type'], 'lifespan.startup.complete')
        runtime = state['runtime']
        send = AsyncMock(return_value=True)
        scope = {
            'type': 'http',
            'method': 'POST',
            'http_version': '1.1',
            'path': '/' + settings.WEBHOOK_PATH,
            'headers': [
                (b'host', b'localhost'),
                (b'x-telegram-bot-api-secret-token', settings.WEBHOOK_SECRET.encode()),
            ],
            'state': state.copy(),
        }
        try:
            with patch.object(runtime.bot.session, 'make_request', send):
                http = ApplicationCommunicator(application, scope)
                body = json.dumps({'update_id': 123, 'message': message()}).encode()
                await http.send_input({'type': 'http.request', 'body': body})
                self.assertEqual((await http.receive_output(timeout=10))['status'], 200)
                await http.wait(timeout=10)
                send.assert_awaited_once()
        finally:
            with patch.object(AiohttpSession, 'close', new_callable=AsyncMock) as close:
                await life.send_input({'type': 'lifespan.shutdown'})
                self.assertEqual((await life.receive_output(timeout=10))['type'], 'lifespan.shutdown.complete')
                await life.wait()
                close.assert_awaited_once()
