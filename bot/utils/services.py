# Copyright (c) 2026 Nazar Taran
# the business logic of the bot that isn't about Telegram, called by the handlers (and the daemons, if any)
import asyncio
import logging
import time
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

import aiohttp
from django.conf import settings

from bot.types import Level, Stem

logger = logging.getLogger(__name__)

BYTES_IN_MB = 1024 * 1024
SECONDS_IN_MINUTE = 60

# lalal.ai splits only a minute of audio for free, so a track goes there in parts of a minute that overlap by a
# second, and the results are crossfaded back together over that second
PART_SECONDS = 60
PART_OVERLAP_SECONDS = 1
# a last part this short is almost all overlap with the one before it
MIN_PART_SECONDS = 2

# timeouts, network errors and unsolved captchas are retried, lalal.ai's own errors are not
LALALAI_ATTEMPTS = 3
POLL_INTERVAL_SECONDS = 3
CAPTCHA_TIMEOUT_SECONDS = 120
SPLIT_TIMEOUT_SECONDS = 600
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=10)
TRANSFER_TIMEOUT = aiohttp.ClientTimeout(total=60)

LALALAI_API_URL = 'https://www.lalal.ai/api'
# the headers of lalal.ai's own site
LALALAI_HEADERS = {
    'x-request-id': 'lalalai',
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/156.0.0.0 Safari/537.36'
    ),
}
# lalal.ai's separation model for every stem, and the stems that get its enhanced processing
SPLITTERS = {
    Stem.VOCALS: 'perseus',
    Stem.VOICE: 'perseus',
    Stem.DRUM: 'perseus',
    Stem.BASS: 'perseus',
    Stem.ELECTRIC_GUITAR: 'perseus',
    Stem.ACOUSTIC_GUITAR: 'perseus',
    Stem.PIANO: 'perseus',
    Stem.SYNTHESIZER: 'phoenix',
    Stem.STRINGS: 'phoenix',
    Stem.WIND: 'phoenix',
}
ENHANCED_STEMS = {Stem.VOCALS, Stem.DRUM, Stem.ELECTRIC_GUITAR, Stem.ACOUSTIC_GUITAR, Stem.PIANO}

CAPSOLVER_API_URL = 'https://api.capsolver.com'
CAPSOLVER_TASK_TYPE = 'AntiTurnstileTaskProxyLess'


class SplitError(Exception):
    # lalal.ai rejected a part, or ffmpeg failed
    pass


class CaptchaError(Exception):
    pass


@dataclass
class SplitResult:
    stem: Path  # the stem alone
    no_stem: Path  # everything but the stem
    duration: int


def format_limits():
    # the values of the {placeholders} in the texts that name the limits
    return {
        'size': f'{settings.MAX_FILE_SIZE / BYTES_IN_MB:g}',
        'minutes': f'{settings.MAX_AUDIO_DURATION / SECONDS_IN_MINUTE:g}',
        'seconds': settings.MIN_AUDIO_DURATION,
        'processes': settings.MAX_USER_PROCESSES,
    }


async def run_ffmpeg(program: str, *args: str | Path) -> bytes:
    # no stdin: ffmpeg reads keyboard commands from it ("q" stops the encoding)
    process = await asyncio.create_subprocess_exec(
        program,
        *map(str, args),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode:
        msg = f'{program} exited with {process.returncode}: {stderr.decode(errors="replace")[-1000:]}'
        raise SplitError(msg)
    return stdout


async def probe_duration(path: Path) -> float:
    output = await run_ffmpeg('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path)
    try:
        return float(output)
    except ValueError:
        msg = f'ffprobe found no duration in {path.name}: {output[:100]!r}'
        raise SplitError(msg) from None


def get_part_starts(duration: float) -> list[int]:
    starts = [0]
    while starts[-1] + PART_SECONDS < duration:
        starts.append(starts[-1] + PART_SECONDS - PART_OVERLAP_SECONDS)
    if len(starts) > 1 and duration - starts[-1] < MIN_PART_SECONDS:
        starts.pop()
    return starts


async def cut_parts(source: Path, duration: float, parts_dir: Path) -> list[Path]:
    parts = []
    for i, start in enumerate(get_part_starts(duration)):
        part = parts_dir / f'part_{i}.mp3'
        trim = f'atrim=start={start}:duration={PART_SECONDS}'
        await run_ffmpeg('ffmpeg', '-i', source, '-vn', '-af', trim, '-loglevel', 'error', '-y', part)
        parts.append(part)
    return parts


async def merge_parts(parts: list[Path], title: str, target: Path):
    if len(parts) == 1:
        await asyncio.to_thread(parts[0].rename, target)
        return
    inputs = [arg for part in parts for arg in ('-i', part)]
    # [0][1] -> [a1], [a1][2] -> [a2]..., the last one unlabeled goes to the output
    chain = []
    for i in range(1, len(parts)):
        left = '[0]' if i == 1 else f'[a{i - 1}]'
        label = f'[a{i}]' if i < len(parts) - 1 else ''
        chain.append(f'{left}[{i}]acrossfade=d={PART_OVERLAP_SECONDS}:c1=nofade:c2=cub{label}')
    await run_ffmpeg(
        'ffmpeg',
        *inputs,
        '-filter_complex',
        ';'.join(chain),
        '-c:a',
        'libmp3lame',
        '-q:a',
        '2',
        '-metadata',
        f'title={title}',
        '-loglevel',
        'error',
        '-y',
        target,
    )


async def capsolver_request(session: aiohttp.ClientSession, method: str, data: dict) -> dict:
    payload = {'clientKey': settings.CAPSOLVER_API_KEY, **data}
    async with session.post(f'{CAPSOLVER_API_URL}/{method}', json=payload, timeout=REQUEST_TIMEOUT) as response:
        res = await response.json()
    if res.get('errorId'):
        msg = f'capsolver {method}: {res.get("errorCode")}'
        raise CaptchaError(msg)
    return res


async def solve_captcha(session: aiohttp.ClientSession) -> str:
    task = {
        'type': CAPSOLVER_TASK_TYPE,
        'websiteURL': settings.SERVICE_TURNSTILE_URL,
        'websiteKey': settings.SERVICE_TURNSTILE_TOKEN,
    }
    task_id = (await capsolver_request(session, 'createTask', {'task': task}))['taskId']
    deadline = time.monotonic() + CAPTCHA_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
        res = await capsolver_request(session, 'getTaskResult', {'taskId': task_id})
        if res['status'] == 'ready':
            return res['solution']['token']
    msg = f'capsolver task {task_id} not solved in {CAPTCHA_TIMEOUT_SECONDS} s'
    raise CaptchaError(msg)


async def lalalai_request(session: aiohttp.ClientSession, endpoint: str, data: dict, file_id: str | None = None):
    async with session.post(f'{LALALAI_API_URL}/{endpoint}/', data=data, timeout=REQUEST_TIMEOUT) as response:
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


async def download(session: aiohttp.ClientSession, url: str, target: Path):
    async with session.get(url, timeout=TRANSFER_TIMEOUT) as response:
        response.raise_for_status()
        content = await response.read()
    await asyncio.to_thread(target.write_bytes, content)


async def separate_part(session: aiohttp.ClientSession, part: Path, stem: Stem, level: Level, results_dir: Path):
    res = await lalalai_request(session, 'upload/multipart/create', {'file_name': part.name, 'parts_count': 1})
    file_id, upload_id, upload_url = res['file_id'], res['upload_id'], res['upload_urls'][0]
    content = await asyncio.to_thread(part.read_bytes)
    # an empty content type instead of aiohttp's application/octet-stream, as V1 uploaded the parts
    upload = session.put(upload_url, data=content, headers={'content-type': ''}, timeout=TRANSFER_TIMEOUT)
    async with upload as response:
        if response.status != HTTPStatus.OK:
            msg = f'lalal.ai upload: HTTP {response.status}'
            raise SplitError(msg)
    await lalalai_request(session, 'upload/multipart/complete', {'file_id': file_id, 'upload_id': upload_id})

    data = {
        'id': file_id,
        'stem': stem,
        'splitter': SPLITTERS[stem],
        'enhanced_processing_enabled': str(stem in ENHANCED_STEMS).lower(),
        'dereverb_enabled': 'false',
        'noise_canceling_level': int(level),
        'with_segments': 'false',
        'turnstile-response': await solve_captcha(session),
    }
    await lalalai_request(session, 'preview', data, file_id)

    deadline = time.monotonic() + SPLIT_TIMEOUT_SECONDS
    while True:
        res = await lalalai_request(session, 'check', {'id': file_id}, file_id)
        if preview := res['result'][file_id].get('preview'):
            break
        if time.monotonic() > deadline:
            msg = f'lalal.ai did not split {part.name} in {SPLIT_TIMEOUT_SECONDS} s'
            raise TimeoutError(msg)
        await asyncio.sleep(POLL_INTERVAL_SECONDS)

    await download(session, preview['stem_track'], results_dir / 'stem' / part.name)
    await download(session, preview['back_track'], results_dir / 'no_stem' / part.name)


async def separate_parts(parts: list[Path], stem: Stem, level: Level, results_dir: Path):
    async with aiohttp.ClientSession(headers=LALALAI_HEADERS) as session:
        try:
            async with asyncio.TaskGroup() as group:
                for part in parts:
                    group.create_task(separate_part(session, part, stem, level, results_dir))
        except ExceptionGroup as e:
            # one failed part fails the track (the group has cancelled the others), the caller gets that failure
            raise e.exceptions[0] from None


async def split_track(source: Path, workdir: Path, title: str, stem: Stem, level: Level) -> SplitResult:
    original = workdir / 'original.mp3'
    # a re-encoded copy first (V1 added this step against damaged files), which also drops the cover art
    await run_ffmpeg(
        'ffmpeg', '-i', source, '-vn', '-c:a', 'libmp3lame', '-q:a', '2', '-loglevel', 'error', '-y', original
    )
    duration = await probe_duration(original)
    # the duration Telegram reported comes from the sender's client, this one is the file's
    if duration > settings.MAX_AUDIO_DURATION:
        msg = f'{duration:.0f} s is longer than MAX_AUDIO_DURATION'
        raise SplitError(msg)

    parts_dir, results_dir = workdir / 'parts', workdir / 'results'
    for directory in (parts_dir, results_dir / 'stem', results_dir / 'no_stem'):
        await asyncio.to_thread(directory.mkdir, parents=True)
    parts = await cut_parts(original, duration, parts_dir)

    for attempt in range(1, LALALAI_ATTEMPTS + 1):
        try:
            await separate_parts(parts, stem, level, results_dir)
            break
        except (TimeoutError, CaptchaError, aiohttp.ClientError):
            if attempt == LALALAI_ATTEMPTS:
                raise
            logger.warning('lalal.ai attempt %s of %s failed', attempt, LALALAI_ATTEMPTS, exc_info=True)

    result = SplitResult(stem=workdir / 'stem.mp3', no_stem=workdir / 'no_stem.mp3', duration=0)
    await merge_parts([results_dir / 'stem' / x.name for x in parts], title, result.stem)
    await merge_parts([results_dir / 'no_stem' / x.name for x in parts], title, result.no_stem)
    result.duration = int(await probe_duration(result.stem))
    return result


__all__ = [
    'CaptchaError',
    'SplitError',
    'SplitResult',
    'format_limits',
    'split_track',
]
