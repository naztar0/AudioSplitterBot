# Copyright (c) 2026 Nazar Taran
from enum import StrEnum


class Language(StrEnum):
    EN = 'en'
    RU = 'ru'
    UK = 'uk'


LANGUAGE_NAMES = {
    'en': '🇬🇧 English',
    'ru': '🇷🇺 Русский',
    'uk': '🇺🇦 Українська',
}


def language_choices() -> list[tuple[str, str]]:
    return list(LANGUAGE_NAMES.items())
