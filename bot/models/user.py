# Copyright (c) 2026 Nazar Taran
import json

from django.db import models
from django.utils.translation import gettext_lazy as _

from bot import i18n
from bot.types import Language
from bot.utils.common import esc_md

from .enums import LANGUAGES


class User(models.Model):
    created = models.DateTimeField(_('created_utc'), auto_now_add=True)
    user_id = models.BigIntegerField(_('id'), unique=True, primary_key=True)
    username = models.CharField(_('@username'), max_length=256, blank=True, null=True)
    first_name = models.CharField(_('first_name'), max_length=256, blank=True, null=True)
    last_name = models.CharField(_('last_name'), max_length=256, blank=True, null=True)
    is_banned = models.BooleanField(_('ban'), default=False)

    # settings
    language = models.CharField(_('language'), max_length=8, choices=LANGUAGES, default=Language.EN)

    # service only
    state = models.CharField(max_length=256, default=None, null=True)
    state_data = models.TextField(max_length=16384, default=None, null=True)

    class Meta:
        ordering = ('-created',)
        verbose_name = _('user')
        verbose_name_plural = _('users')

    def __str__(self):
        return str(self.user_id)

    @property
    def fullname(self):
        return f'{self.first_name} {self.last_name}' if self.last_name else self.first_name

    @property
    def usernamef(self):
        return '@' + self.username if self.username else ''

    @property
    def tag(self):
        if self.username:
            return esc_md(self.usernamef)
        return f'[{esc_md(self.fullname)}](tg://user?id={self.user_id})'

    def gettext(self, text: str):
        return i18n.gettext(text, locale=self.language)

    # state helpers save only the state fields: a full save of a stale instance
    # would overwrite fields changed concurrently by another update
    STATE_FIELDS = ['state', 'state_data']

    async def set_state(self, state: str | None):
        self.state = state
        await self.asave(update_fields=self.STATE_FIELDS)

    async def reset_state(self):
        self.state = None
        self.state_data = None
        await self.asave(update_fields=self.STATE_FIELDS)

    def get_state_data(self) -> dict:
        return json.loads(self.state_data or '{}')

    async def update_state_data(self, data: dict) -> dict:
        temp = json.loads(self.state_data or '{}')
        temp.update(data)
        self.state_data = json.dumps(temp)
        await self.asave(update_fields=self.STATE_FIELDS)
        return temp
