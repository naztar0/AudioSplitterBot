# Copyright (c) 2026 Nazar Taran
from enum import IntEnum, StrEnum, auto


class Log(StrEnum):
    TEXT = auto()
    MEDIA = auto()
    REPLY_BUTTON = auto()
    INLINE_BUTTON = auto()
    COMMAND = auto()


class Language(StrEnum):
    EN = auto()  # English
    RU = auto()  # Russian
    UK = auto()  # Ukrainian


# the language picker shows every language in its own name, the same in all locales
LANGUAGE_NAMES = {
    'en': '🇬🇧 English',
    'ru': '🇷🇺 Русский',
    'uk': '🇺🇦 Українська',
}


class Stem(StrEnum):
    # the values are lalal.ai's stem names
    VOCALS = auto()
    VOICE = auto()
    DRUM = auto()
    BASS = auto()
    ELECTRIC_GUITAR = auto()
    ACOUSTIC_GUITAR = auto()
    PIANO = auto()
    SYNTHESIZER = auto()
    STRINGS = auto()
    WIND = auto()


class Level(IntEnum):
    # lalal.ai's noise_canceling_level, chosen by the user for the voice stem only
    LOW = 0
    MIDDLE = 1
    HIGH = 2


class TrackStatus(StrEnum):
    QUEUED = auto()  # waits for the worker
    PROCESSING = auto()  # claimed by the worker
    DONE = auto()  # both results sent
    FAILED = auto()


# the tracks that count towards MAX_USER_PROCESSES and that the worker still has to finish
ACTIVE_TRACK_STATUSES = (TrackStatus.QUEUED, TrackStatus.PROCESSING)
