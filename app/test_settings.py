# Copyright (c) 2026 Nazar Taran
import os

os.environ['SECRET_KEY'] = 'isolated-test-key'
os.environ['TG_TOKEN'] = '000000000:offline'
os.environ['TG_USERNAME'] = 'offline_bot'
os.environ['WEBHOOK_SECRET'] = 'offline-secret'
os.environ['WEBHOOK_DOMAIN'] = 'localhost'
os.environ['BOT_ADMINS'] = ''
os.environ['LOG_LEVEL'] = 'WARNING'
os.environ['ERRORS_CHAT_ID'] = '0'
os.environ['CAPSOLVER_API_KEY'] = 'offline-key'

from .settings import *  # noqa: F403  # isolate credentials before loading Django settings

TEST_RUNNER = 'bot.tests.runner.OfflineRunner'

if os.getenv('TEST_POSTGRES') != '1':
    # migration checks and the ASGI request run on different connections
    DATABASES = {
        'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': 'file:memorydb_default?mode=memory&cache=shared'}
    }
