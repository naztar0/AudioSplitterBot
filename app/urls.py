# Copyright (c) 2026 Nazar Taran
from django.contrib import admin
from django.urls import path
from django.views.generic.base import RedirectView

from app import settings
from bot.views import update

urlpatterns = [
    # the bot app's index only repeats the admin menu
    path(f'{settings.ADMIN_PATH}bot/', RedirectView.as_view(url=f'/{settings.ADMIN_PATH}', permanent=False)),
    path(settings.WEBHOOK_PATH, update),
    path(settings.ADMIN_PATH, admin.site.urls),
]
