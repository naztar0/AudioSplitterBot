# Copyright (c) 2026 Nazar Taran
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from bot.models import Track
from bot.models.tracks import Level, Stem
from bot.services import audio, lalalai, splitting


class PartTests(SimpleTestCase):
    def test_starts(self):
        for duration, starts in {
            3: [0],
            60: [0],
            60.5: [0],
            61: [0, 59],
            118: [0, 59],
            120: [0, 59, 118],
            360: [0, 59, 118, 177, 236, 295, 354],
        }.items():
            with self.subTest(duration=duration):
                self.assertEqual(audio.part_starts(duration), starts)


@skipUnless(shutil.which('ffmpeg'), 'requires ffmpeg')
class PipelineTests(SimpleTestCase):
    def setUp(self):
        self.workdir = Path(self.enterContext(TemporaryDirectory()))
        self.track = Track(title='Тест "title"', stem='voice', level=2, dereverb=True)
        self.parts: list[str] = []
        self.enterContext(patch.object(lalalai, 'separate', self.separate))

    async def separate(self, parts: list[Path], options: lalalai.Options, results: Path) -> None:
        self.options = options
        self.parts = [x.name for x in parts]
        for name in ('stem', 'rest'):
            shutil.copytree(parts[0].parent, results / name)

    async def make_source(self, duration: float) -> Path:
        # an mp3 with a cover, the way music often comes from Telegram
        cover, source = self.workdir / 'cover.jpg', self.workdir / 'source'
        await audio.run_ffmpeg('ffmpeg', '-f', 'lavfi', '-i', 'color=c=red:s=64x64', '-frames:v', '1', cover)
        tone = ('-f', 'lavfi', '-i', f'sine=duration={duration}', '-i', cover, '-map', '0:a', '-map', '1:v')
        await audio.run_ffmpeg('ffmpeg', *tone, '-c:v', 'copy', '-disposition:v', 'attached_pic', '-f', 'mp3', source)
        return source

    async def test_long_track(self):
        result = await splitting.split(await self.make_source(150), self.workdir, self.track)
        self.assertEqual(self.parts, ['part_0.mp3', 'part_1.mp3', 'part_2.mp3'])
        self.assertEqual(self.options, lalalai.Options(Stem.VOICE, Level.HIGH, dereverb=True))
        self.assertEqual(result.duration, 150)
        self.assertAlmostEqual(await audio.probe_duration(result.rest), 150, delta=0.5)
        entries = ('-show_entries', 'format_tags=title:stream=codec_name', '-of', 'json')
        probe = json.loads(await audio.run_ffmpeg('ffprobe', '-v', 'error', *entries, result.stem))
        self.assertEqual(probe['format']['tags']['title'], self.track.title)
        self.assertEqual([x['codec_name'] for x in probe['streams']], ['mp3'])

    @override_settings(MAX_AUDIO_DURATION=20)
    async def test_duration_limit_allows_for_whole_seconds(self):
        result = await splitting.split(await self.make_source(20.8), self.workdir, self.track)
        self.assertEqual((self.parts, result.duration), (['part_0.mp3'], 20))

    @override_settings(MAX_AUDIO_DURATION=20)
    async def test_longer_than_reported(self):
        source = await self.make_source(25)
        with self.assertRaisesRegex(audio.SplitError, 'MAX_AUDIO_DURATION'):
            await splitting.split(source, self.workdir, self.track)

    async def test_broken_file(self):
        source = self.workdir / 'source'
        source.write_bytes(b'not audio')
        with self.assertRaisesRegex(audio.SplitError, 'ffmpeg exited'):
            await splitting.split(source, self.workdir, self.track)
