# Copyright (c) 2026 Nazar Taran
from django.db import models
from django.utils.translation import gettext_lazy as _

from bot.types import ACTIVE_TRACK_STATUSES, Level, TrackStatus

from .enums import LEVELS, STEMS, TRACK_STATUSES


class Track(models.Model):
    created = models.DateTimeField(_('created_utc'), auto_now_add=True)
    user = models.ForeignKey('User', models.CASCADE, related_name='tracks')
    title = models.CharField(_('title'), max_length=256)
    stem = models.CharField(_('stem'), max_length=16, choices=STEMS)
    level = models.PositiveSmallIntegerField(_('level'), choices=LEVELS, default=Level.MIDDLE)
    status = models.CharField(_('status'), max_length=16, choices=TRACK_STATUSES, default=TrackStatus.QUEUED)
    # the audio's Telegram file_id, which the worker downloads; tracks imported from V1 have none
    file_id = models.CharField(max_length=256, blank=True, null=True)

    class Meta:
        ordering = ('-created',)
        verbose_name = _('track')
        verbose_name_plural = _('tracks')
        indexes = [
            # almost every track is finished: the worker's queue and the per-user limit look only at the others
            models.Index(
                fields=['user'],
                condition=models.Q(status__in=ACTIVE_TRACK_STATUSES),
                name='track_active_idx',
            ),
        ]

    def __str__(self):
        return self.title
