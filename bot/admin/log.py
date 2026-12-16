# Copyright (c) 2026 Nazar Taran
from typing import override

from django.conf import settings
from django.contrib import admin
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from bot import models


class LogAdmin(admin.ModelAdmin):
    list_display = ['created', 'user_id_custom', 'type', 'content']
    list_display_links = None
    list_per_page = 25

    date_hierarchy = 'created'
    search_fields = ['user__user_id']
    list_filter = ['type']

    def user_id_custom(self, obj: models.Log):
        if obj.user:
            return format_html(
                '<a href="{}/user/?q={}">{}</a>', settings.ADMIN_PAGE, obj.user.user_id, obj.user.user_id
            )
        return '-'

    user_id_custom.short_description = _('user_id')

    @override
    def has_add_permission(self, *args, **kwargs):
        return False

    @override
    def has_change_permission(self, *args, **kwargs):
        return False

    @override
    def has_delete_permission(self, *args, **kwargs):
        return False
