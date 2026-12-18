# Copyright (c) 2026 Nazar Taran
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from bot import models

from .delivery import DeliveryAdmin
from .log import LogAdmin
from .track import TrackAdmin
from .user import UserAdmin

admin.site.site_header = admin.site.site_title = _('admin_panel')
admin.site.site_url = ''
admin.site.register(models.User, UserAdmin)
admin.site.register(models.Track, TrackAdmin)
admin.site.register(models.Log, LogAdmin)
admin.site.register(models.Delivery, DeliveryAdmin)
