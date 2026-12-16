# Copyright (c) 2026 Nazar Taran
from pathlib import Path

from django.utils.translation import gettext_lazy as _
from envparse import env

# the settings come from the environment: docker compose loads .env.production or .env.development into it
BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = env.str('SECRET_KEY')
DEBUG = env.bool('DEBUG', default=False)
LOG_LEVEL = env.str('LOG_LEVEL', default='DEBUG' if DEBUG else 'WARNING')

TG_TOKEN = env.str('TG_TOKEN')
TG_USERNAME = env.str('TG_USERNAME')

WEBHOOK_DOMAIN = env.str('WEBHOOK_DOMAIN', default='example.com')
WEBHOOK_BASE_PATH = env.str('WEBHOOK_BASE_PATH', default='webhook')
# a dedicated secret (A-Z, a-z, 0-9, _ and - only): Telegram sends it back in the
# X-Telegram-Bot-Api-Secret-Token header, so SECRET_KEY never leaks into URLs and access logs
WEBHOOK_SECRET = env.str('WEBHOOK_SECRET')
WEBHOOK_PATH = f'{WEBHOOK_BASE_PATH}/{WEBHOOK_SECRET}'
WEBHOOK_URL = f'https://{WEBHOOK_DOMAIN}/{WEBHOOK_PATH}'
# with a trailing slash; an unguessable path keeps scanners away from the admin login page
ADMIN_PATH = env.str('ADMIN_PATH', default='admin/')
ADMIN_PAGE = f'/{ADMIN_PATH}bot'

POSTGRESQL_HOST = env.str('POSTGRESQL_HOST', default='localhost')
POSTGRESQL_PORT = env.int('POSTGRESQL_PORT', default=5432)
POSTGRESQL_PASSWORD = env.str('POSTGRESQL_PASSWORD', default='')
POSTGRESQL_USER = env.str('POSTGRESQL_USER', default='')
POSTGRESQL_DB = env.str('POSTGRESQL_DB', default='')
# libpq sslmode: prefer (TLS when the server offers it), require, verify-full...
POSTGRESQL_SSLMODE = env.str('POSTGRESQL_SSLMODE', default='prefer')

BOT_ADMINS = env.list('BOT_ADMINS', default=[])
DEVS = BOT_ADMINS[:1]
# tracebacks go to this chat (and to its forum topic, when the thread ID is set) instead of DEVS[0]
ERRORS_CHAT_ID = env.int('ERRORS_CHAT_ID', default=0)
ERRORS_CHAT_THREAD_ID = env.int('ERRORS_CHAT_THREAD_ID', default=0)

# limits of the audio files users send; Telegram doesn't let bots download files over 20 MB
MAX_USER_PROCESSES = env.int('MAX_USER_PROCESSES', default=2)  # unfinished tracks per user
MAX_FILE_SIZE = env.int('MAX_FILE_SIZE', default=20 * 1024 * 1024)  # bytes
MAX_AUDIO_DURATION = env.int('MAX_AUDIO_DURATION', default=6 * 60)  # seconds
MIN_AUDIO_DURATION = env.int('MIN_AUDIO_DURATION', default=3)  # seconds

# capsolver.com solves the Cloudflare Turnstile captcha that lalal.ai asks for before every split
CAPSOLVER_API_KEY = env.str('CAPSOLVER_API_KEY', default='')
SERVICE_TURNSTILE_URL = env.str('SERVICE_TURNSTILE_URL', default='https://www.lalal.ai')
# the public site key of the captcha on lalal.ai's page, not a secret
SERVICE_TURNSTILE_TOKEN = env.str('SERVICE_TURNSTILE_TOKEN', default='0x4AAAAAAAenW2l_Pl_5R69W')

ALLOWED_HOSTS = [WEBHOOK_DOMAIN, '127.0.0.1', 'localhost']
CSRF_TRUSTED_ORIGINS = [f'https://{WEBHOOK_DOMAIN}']


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'django.contrib.humanize',
    'admin_reorder',
    'bot',
]

SITE_ID = 1

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'admin_reorder.middleware.ModelAdminReorder',
]

ROOT_URLCONF = 'app.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [
            BASE_DIR / 'templates',
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'app.wsgi.application'

# connect directly (or through a session-mode pooler): the webhook's per-chat lock is a session-level advisory
# lock, which transaction-mode poolers (PgBouncer, the "pooled" URLs of managed databases) break
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': POSTGRESQL_DB,
        'USER': POSTGRESQL_USER,
        'PASSWORD': POSTGRESQL_PASSWORD,
        'HOST': POSTGRESQL_HOST,
        'PORT': POSTGRESQL_PORT,
        'OPTIONS': {
            'sslmode': POSTGRESQL_SSLMODE,
        },
    }
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': 'cache_table',
    }
}

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True

STATIC_ROOT = BASE_DIR / 'static'
STATIC_URL = '/static/'

STATICFILES_DIRS = (BASE_DIR / 'staticfiles',)

# the app serves its static files itself (admin, files in staticfiles/), straight from the app
# and STATICFILES_DIRS directories, so the container needs no collectstatic step and no shared volume
WHITENOISE_USE_FINDERS = True

LOCALE_PATHS = (BASE_DIR / 'locale',)


ADMIN_REORDER = [
    {
        'app': 'bot',
        'label': _('a_info'),
        'models': [
            {'label': _('a_users'), 'model': 'bot.User'},
            {'label': _('a_tracks'), 'model': 'bot.Track'},
            {'label': _('a_logs'), 'model': 'bot.Log'},
        ],
    },
]
