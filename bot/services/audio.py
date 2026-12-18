# Copyright (c) 2026 Nazar Taran
import asyncio
from contextlib import suppress
from pathlib import Path

# lalal.ai splits only a minute of audio for free, so a track goes there in parts of a minute that overlap by a
# second, and the results are crossfaded back together over that second
PART_SECONDS = 60
PART_OVERLAP_SECONDS = 1
# a last part this short is almost all overlap with the one before it
MIN_PART_SECONDS = 2


class SplitError(Exception):
    """The track can't be split, so trying again won't help."""


async def run_ffmpeg(program: str, *args: str | Path) -> bytes:
    # no stdin: ffmpeg reads keyboard commands from it ("q" stops the encoding)
    process = await asyncio.create_subprocess_exec(
        program,
        *map(str, args),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await process.communicate()
    finally:
        # a cancelled track must not leave its ffmpeg running
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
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


async def reencode(source: Path, target: Path) -> None:
    # V1 added this step against damaged files; it also drops the cover art
    await run_ffmpeg(
        'ffmpeg', '-i', source, '-vn', '-c:a', 'libmp3lame', '-q:a', '2', '-loglevel', 'error', '-y', target
    )


def part_starts(duration: float) -> list[int]:
    starts = [0]
    while starts[-1] + PART_SECONDS < duration:
        starts.append(starts[-1] + PART_SECONDS - PART_OVERLAP_SECONDS)
    if len(starts) > 1 and duration - starts[-1] < MIN_PART_SECONDS:
        starts.pop()
    return starts


async def cut(source: Path, duration: float, folder: Path) -> list[Path]:
    parts = []
    for i, start in enumerate(part_starts(duration)):
        part = folder / f'part_{i}.mp3'
        trim = f'atrim=start={start}:duration={PART_SECONDS}'
        await run_ffmpeg('ffmpeg', '-i', source, '-vn', '-af', trim, '-loglevel', 'error', '-y', part)
        parts.append(part)
    return parts


async def merge(parts: list[Path], title: str, target: Path) -> None:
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
    encoding = ('-c:a', 'libmp3lame', '-q:a', '2', '-metadata', f'title={title}')
    await run_ffmpeg(
        'ffmpeg', *inputs, '-filter_complex', ';'.join(chain), *encoding, '-loglevel', 'error', '-y', target
    )
