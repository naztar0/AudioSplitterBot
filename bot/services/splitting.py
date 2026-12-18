# Copyright (c) 2026 Nazar Taran
import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.exceptions import (
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.types import FSInputFile
from aiogram.utils.i18n import I18n
from aiohttp import ClientError
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import DatabaseError, close_old_connections
from django.utils.timezone import now
from django.utils.translation import gettext_noop

from bot.models import Track
from bot.models.tracks import Level, Status, Stem
from bot.services import audio, lalalai
from bot.services.tracks import LEASE, MAX_ATTEMPTS, claim, give_up, owned

RENEW_SECONDS = 30
RETRY_DELAY = timedelta(seconds=30)
SEND_ATTEMPTS = 3
SEND_TIMEOUT_SECONDS = 180
# Telegram reports whole seconds, so a file may be up to a second longer than the limit it was checked against
DURATION_SLACK_SECONDS = 1

# the failures that may pass: the track goes back to the queue
TRANSIENT = (
    ClientError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
    TimeoutError,
    lalalai.CaptchaError,
)

logger = logging.getLogger(__name__)


@dataclass
class Result:
    stem: Path  # the stem alone
    rest: Path  # everything but the stem
    duration: int


async def split(source: Path, workdir: Path, track: Track) -> Result:
    original = workdir / 'original.mp3'
    await audio.reencode(source, original)
    duration = await audio.probe_duration(original)
    # the duration checked in the chat came from the sender's client, this one is the file's
    if duration > settings.MAX_AUDIO_DURATION + DURATION_SLACK_SECONDS:
        msg = f'{duration:.0f} s is longer than MAX_AUDIO_DURATION'
        raise audio.SplitError(msg)

    cuts, results = workdir / 'parts', workdir / 'results'
    await asyncio.to_thread(cuts.mkdir)
    parts = await audio.cut(original, duration, cuts)
    options = lalalai.Options(Stem(track.stem), Level(track.level), track.dereverb)
    await lalalai.separate(parts, options, results)

    stem, rest = workdir / 'stem.mp3', workdir / 'rest.mp3'
    await audio.merge([results / 'stem' / x.name for x in parts], track.title, stem)
    await audio.merge([results / 'rest' / x.name for x in parts], track.title, rest)
    return Result(stem, rest, int(await audio.probe_duration(stem)))


async def send(bot: Bot, track: Track, path: Path, caption: str, duration: int) -> None:
    # retried here, as going back to the queue would split the track again
    for attempt in range(1, SEND_ATTEMPTS + 1):
        try:
            await bot.send_chat_action(track.user_id, ChatAction.UPLOAD_DOCUMENT)
            await bot.send_audio(
                track.user_id,
                FSInputFile(path, filename=track.title),
                duration=duration,
                title=track.title,
                caption=caption,
                request_timeout=SEND_TIMEOUT_SECONDS,
            )
        except (TelegramNetworkError, TelegramRetryAfter, TelegramServerError) as exc:
            if attempt == SEND_ATTEMPTS:
                raise
            logger.warning('Track %s was not sent on attempt %s', track.pk, attempt, exc_info=exc)
            await asyncio.sleep(exc.retry_after if isinstance(exc, TelegramRetryAfter) else 2**attempt)
        else:
            return


@asynccontextmanager
async def keep_claim(track: Track) -> AsyncGenerator[None]:
    async def renew() -> None:
        while True:
            await asyncio.sleep(RENEW_SECONDS)
            try:
                await sync_to_async(close_old_connections)()
                await owned(track).aupdate(due=now() + LEASE)
            except DatabaseError:
                logger.warning('Could not renew the claim on track %s', track.pk, exc_info=True)

    task = asyncio.create_task(renew())
    try:
        yield
    finally:
        task.cancel()


async def process(bot: Bot, i18n: I18n, track: Track) -> None:
    locale = track.user.language if track.user.language in i18n.locales else 'en'
    with TemporaryDirectory(prefix=f'track-{track.pk}-') as folder:
        workdir = Path(folder)
        source = workdir / 'source'
        await bot.download(track.file_id or '', source)
        result = await split(source, workdir, track)
        captions = (result.stem, gettext_noop('result_stem')), (result.rest, gettext_noop('result_no_stem'))
        for path, caption in captions:
            await send(bot, track, path, i18n.gettext(caption, locale=locale), result.duration)


async def split_next(bot: Bot, i18n: I18n) -> bool:
    """Split the next due track. Return False if there is none, raise what made one fail for good."""
    track = await claim()
    if track is None:
        return False
    try:
        async with keep_claim(track):
            await process(bot, i18n, track)
    except TelegramForbiddenError:
        # the user has blocked the bot: there is nobody to send the result or the error to
        await owned(track).aupdate(status=Status.FAILED)
    except TRANSIENT as exc:
        if track.attempts >= MAX_ATTEMPTS:
            await sync_to_async(give_up)(track)
            raise
        logger.warning('Track %s failed on attempt %s', track.pk, track.attempts, exc_info=exc)
        await owned(track).aupdate(status=Status.QUEUED, due=now() + RETRY_DELAY * track.attempts)
    except Exception:
        await sync_to_async(give_up)(track)
        raise
    else:
        await owned(track).aupdate(status=Status.DONE)
    return True
