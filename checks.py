# Copyright (c) 2026 Nazar Taran
"""Run in the check image or a local dev environment."""

import os
import subprocess
import sys
from pathlib import Path

import django
from django.core.management import call_command

os.environ['DJANGO_SETTINGS_MODULE'] = 'app.test_settings'
django.setup()
if Path('/opt/venv').is_dir():
    call_command('compilemessages', '--ignore=.venv')
call_command('botmessages', '--verify')
call_command('check')
call_command('makemigrations', '--check', '--dry-run')
call_command('test', 'bot', '--noinput')
for cmd in (
    ['ruff', 'check', '.'],
    ['ruff', 'format', '--check', '.'],
    ['pyrefly', 'check', '--python-interpreter-path', sys.executable],
):
    subprocess.run(cmd, check=True)  # noqa: S603  # fixed checks in the project environment
