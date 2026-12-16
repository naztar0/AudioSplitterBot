# Copyright (c) 2026 Nazar Taran
import inspect
import logging
import traceback
from collections.abc import Awaitable, Callable, Iterable
from contextlib import suppress
from enum import Enum, IntEnum, StrEnum, auto

from asgiref.sync import sync_to_async
from django import db
from django.conf import settings

from bot import bot

MESSAGE_LENGTH_LIMIT = 4096

logger = logging.getLogger(__name__)


class States(StrEnum):
    # one member per step that waits for text from the user, routed to its function in handle_texts.py
    # (or for an audio file, routed in handle_media.py)
    AUDIO = auto()


class CallbackFuncs(IntEnum):
    NONE = auto()
    MENU = auto()
    HELP = auto()
    LANGUAGE = auto()
    STEM = auto()
    LEVEL = auto()


class ButtonSet(Enum):
    REMOVE = auto()
    BACK = auto()
    INL = auto()
    INL_MENU = auto()
    INL_BACK = auto()
    INL_LANGUAGE = auto()
    INL_LEVEL = auto()


async def stub():
    pass


def _dependency_injection(func: Callable, *args, **kwargs):
    sig = inspect.signature(func)

    func_args = []
    func_kwargs = {}

    for name, param in sig.parameters.items():
        if param.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD:
            if name in kwargs:
                func_args.append(kwargs.pop(name))
            elif param.default != inspect.Parameter.empty:
                func_args.append(param.default)
            else:
                msg = f'Parameter {name} is required'
                raise ValueError(msg)
        elif param.kind == inspect.Parameter.KEYWORD_ONLY:
            if name in kwargs:
                func_kwargs[name] = kwargs.pop(name)
            elif param.default != inspect.Parameter.empty:
                func_kwargs[name] = param.default
            else:
                msg = f'Parameter {name} is required'
                raise ValueError(msg)
        elif param.kind == inspect.Parameter.VAR_POSITIONAL:
            func_args.extend(args)
        elif param.kind == inspect.Parameter.VAR_KEYWORD:
            func_kwargs.update(kwargs)

    return func_args, func_kwargs


def dependency_injection(func: Callable, *args, **kwargs):
    func_args, func_kwargs = _dependency_injection(func, *args, **kwargs)
    if inspect.iscoroutinefunction(func):

        async def wrapper():
            return await func(*func_args, **func_kwargs)

        return wrapper()
    return func(*func_args, **func_kwargs)


def get_instance[T](objects: Iterable[object], cls: type[T], /) -> T | None:
    for obj in objects:
        if isinstance(obj, cls):
            return obj
    return None


async def send_error_notification_message(text: str | None = None):
    # the errors chat (in its forum topic, when one is set) if it is configured, otherwise the first bot admin
    if settings.ERRORS_CHAT_ID:
        chat_id, thread_id = settings.ERRORS_CHAT_ID, settings.ERRORS_CHAT_THREAD_ID or None
    elif settings.DEVS:
        chat_id, thread_id = settings.DEVS[0], None
    else:
        return
    await bot.send_message(
        chat_id=chat_id,
        message_thread_id=thread_id,
        text=text or traceback.format_exc()[-MESSAGE_LENGTH_LIMIT:],
        parse_mode=None,
    )


async def close_old_db_connections():
    # daemons keep their DB connection forever: drop a broken (e.g. after a database restart) or obsolete one
    # before each round of work, as Django does around every request; the next query reconnects
    await sync_to_async(db.close_old_connections)()


async def exec_protected(func: Callable[..., Awaitable], *args, **kwargs):
    try:
        return await func(*args, **kwargs)
    except Exception:
        logger.exception('%s failed', func.__name__)
        # a failed notification (e.g. Telegram is unreachable) must not stop the daemon loops
        with suppress(Exception):
            await send_error_notification_message()


def esc_md(s: object):
    if s is None:
        return ''
    if isinstance(s, str):
        if not s:
            return ''
        return s.replace('_', '\\_').replace('*', '\\*').replace('`', "'").replace('[', '\\[')
    if isinstance(s, dict):
        return {key: esc_md(x) for key, x in s.items()}
    if isinstance(s, list):
        return [esc_md(x) for x in s]
    if isinstance(s, (int, float, bool)):
        return str(s)
    return None


__all__ = [
    'MESSAGE_LENGTH_LIMIT',
    'ButtonSet',
    'CallbackFuncs',
    'States',
    'close_old_db_connections',
    'dependency_injection',
    'esc_md',
    'exec_protected',
    'get_instance',
    'send_error_notification_message',
    'stub',
]
