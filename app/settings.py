# Copyright (c) 2026 Nazar Taran
from pathlib import Path

from envparse import env

from .languages import LANGUAGE_NAMES

# the settings come from the environment: docker compose loads .env.production or .env.development into it
BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = env.str('SECRET_KEY')
DEBUG = env.bool('DEBUG', default=False)
LOG_LEVEL = env.str('LOG_LEVEL', default='DEBUG' if DEBUG else 'WARNING')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'loggers': {name: {'handlers': ['console'], 'level': LOG_LEVEL, 'propagate': False} for name in ('bot', 'aiogram')},
}

TG_TOKEN = env.str('TG_TOKEN', default='')
TG_USERNAME = env.str('TG_USERNAME', default='')

WEBHOOK_DOMAIN = env.str('WEBHOOK_DOMAIN', default='example.com') or 'localhost'
WEBHOOK_BASE_PATH = env.str('WEBHOOK_BASE_PATH', default='webhook')
# a dedicated secret (A-Z, a-z, 0-9, _ and - only): Telegram sends it back in the
# X-Telegram-Bot-Api-Secret-Token header, so SECRET_KEY never leaks into URLs and access logs
WEBHOOK_SECRET = env.str('WEBHOOK_SECRET', default='')
WEBHOOK_PATH = WEBHOOK_BASE_PATH.strip('/')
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

BOT_ADMINS = [int(x) for x in env.str('BOT_ADMINS', default='').split(',') if x.strip()]
DEVS = BOT_ADMINS[:1]
# incident summaries go to this chat (and to its forum topic, when the thread ID is set) instead of DEVS[0]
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

SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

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
    'django.contrib.humanize',
    'bot',
]


MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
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


LANGUAGE_CODE = 'en'
LANGUAGES = list(LANGUAGE_NAMES.items())

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True

STATIC_ROOT = BASE_DIR / 'static'
STATIC_URL = '/static/'

STATICFILES_DIRS = (BASE_DIR / 'staticfiles',)

# the app serves its static files itself (admin, files in staticfiles/), straight from the app
# and STATICFILES_DIRS directories, so the container needs no collectstatic step and no shared volume
WHITENOISE_USE_FINDERS = True
