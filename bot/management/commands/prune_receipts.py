# Copyright (c) 2026 Nazar Taran
from datetime import timedelta
from typing import override

from django.core.management.base import BaseCommand
from django.utils.timezone import now

from bot.models import Receipt


class Command(BaseCommand):
    @override
    def handle(self, *args, **options):
        count, _ = Receipt.objects.filter(done=True, until__lt=now()).delete()
        abandoned, _ = Receipt.objects.filter(done=False, until__lt=now() - timedelta(days=2)).delete()
        self.stdout.write(str(count + abandoned))
