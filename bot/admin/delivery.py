# Copyright (c) 2026 Nazar Taran
from django.contrib import admin


class DeliveryAdmin(admin.ModelAdmin):
    list_display = ['key', 'recipient', 'message_id', 'due', 'attempts', 'finished', 'failed']
    list_filter = ['failed', ('finished', admin.EmptyFieldListFilter)]
    list_select_related = ['recipient']
    search_fields = ['key']
    readonly_fields = ['owner', 'attempts', 'finished', 'failed']
    raw_id_fields = ['recipient']
