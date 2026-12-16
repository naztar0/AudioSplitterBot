# Copyright (c) 2026 Nazar Taran
from django.contrib import admin
from django.contrib.auth.models import Group as DjangoGroup
from django.contrib.auth.models import User as DjangoUser
from django.utils.translation import gettext_lazy as _

from bot import models

from .log import LogAdmin
from .track import TrackAdmin
from .user import UserAdmin

admin.site.site_header = admin.site.site_title = _('admin_panel')
admin.site.site_url = ''

admin.site.unregister(DjangoUser)
admin.site.unregister(DjangoGroup)
admin.site.enable_nav_sidebar = False

tables = (
    (models.Log, LogAdmin),
    (models.Track, TrackAdmin),
    (models.User, UserAdmin),
)

for model, admin_class in tables:
    admin.site.register(model, admin_class)
