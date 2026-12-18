# Copyright (c) 2026 Nazar Taran
import asyncio
import secrets
import time
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

import aiohttp
from django.conf import settings

from bot.models.tracks import Level, Stem
from bot.services.audio import SplitError

LALALAI_URL = 'https://www.lalal.ai/api'
CAPSOLVER_URL = 'https://api.capsolver.com'

POLL_SECONDS = 3
CAPTCHA_TIMEOUT_SECONDS = 120
SPLIT_TIMEOUT_SECONDS = 600
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=10)
TRANSFER_TIMEOUT = aiohttp.ClientTimeout(total=60)

# the headers lalal.ai's own site sends to its API, together with a new x-request-id for every request
HEADERS = {
    'x-site-id': 'lalalai',
    'Referer': 'https://www.lalal.ai/',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/159.0.0.0 Safari/537.36'
    ),
}

# lalal.ai's separation model is andromeda, except for these stems
SPLITTERS = {
    Stem.VOICE: 'cepheus',
    Stem.SYNTHESIZER: 'phoenix',
    Stem.STRINGS: 'phoenix',
    Stem.WIND: 'phoenix',
}


class CaptchaError(Exception):
    """capsolver.com didn't solve the captcha, which may work on another try."""


@dataclass(frozen=True)
class Options:
    stem: Stem
    # lalal.ai takes other values of these two for the voice stem only
    level: Level = Level.MIDDLE
    dereverb: bool = False


async def ask_capsolver(session: aiohttp.ClientSession, method: str, data: dict) -> dict:
    payload = {'clientKey': settings.CAPSOLVER_API_KEY, **data}
    async with session.post(f'{CAPSOLVER_URL}/{method}', json=payload, timeout=REQUEST_TIMEOUT) as response:
        res = await response.json()
    if res.get('errorId'):
        msg = f'capsolver {method}: {res.get("errorCode")}'
        raise CaptchaError(msg)
    return res


async def solve_captcha(session: aiohttp.ClientSession) -> str:
    task = {
        'type': 'AntiTurnstileTaskProxyLess',
        'websiteURL': settings.SERVICE_TURNSTILE_URL,
        'websiteKey': settings.SERVICE_TURNSTILE_TOKEN,
    }
    task_id = (await ask_capsolver(session, 'createTask', {'task': task}))['taskId']
    deadline = time.monotonic() + CAPTCHA_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        await asyncio.sleep(POLL_SECONDS)
        res = await ask_capsolver(session, 'getTaskResult', {'taskId': task_id})
        if res['status'] == 'ready':
            return res['solution']['token']
    msg = f'capsolver task {task_id} not solved in {CAPTCHA_TIMEOUT_SECONDS} s'
    raise CaptchaError(msg)


async def ask_lalalai(session: aiohttp.ClientSession, endpoint: str, data: dict, file_id: str | None = None) -> dict:
    headers = {**HEADERS, 'x-request-id': secrets.token_hex(16)}
    request = session.post(f'{LALALAI_URL}/{endpoint}/', data=data, headers=headers, timeout=REQUEST_TIMEOUT)
    async with request as response:
        res = await response.json()
    if res.get('status') != 'success':
        msg = f'lalal.ai {endpoint}: {res.get("error")}'
        raise SplitError(msg)
    if file_id is not None and 'result' in res:
        task = res['result'][file_id]['task']
        if task['state'] == 'error':
            msg = f'lalal.ai {endpoint}: {task.get("error")}'
            raise SplitError(msg)
    return res


async def upload(session: aiohttp.ClientSession, part: Path) -> str:
    res = await ask_lalalai(session, 'upload/multipart/create', {'file_name': part.name, 'parts_count': 1})
    content = await asyncio.to_thread(part.read_bytes)
    # an empty content type instead of aiohttp's application/octet-stream, as lalal.ai's own site sends
    request = session.put(res['upload_urls'][0], data=content, headers={'content-type': ''}, timeout=TRANSFER_TIMEOUT)
    async with request as response:
        if response.status != HTTPStatus.OK:
            msg = f'lalal.ai upload: HTTP {response.status}'
            raise SplitError(msg)
    done = {'file_id': res['file_id'], 'upload_id': res['upload_id']}
    await ask_lalalai(session, 'upload/multipart/complete', done)
    return res['file_id']


async def download(session: aiohttp.ClientSession, url: str, target: Path) -> None:
    async with session.get(url, timeout=TRANSFER_TIMEOUT) as response:
        response.raise_for_status()
        content = await response.read()
    await asyncio.to_thread(target.write_bytes, content)


async def separate_part(session: aiohttp.ClientSession, part: Path, options: Options, results: Path) -> None:
    file_id = await upload(session, part)
    data = {
        'id': file_id,
        'stem': options.stem.value,
        'splitter': SPLITTERS.get(options.stem, 'andromeda'),
        'noise_cancelling_level': options.level.value,
        'dereverb_enabled': 'true' if options.dereverb else 'false',
        'enhanced_processing_enabled': 'false',
        'multivocal': '',
        'with_segments': 'false',
        'turnstile-response': await solve_captcha(session),
    }
    await ask_lalalai(session, 'preview', data, file_id)

    deadline = time.monotonic() + SPLIT_TIMEOUT_SECONDS
    while True:
        res = await ask_lalalai(session, 'check', {'id': file_id}, file_id)
        if preview := res['result'][file_id].get('preview'):
            break
        if time.monotonic() > deadline:
            msg = f'lalal.ai did not split {part.name} in {SPLIT_TIMEOUT_SECONDS} s'
            raise TimeoutError(msg)
        await asyncio.sleep(POLL_SECONDS)
    await download(session, preview['stem_track'], results / 'stem' / part.name)
    await download(session, preview['back_track'], results / 'rest' / part.name)


async def separate(parts: list[Path], options: Options, results: Path) -> None:
    """Save the stem of every part into results/stem and everything else into results/rest."""
    for name in ('stem', 'rest'):
        await asyncio.to_thread((results / name).mkdir, parents=True)
    async with aiohttp.ClientSession(headers={'User-Agent': HEADERS['User-Agent']}) as session:
        try:
            async with asyncio.TaskGroup() as group:
                for part in parts:
                    group.create_task(separate_part(session, part, options, results))
        except ExceptionGroup as exc:
            # one failed part fails the track (the group has cancelled the others), the caller gets that failure
            raise exc.exceptions[0] from None
