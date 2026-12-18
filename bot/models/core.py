# Copyright (c) 2026 Nazar Taran
from django.db import models
from django.utils.translation import gettext_lazy as _

from app.languages import language_choices


class User(models.Model):
    created = models.DateTimeField(_('created_utc'), auto_now_add=True)
    user_id = models.BigIntegerField(_('id'), primary_key=True)
    username = models.CharField(_('@username'), max_length=256, blank=True, null=True)
    first_name = models.CharField(_('first_name'), max_length=256, blank=True)
    last_name = models.CharField(_('last_name'), max_length=256, blank=True)
    is_banned = models.BooleanField(_('ban'), default=False)
    language = models.CharField(_('language'), max_length=8, choices=language_choices, default='en')
    state = models.CharField(max_length=128, blank=True)
    state_data = models.JSONField(default=dict, blank=True)
    revision = models.PositiveBigIntegerField(default=0)

    class Meta:
        ordering = ('-created',)
        verbose_name = _('user')
        verbose_name_plural = _('users')

    def __str__(self):
        return str(self.user_id)

    async def transition(self, step: str = '', payload: dict | None = None) -> bool:
        values = {'state': step, 'state_data': payload or {}, 'revision': self.revision + 1}
        changed = await User.objects.filter(pk=self.pk, revision=self.revision).aupdate(**values)
        if changed:
            self.state, self.state_data = step, payload or {}
            self.revision += 1
        return bool(changed)


class Log(models.Model):
    class Kind(models.TextChoices):
        COMMAND = 'command', _('log_command')
        BUTTON = 'inline_button', _('log_inline_button')
        TEXT = 'text', _('log_text')
        MEDIA = 'media', _('log_media')

    created = models.DateTimeField(_('created_utc'), auto_now_add=True, db_index=True)
    user = models.ForeignKey(User, models.CASCADE)
    type = models.CharField(_('type'), max_length=16, choices=Kind)
    content = models.CharField(_('content'), max_length=128)

    class Meta:
        ordering = ('-created',)
        verbose_name = _('log')
        verbose_name_plural = _('logs')

    def __str__(self):
        return self.content


class Receipt(models.Model):
    update_id = models.BigIntegerField(primary_key=True)
    owner = models.UUIDField()
    until = models.DateTimeField(db_index=True)
    done = models.BooleanField(default=False)

    def __str__(self):
        return str(self.pk)
