# Copyright (c) 2026 Nazar Taran
import asyncio
import logging
import sys
import tempfile
from contextlib import suppress
from os import environ
from pathlib import Path
from typing import TYPE_CHECKING

from aiogram import enums, exceptions, types
from django import setup

if TYPE_CHECKING:
    from bot import models

ROUND_INTERVAL_SECONDS = 5

logger = logging.getLogger(__name__)


async def requeue_interrupted_tracks():
    # the tracks the worker was splitting when it stopped start over (there is one worker, so nobody else has them)
    count = await models.Track.objects.filter(status=TrackStatus.PROCESSING).aupdate(status=TrackStatus.QUEUED)
    if count:
        logger.warning('Requeued %s interrupted tracks', count)


async def claim_track() -> 'models.Track | None':
    queued = models.Track.objects.filter(status=TrackStatus.QUEUED).select_related('user').order_by('id')
    while track := await queued.afirst():
        if await models.Track.objects.filter(id=track.id, status=TrackStatus.QUEUED).aupdate(
            status=TrackStatus.PROCESSING
        ):
            return track
    return None


async def send_result(track: 'models.Track', result: 'utils.SplitResult'):
    user = track.user
    await bot.send_chat_action(user.user_id, enums.ChatAction.UPLOAD_DOCUMENT)
    await bot.send_audio(
        user.user_id,
        types.FSInputFile(result.stem, filename=track.title),
        duration=result.duration,
        title=track.title,
        caption=user.gettext('result_stem'),
    )
    await bot.send_chat_action(user.user_id, enums.ChatAction.UPLOAD_DOCUMENT)
    await bot.send_audio(
        user.user_id,
        types.FSInputFile(result.no_stem, filename=track.title),
        duration=result.duration,
        title=track.title,
        caption=user.gettext('result_no_stem'),
    )


async def split_and_send(track: 'models.Track', file_id: str):
    # the files of a track live only while it is processed
    with tempfile.TemporaryDirectory(prefix=f'track-{track.id}-') as workdir:
        source = Path(workdir) / 'source'
        await bot.download(file_id, source)
        result = await utils.split_track(source, Path(workdir), track.title, Stem(track.stem), Level(track.level))
        await send_result(track, result)


async def process_track(track: 'models.Track'):
    user = track.user
    status = TrackStatus.FAILED
    try:
        if track.file_id:
            await split_and_send(track, track.file_id)
            status = TrackStatus.DONE
        else:
            # only the tracks imported from V1 have no file, and the import queues none of them
            logger.error('Track %s has no file_id', track.id)
    except exceptions.TelegramForbiddenError:
        # the user has blocked the bot: there is nobody to send the result or the error to
        logger.info('Track %s: user %s has blocked the bot', track.id, user.user_id)
    except Exception:
        logger.exception('Track %s failed', track.id)
        with suppress(Exception):
            await utils.send_error_notification_message()
        with suppress(exceptions.TelegramAPIError):
            await bot.send_message(user.user_id, user.gettext('error_processing'))
    await models.Track.objects.filter(id=track.id, status=TrackStatus.PROCESSING).aupdate(status=status)


async def process_tracks():
    # one track at a time, the oldest first, until the queue is empty
    while track := await claim_track():
        await process_track(track)


async def main():
    await utils.exec_protected(requeue_interrupted_tracks)
    executable = (process_tracks,)
    while True:
        await utils.close_old_db_connections()
        for exe in executable:
            await utils.exec_protected(exe)
        await asyncio.sleep(ROUND_INTERVAL_SECONDS)


if __name__ == '__main__':
    sys.path.append('')
    environ.setdefault('DJANGO_SETTINGS_MODULE', 'app.settings')
    setup()
    # the bot package reads the settings and the models when it is imported, so only after setup()
    from bot import bot, models, utils
    from bot.types import Level, Stem, TrackStatus

    asyncio.run(main())
