# Copyright (c) 2026 Nazar Taran
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestServer
from aiohttp.typedefs import Handler
from django.conf import settings
from django.test import SimpleTestCase

from bot.models.tracks import Level, Stem
from bot.services import lalalai
from bot.services.audio import SplitError


class FakeServices:
    """lalal.ai and capsolver.com as the client sees them. An uploaded file's ID is its name."""

    def __init__(self):
        self.uploads: dict[str, bytes] = {}
        self.previews: dict[str, dict] = {}
        self.checks: dict[str, int] = {}
        self.api_headers: list[dict[str, str]] = []
        self.other_headers: list[dict[str, str]] = []
        self.upload_status = 200
        self.captcha_error = 0
        self.failing = ''
        app = web.Application(middlewares=[self.record])
        app.add_routes(
            [
                web.post('/api/upload/multipart/create/', self.create),
                web.put('/storage/{name}', self.store),
                web.post('/api/upload/multipart/complete/', self.complete),
                web.post('/api/preview/', self.preview),
                web.post('/api/check/', self.check),
                web.get('/results/{kind}/{name}', self.result),
                web.post('/capsolver/createTask', self.create_task),
                web.post('/capsolver/getTaskResult', self.get_task),
            ]
        )
        self.server = TestServer(app)

    @web.middleware
    async def record(self, request: web.Request, handler: Handler) -> web.StreamResponse:
        seen = self.api_headers if request.path.startswith('/api/') else self.other_headers
        seen.append({name.lower(): value for name, value in request.headers.items()})
        return await handler(request)

    async def create(self, request: web.Request) -> web.Response:
        name = str((await request.post())['file_name'])
        url = str(self.server.make_url(f'/storage/{name}'))
        return web.json_response({'status': 'success', 'file_id': name, 'upload_id': 'u', 'upload_urls': [url]})

    async def store(self, request: web.Request) -> web.Response:
        self.uploads[request.match_info['name']] = await request.read()
        return web.Response(status=self.upload_status)

    async def complete(self, request: web.Request) -> web.Response:
        known = (await request.post())['file_id'] in self.uploads
        return web.json_response({'status': 'success'} if known else {'status': 'error', 'error': 'unknown file'})

    async def preview(self, request: web.Request) -> web.Response:
        form = dict(await request.post())
        self.previews[str(form['id'])] = form
        return web.json_response({'status': 'success'})

    async def check(self, request: web.Request) -> web.Response:
        name = str((await request.post())['id'])
        self.checks[name] = self.checks.get(name, 0) + 1
        if name == self.failing:
            file: dict = {'task': {'state': 'error', 'error': 'bad audio'}, 'preview': None}
        elif self.checks[name] == 1:
            file = {'task': {'state': 'progress'}, 'preview': None}
        else:
            urls = {k: str(self.server.make_url(f'/results/{k}/{name}')) for k in ('stem_track', 'back_track')}
            file = {'task': {'state': 'success'}, 'preview': urls}
        return web.json_response({'status': 'success', 'result': {name: file}})

    async def result(self, request: web.Request) -> web.Response:
        return web.Response(body=request.match_info['kind'].encode() + self.uploads[request.match_info['name']])

    async def create_task(self, request: web.Request) -> web.Response:
        body = await request.json()
        if self.captcha_error or body['clientKey'] != settings.CAPSOLVER_API_KEY:
            return web.json_response({'errorId': 1, 'errorCode': 'ERROR_ZERO_BALANCE'})
        return web.json_response({'errorId': 0, 'taskId': body['task']['websiteKey']})

    async def get_task(self, request: web.Request) -> web.Response:
        token = f'solved {(await request.json())["taskId"]}'
        return web.json_response({'errorId': 0, 'status': 'ready', 'solution': {'token': token}})


class LalalaiTests(SimpleTestCase):
    def setUp(self):
        self.workdir = Path(self.enterContext(TemporaryDirectory()))
        self.results = self.workdir / 'results'
        self.parts = [self.workdir / f'part_{i}.mp3' for i in range(2)]
        for part in self.parts:
            part.write_bytes(part.name.encode())

    async def separate(self, fake: FakeServices, options: lalalai.Options | None = None) -> None:
        async with fake.server as server:
            urls = {'LALALAI_URL': str(server.make_url('/api')), 'CAPSOLVER_URL': str(server.make_url('/capsolver'))}
            with patch.multiple(lalalai, POLL_SECONDS=0.01, **urls):
                await lalalai.separate(self.parts, options or lalalai.Options(Stem.VOCALS), self.results)

    async def test_every_part_is_split(self):
        fake = FakeServices()
        await self.separate(fake)
        for part in self.parts:
            self.assertEqual((self.results / 'stem' / part.name).read_bytes(), b'stem_track' + part.name.encode())
            self.assertEqual((self.results / 'rest' / part.name).read_bytes(), b'back_track' + part.name.encode())
        self.assertEqual(
            fake.previews['part_0.mp3'],
            {
                'id': 'part_0.mp3',
                'stem': 'vocals',
                'splitter': 'andromeda',
                'noise_cancelling_level': '1',
                'dereverb_enabled': 'false',
                'enhanced_processing_enabled': 'false',
                'multivocal': '',
                'with_segments': 'false',
                'turnstile-response': f'solved {settings.SERVICE_TURNSTILE_TOKEN}',
            },
        )

    async def test_headers(self):
        fake = FakeServices()
        await self.separate(fake)
        expected = {name.lower(): value for name, value in lalalai.HEADERS.items()}
        for headers in fake.api_headers:
            self.assertEqual(headers, {**headers, **expected})
            self.assertRegex(headers['x-request-id'], r'^[0-9a-f]{32}$')
        self.assertEqual(len({x['x-request-id'] for x in fake.api_headers}), len(fake.api_headers))
        # capsolver.com and the file storage don't get them
        for headers in fake.other_headers:
            self.assertFalse({'x-request-id', 'x-site-id', 'referer'} & set(headers))

    async def test_voice_options(self):
        for level, dereverb in ((Level.LOW, False), (Level.HIGH, True)):
            fake = FakeServices()
            self.results = self.workdir / str(level.value)
            await self.separate(fake, lalalai.Options(Stem.VOICE, level, dereverb))
            form = fake.previews['part_1.mp3']
            self.assertEqual((form['stem'], form['splitter']), ('voice', 'cepheus'))
            self.assertEqual(form['noise_cancelling_level'], str(level.value))
            self.assertEqual(form['dereverb_enabled'], str(dereverb).lower())

    async def test_splitter_of_every_stem(self):
        splitters = {}
        for stem in Stem:
            fake = FakeServices()
            self.results = self.workdir / stem.value
            await self.separate(fake, lalalai.Options(stem))
            splitters[stem.value] = fake.previews['part_0.mp3']['splitter']
        phoenix = dict.fromkeys(('synthesizer', 'strings', 'wind'), 'phoenix')
        andromeda = dict.fromkeys(
            ('vocals', 'drum', 'bass', 'guitar', 'electric_guitar', 'acoustic_guitar', 'piano'), 'andromeda'
        )
        self.assertEqual(splitters, {'voice': 'cepheus', **phoenix, **andromeda})

    async def test_failed_part_fails_the_track(self):
        fake = FakeServices()
        fake.failing = 'part_1.mp3'
        with self.assertRaisesRegex(SplitError, 'bad audio'):
            await self.separate(fake)

    async def test_rejected_upload(self):
        fake = FakeServices()
        fake.upload_status = 403
        with self.assertRaisesRegex(SplitError, 'HTTP 403'):
            await self.separate(fake)

    async def test_captcha_failure(self):
        fake = FakeServices()
        fake.captcha_error = 1
        with self.assertRaisesRegex(lalalai.CaptchaError, 'ERROR_ZERO_BALANCE'):
            await self.separate(fake)
        self.assertEqual(fake.previews, {})
