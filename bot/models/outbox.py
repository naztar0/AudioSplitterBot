# Copyright (c) 2026 Nazar Taran
from django.db import models
from django.utils.timezone import now
from django.utils.translation import gettext_lazy as _


class Delivery(models.Model):
    key = models.CharField(max_length=128, unique=True)
    recipient_id: int
    recipient = models.ForeignKey('User', models.CASCADE)
    message_id = models.CharField(max_length=128)
    due = models.DateTimeField(default=now, db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    owner = models.UUIDField(null=True, editable=False)
    finished = models.DateTimeField(null=True, editable=False)
    failed = models.BooleanField(default=False, editable=False)

    class Meta:
        verbose_name = _('delivery')
        verbose_name_plural = _('deliveries')

    def __str__(self):
        return self.key
