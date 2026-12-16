# Copyright (c) 2026 Nazar Taran
from django.db import models
from django.utils.translation import gettext_lazy as _

from .enums import LOG_TYPES


class Log(models.Model):
    created = models.DateTimeField(_('created_utc'), auto_now_add=True)
    user = models.ForeignKey('User', models.CASCADE)
    type = models.CharField(_('type'), max_length=16, choices=LOG_TYPES)
    content = models.CharField(_('content'), max_length=4096, blank=True, null=True)

    class Meta:
        ordering = ('-created',)
        verbose_name = _('log')
        verbose_name_plural = _('logs')

    def __str__(self):
        return str(self.content)
