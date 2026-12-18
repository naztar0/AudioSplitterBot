# Copyright (c) 2026 Nazar Taran
from datetime import timedelta
from enum import Enum, auto
from uuid import uuid4

from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import transaction
from django.db.models import F, QuerySet
from django.utils.timezone import now
from django.utils.translation import gettext_noop

from bot.models import Delivery, Track, User
from bot.models.tracks import ACTIVE, Status

# User.state while the bot waits for an audio file, with the choice (stem, level, dereverb) in state_data
AWAIT_AUDIO = 'audio'

# a killed worker's track goes to the next one after this time, a working one renews its claim well before
LEASE = timedelta(minutes=2)
MAX_ATTEMPTS = 3

BYTES_IN_MB = 1024 * 1024
SECONDS_IN_MINUTE = 60


class Submission(Enum):
    QUEUED = auto()
    LIMIT = auto()  # the user has MAX_USER_PROCESSES unfinished tracks
    UNEXPECTED = auto()  # the user hasn't chosen a stem


def limits() -> dict[str, str | int]:
    # the values of the {placeholders} in the texts that name the limits
    return {
        'size': f'{settings.MAX_FILE_SIZE / BYTES_IN_MB:g}',
        'minutes': f'{settings.MAX_AUDIO_DURATION / SECONDS_IN_MINUTE:g}',
        'seconds': settings.MIN_AUDIO_DURATION,
        'processes': settings.MAX_USER_PROCESSES,
    }


@sync_to_async
@transaction.atomic
def submit(user_id: int, message_id: int, file_id: str, title: str) -> Submission:
    # updates of one user may run at the same time: the lock keeps their tracks within the limit
    user = User.objects.select_for_update().get(pk=user_id)
    if Track.objects.filter(user=user, message_id=message_id).exists():
        return Submission.QUEUED
    if user.state != AWAIT_AUDIO:
        return Submission.UNEXPECTED
    if Track.objects.filter(user=user, status__in=ACTIVE).count() >= settings.MAX_USER_PROCESSES:
        return Submission.LIMIT
    Track.objects.create(user=user, message_id=message_id, file_id=file_id, title=title, **user.state_data)
    User.objects.filter(pk=user.pk).update(state='', state_data={}, revision=F('revision') + 1)
    return Submission.QUEUED


def owned(track: Track) -> QuerySet[Track]:
    # matches nothing once another worker has claimed the track
    return Track.objects.filter(pk=track.pk, owner=track.owner, status=Status.PROCESSING)


@transaction.atomic
def give_up(track: Track) -> None:
    if owned(track).update(status=Status.FAILED):
        Delivery.objects.create(
            key=f'track-failed:{track.pk}', recipient_id=track.user_id, message_id=gettext_noop('error_processing')
        )


@sync_to_async
@transaction.atomic
def claim() -> Track | None:
    track = (
        Track.objects.select_for_update(skip_locked=True, of=('self',))
        .select_related('user')
        .filter(status__in=ACTIVE, due__lte=now())
        .order_by('due', 'pk')
        .first()
    )
    if track is None:
        return None
    if track.status == Status.PROCESSING and track.attempts >= MAX_ATTEMPTS:
        # its worker died on every attempt
        give_up(track)
        return None
    track.status = Status.PROCESSING
    track.owner = uuid4()
    track.due = now() + LEASE
    track.attempts += 1
    track.save(update_fields=['status', 'owner', 'due', 'attempts'])
    return track
