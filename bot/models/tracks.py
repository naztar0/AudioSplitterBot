# Copyright (c) 2026 Nazar Taran
from django.db import models
from django.utils.timezone import now
from django.utils.translation import gettext_lazy as _


class Stem(models.TextChoices):
    # the values are lalal.ai's names of the stems
    VOCALS = 'vocals', _('stem_vocals')
    VOICE = 'voice', _('stem_voice')
    DRUM = 'drum', _('stem_drum')
    BASS = 'bass', _('stem_bass')
    GUITAR = 'guitar', _('stem_guitar')
    ELECTRIC_GUITAR = 'electric_guitar', _('stem_electric_guitar')
    ACOUSTIC_GUITAR = 'acoustic_guitar', _('stem_acoustic_guitar')
    PIANO = 'piano', _('stem_piano')
    SYNTHESIZER = 'synthesizer', _('stem_synthesizer')
    STRINGS = 'strings', _('stem_strings')
    WIND = 'wind', _('stem_wind')


class Level(models.IntegerChoices):
    # lalal.ai's noise_cancelling_level, which users choose for the voice stem only
    LOW = 0, _('level_low')
    MIDDLE = 1, _('level_middle')
    HIGH = 2, _('level_high')


class Status(models.TextChoices):
    QUEUED = 'queued', _('status_queued')
    PROCESSING = 'processing', _('status_processing')
    DONE = 'done', _('status_done')
    FAILED = 'failed', _('status_failed')


# the tracks the worker still has to finish, which count towards the limit of their user
ACTIVE = (Status.QUEUED, Status.PROCESSING)


class Track(models.Model):
    created = models.DateTimeField(_('created_utc'), auto_now_add=True)
    user_id: int
    # the constraint's index below serves the lookups by user
    user = models.ForeignKey('User', models.CASCADE, related_name='tracks', db_index=False)
    title = models.CharField(_('title'), max_length=256)
    stem = models.CharField(_('stem'), max_length=16, choices=Stem)
    level = models.PositiveSmallIntegerField(_('level'), choices=Level, default=Level.MIDDLE)
    # lalal.ai's De-Echo, for the voice stem only as well
    dereverb = models.BooleanField(_('dereverb'), default=False)
    status = models.CharField(_('status'), max_length=16, choices=Status, default=Status.QUEUED)
    # the Telegram message with the audio and its file; the tracks imported from V1 have neither
    message_id = models.BigIntegerField(null=True, editable=False)
    file_id = models.CharField(max_length=256, blank=True, null=True)
    # the worker's claim: it may take an active track once it is due, and moves due forward while it works on it
    due = models.DateTimeField(default=now, editable=False)
    owner = models.UUIDField(null=True, editable=False)
    attempts = models.PositiveSmallIntegerField(_('attempts'), default=0)

    class Meta:
        ordering = ('-created',)
        verbose_name = _('track')
        verbose_name_plural = _('tracks')
        constraints = [
            # Telegram delivers an update again after a failed answer, which must not queue its audio twice
            models.UniqueConstraint(fields=['user', 'message_id'], name='one_track_per_message'),
        ]
        indexes = [
            # almost every track is finished: the queue and the limit of a user look only at the others
            models.Index(fields=['user'], condition=models.Q(status__in=ACTIVE), name='track_active_idx'),
        ]

    def __str__(self):
        return self.title
