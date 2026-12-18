# Copyright (c) 2026 Nazar Taran
"""The enums migrations 0001 and 0002 refer to. The models have their own, nothing else should import these."""

from enum import IntEnum, StrEnum, auto


class Log(StrEnum):
    TEXT = auto()
    MEDIA = auto()
    REPLY_BUTTON = auto()
    INLINE_BUTTON = auto()
    COMMAND = auto()


class Language(StrEnum):
    EN = auto()
    RU = auto()
    UK = auto()


class Stem(StrEnum):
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
    LOW = 0
    MIDDLE = 1
    HIGH = 2


class TrackStatus(StrEnum):
    QUEUED = auto()
    PROCESSING = auto()
    DONE = auto()
    FAILED = auto()
