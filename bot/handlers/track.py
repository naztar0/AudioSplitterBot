# Copyright (c) 2026 Nazar Taran
import time

from aiogram import types
from aiogram.utils.i18n import gettext as _
from django.conf import settings

from bot import models
from bot.types import ACTIVE_TRACK_STATUSES, Level, Stem
from bot.utils import ButtonSet, Keyboard, States, edit_message, format_limits

from .menu import edit_menu_private, send_menu_private

TITLE_LENGTH_LIMIT = 256


async def choose_stem_private(message: types.Message, user: models.User, data: str | None):
    if data not in tuple(Stem):
        await edit_menu_private(message, user)
        return
    # only the voice stem has a choice of noise canceling levels
    if data == Stem.VOICE:
        await edit_message(message, _('choose_level'), reply_markup=Keyboard(ButtonSet.INL_LEVEL))
        return
    await ask_audio_private(message, user, Stem(data), Level.MIDDLE)


async def choose_level_private(message: types.Message, user: models.User, data: int | None):
    if data not in tuple(Level):
        await edit_menu_private(message, user)
        return
    await ask_audio_private(message, user, Stem.VOICE, Level(data))


async def ask_audio_private(message: types.Message, user: models.User, stem: Stem, level: Level):
    await user.set_state(States.AUDIO)
    await user.update_state_data({'stem': stem, 'level': level})
    await edit_message(message, _('send_audiofile'), reply_markup=Keyboard(ButtonSet.INL_BACK))


async def accept_audio_private(message: types.Message, user: models.User):
    audio = message.audio
    data = user.get_state_data()
    stem, level = data.get('stem'), data.get('level')
    if audio is None or stem not in tuple(Stem) or level not in tuple(Level):
        await send_menu_private(message, user)
        return

    limits = format_limits()
    if (audio.file_size or 0) > settings.MAX_FILE_SIZE:
        await message.reply(_('file_too_big').format(**limits))
        return
    if audio.duration > settings.MAX_AUDIO_DURATION:
        await message.reply(_('file_too_long').format(**limits))
        return
    if audio.duration < settings.MIN_AUDIO_DURATION:
        await message.reply(_('file_too_short').format(**limits))
        return
    # the webhook handles one update of a chat at a time, so the count can't go stale before the track is created
    active = await models.Track.objects.filter(user=user, status__in=ACTIVE_TRACK_STATUSES).acount()
    if active >= settings.MAX_USER_PROCESSES:
        await message.answer(_('max_processes').format(**limits))
        return

    title = (audio.title or audio.file_name or str(int(time.time())))[:TITLE_LENGTH_LIMIT]
    # the worker downloads the file and splits it, so the webhook answers at once
    await models.Track.objects.acreate(user=user, title=title, stem=stem, level=level, file_id=audio.file_id)
    await user.reset_state()
    await message.answer(_('processing'))
