# Copyright (c) 2026 Nazar Taran
# a one-time move from the V1 database (MariaDB/MySQL): remove this command and pymysql once V2 runs on its data
import datetime as dt
from collections import Counter
from typing import override

import pymysql
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.core.management.color import no_style
from django.db import connection, models, transaction
from envparse import env

from bot.models import Track, User
from bot.types import Language, Level, Stem, TrackStatus

BATCH_SIZE = 1000
TITLE_LENGTH_LIMIT = 256

# V1 audiofiles.status -> Track.status. V1 replaced "error" and "complete" with "cleared" when it deleted a track's
# files, so whether those tracks succeeded is lost: they count as done. The unfinished ones count as failed: their
# files aren't carried over, so their users have to send them again
STATUSES = {
    'init': TrackStatus.FAILED,
    'await': TrackStatus.FAILED,
    'error': TrackStatus.FAILED,
    'complete': TrackStatus.DONE,
    'cleared': TrackStatus.DONE,
}


def as_utc(value: dt.datetime) -> dt.datetime:
    # the connection reads TIMESTAMP columns in UTC (see init_command), pymysql returns them naive
    return value.replace(tzinfo=dt.UTC)


class Command(BaseCommand):
    help = 'Imports the users and audio files of the V1 MySQL database into this empty database, once.'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.notes: Counter[str] = Counter()

    @override
    def add_arguments(self, parser: CommandParser):
        # the MYSQL_* variables of the V1 .env by default; the password is read only from MYSQL_PASSWORD,
        # so it stays out of the shell history and the process list
        parser.add_argument('--mysql-host', default=env.str('MYSQL_HOST', default='host.docker.internal'))
        parser.add_argument('--mysql-port', type=int, default=env.int('MYSQL_PORT', default=3306))
        parser.add_argument('--mysql-user', default=env.str('MYSQL_USER', default=''))
        parser.add_argument('--mysql-db', default=env.str('MYSQL_DB', default=''))
        parser.add_argument('--dry-run', action='store_true', help='import everything, then roll it back')

    @override
    def handle(self, *args, **options):
        v1_users, v1_files = self.read_v1(options)
        users, user_ids = self.convert_users(v1_users)
        tracks = self.convert_tracks(v1_files, user_ids)

        with transaction.atomic():
            if User.objects.exists() or Track.objects.exists():
                msg = 'The database already has users or tracks: import into a freshly migrated one'
                raise CommandError(msg)
            self.save(User, users)
            self.save(Track, tracks)
            if options['dry_run']:
                transaction.set_rollback(True)
            else:
                # the tracks keep their V1 IDs, so the new ones have to start after them
                with connection.cursor() as cursor:
                    for sql in connection.ops.sequence_reset_sql(no_style(), [Track]):
                        cursor.execute(sql)

        self.stdout.write(f'V1: {len(v1_users)} users, {len(v1_files)} audio files')
        self.stdout.write(f'Imported: {len(users)} users, {len(tracks)} tracks')
        for status, count in sorted(Counter(x.status for x in tracks).items()):
            self.stdout.write(f'  tracks {status}: {count}')
        for note, count in sorted(self.notes.items()):
            self.stdout.write(self.style.WARNING(f'{note}: {count}'))
        if options['dry_run']:
            self.stdout.write(self.style.WARNING('Dry run: nothing was saved'))
        else:
            self.stdout.write(self.style.SUCCESS('Done'))

    @staticmethod
    def read_v1(options: dict) -> tuple[tuple, tuple]:
        try:
            v1 = pymysql.connect(
                host=options['mysql_host'],
                port=options['mysql_port'],
                user=options['mysql_user'],
                password=env.str('MYSQL_PASSWORD', default=''),
                database=options['mysql_db'],
                # the tables are latin1 with a utf8mb4 title column: the server converts both to utf8mb4
                charset='utf8mb4',
                # TIMESTAMP columns are stored in UTC and read in the session's time zone
                init_command="SET time_zone = '+00:00'",
            )
            with v1, v1.cursor() as cursor:
                cursor.execute('SELECT id, user_id, locale, created_at FROM users ORDER BY id')
                users = cursor.fetchall()
                cursor.execute('SELECT id, user_id, title, stem, level, status, created_at FROM audiofiles ORDER BY id')
                files = cursor.fetchall()
        except pymysql.MySQLError as e:
            msg = f'Reading the V1 database failed: {e}'
            raise CommandError(msg) from e
        return users, files

    def convert_users(self, rows: tuple) -> tuple[list[User], dict[int, int]]:
        users: dict[int, User] = {}
        user_ids: dict[int, int] = {}  # V1 users.id -> Telegram ID, the primary key of V2 users
        for v1_id, telegram_id, locale, created in rows:
            user_ids[v1_id] = telegram_id
            if user := users.get(telegram_id):
                # V1 had no unique key on the Telegram ID, so two first updates at once could add a user twice
                self.notes['duplicate V1 users merged'] += 1
                user.created = min(user.created, as_utc(created))
                continue
            language = locale if locale in tuple(Language) else Language.EN
            if language != locale:
                self.notes[f'unknown language {locale!r} set to {Language.EN}'] += 1
            users[telegram_id] = User(user_id=telegram_id, language=language, created=as_utc(created))
        return list(users.values()), user_ids

    def convert_tracks(self, rows: tuple, user_ids: dict[int, int]) -> list[Track]:
        tracks = []
        for track_id, v1_user_id, title, stem, level, status, created in rows:
            if v1_user_id not in user_ids:
                # the foreign key of V1 rules this out, unless it was dropped at some point
                self.notes['audio files of missing users skipped'] += 1
                continue
            if stem not in tuple(Stem):
                self.notes[f'unknown stem {stem!r} kept as it is'] += 1
            if level not in tuple(Level):
                self.notes[f'unknown level {level!r} kept as it is'] += 1
            if status not in STATUSES:
                self.notes[f'unknown status {status!r} set to {TrackStatus.FAILED}'] += 1
            tracks.append(
                Track(
                    id=track_id,
                    user_id=user_ids[v1_user_id],
                    title=title[:TITLE_LENGTH_LIMIT],
                    stem=stem,
                    level=level,
                    status=STATUSES.get(status, TrackStatus.FAILED),
                    created=as_utc(created),
                )
            )
        return tracks

    @staticmethod
    def save(model: type[models.Model], objects: list) -> None:
        created = [x.created for x in objects]
        model.objects.bulk_create(objects, batch_size=BATCH_SIZE)
        # bulk_create stamps auto_now_add fields with the current time, so the V1 dates go in with an update
        for obj, value in zip(objects, created, strict=True):
            obj.created = value
        model.objects.bulk_update(objects, ['created'], batch_size=BATCH_SIZE)
