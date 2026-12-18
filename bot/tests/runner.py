# Copyright (c) 2026 Nazar Taran
from typing import override
from unittest.mock import patch

from aiogram.client.session.aiohttp import AiohttpSession
from django.test.runner import DiscoverRunner


class OfflineRunner(DiscoverRunner):
    @override
    def run_tests(self, *args, **kwargs):
        with (
            patch.object(
                AiohttpSession, 'make_request', side_effect=AssertionError('unexpected Telegram request')
            ) as api,
            # nothing listens there: a test that forgets its fake server fails instead of calling the real services
            patch.multiple(
                'bot.services.lalalai', LALALAI_URL='http://127.0.0.1:9', CAPSOLVER_URL='http://127.0.0.1:9'
            ),
        ):
            result = super().run_tests(*args, **kwargs)
            api.assert_not_called()
            return result
