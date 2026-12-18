# Copyright (c) 2026 Nazar Taran
from typing import override

from django.core.management.commands.makemessages import Command as DjangoMessages


class Command(DjangoMessages):
    @override
    def find_files(self, root: str):
        return [
            file
            for file in super().find_files(root)
            if not file.path.replace('\\', '/')
            .lstrip('./')
            .startswith(('bot/handlers/', 'bot/services/', 'bot/management/', 'bot/tests/'))
        ]
