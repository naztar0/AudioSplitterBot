# Copyright (c) 2026 Nazar Taran
from django.utils.translation import gettext_lazy as _

from bot import types

LOG_TYPES = (
    (types.Log.COMMAND, _('log_command')),
    (types.Log.TEXT, _('log_text')),
    (types.Log.MEDIA, _('log_media')),
    (types.Log.REPLY_BUTTON, _('log_reply_button')),
    (types.Log.INLINE_BUTTON, _('log_inline_button')),
)

LANGUAGES = tuple((x, x.upper()) for x in types.Language)

STEMS = (
    (types.Stem.VOCALS, _('stem_vocals')),
    (types.Stem.VOICE, _('stem_voice')),
    (types.Stem.DRUM, _('stem_drum')),
    (types.Stem.BASS, _('stem_bass')),
    (types.Stem.ELECTRIC_GUITAR, _('stem_electric_guitar')),
    (types.Stem.ACOUSTIC_GUITAR, _('stem_acoustic_guitar')),
    (types.Stem.PIANO, _('stem_piano')),
    (types.Stem.SYNTHESIZER, _('stem_synthesizer')),
    (types.Stem.STRINGS, _('stem_strings')),
    (types.Stem.WIND, _('stem_wind')),
)

LEVELS = (
    (types.Level.LOW, _('level_low')),
    (types.Level.MIDDLE, _('level_middle')),
    (types.Level.HIGH, _('level_high')),
)

TRACK_STATUSES = (
    (types.TrackStatus.QUEUED, _('status_queued')),
    (types.TrackStatus.PROCESSING, _('status_processing')),
    (types.TrackStatus.DONE, _('status_done')),
    (types.TrackStatus.FAILED, _('status_failed')),
)
