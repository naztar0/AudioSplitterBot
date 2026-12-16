# Copyright (c) 2026 Nazar Taran
from typing import override

from django.contrib import admin
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from bot import models


class UserAdmin(admin.ModelAdmin):
    list_display = ['created', 'user_id', 'username_custom', 'first_name', 'last_name', 'language', 'is_banned']
    list_editable = ['is_banned']
    list_filter = ['language', 'is_banned']
    search_fields = ['user_id', 'username', 'first_name', 'last_name']
    date_hierarchy = 'created'
    list_per_page = 25

    def username_custom(self, obj: models.User):
        if obj.username:
            return format_html('<a href="tg://resolve?domain={}">@{}</a>', obj.username, obj.username)
        return '-'

    username_custom.short_description = _('@username')

    fieldsets = [
        (
            _('parameters'),
            {
                'fields': [
                    'user_id',
                    'username',
                    'first_name',
                    'last_name',
                    'language',
                    'is_banned',
                ]
            },
        ),
    ]
    readonly_fields = ['user_id']  # it's the primary key, changing it would save a copy of the user

    @override
    def has_add_permission(self, *args, **kwargs):
        return False

    @override
    def has_change_permission(self, *args, **kwargs):
        return True

    @override
    def has_delete_permission(self, *args, **kwargs):
        return False
