# Copyright (c) 2026 Nazar Taran
import os

from asgiref.typing import ASGIReceiveCallable, ASGISendCallable, Scope
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'app.settings')
django_app = get_asgi_application()


async def application(scope: Scope, receive: ASGIReceiveCallable, send: ASGISendCallable) -> None:
    if scope['type'] != 'lifespan':
        await django_app(scope, receive, send)
        return
    from bot import runtime  # noqa: PLC0415  # initialize after Django setup

    await receive()
    try:
        runtime.validate_webhook()
        dp = runtime.build_dispatcher(runtime.translations())
        bot = runtime.make_bot()
    except Exception as exc:
        await send({'type': 'lifespan.startup.failed', 'message': type(exc).__name__})
        raise
    async with bot:
        scope.setdefault('state', {})['runtime'] = runtime.Runtime(bot, dp)
        await dp.emit_startup(bot=bot)
        try:
            await send({'type': 'lifespan.startup.complete'})
            await receive()
        finally:
            await dp.emit_shutdown(bot=bot)
    await send({'type': 'lifespan.shutdown.complete'})
