# Copyright (c) 2026 Nazar Taran
from io import BytesIO
from pathlib import Path
from string import Formatter
from typing import override
from uuid import uuid4

from babel.messages.catalog import Catalog
from babel.messages.extract import extract_from_dir
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from app.languages import LANGUAGE_NAMES


def placeholders(text: str) -> list[str]:
    return sorted(field for _, field, _, _ in Formatter().parse(text) if field is not None)


def source(root: Path) -> Catalog:
    result = Catalog()
    for folder in ('handlers', 'services', 'management/commands'):
        for filename, line, message, comments, _context in extract_from_dir(
            str(root / folder), keywords={'_': None, 'gettext_noop': None}
        ):
            result.add(message, locations=[(f'bot/{folder}/{filename}', line)], auto_comments=comments)
    return result


class Command(BaseCommand):
    @override
    def add_arguments(self, parser: CommandParser):
        parser.add_argument('--verify', action='store_true')

    @override
    def handle(self, *args, **options):
        root = Path(settings.BASE_DIR) / 'bot'
        template = source(root)
        if len(template) == 0:
            msg = 'No bot message IDs found'
            raise CommandError(msg)
        english = {}
        issues = []
        for code in sorted(LANGUAGE_NAMES, key=lambda x: x != 'en'):
            path = root / 'locale' / code / 'LC_MESSAGES' / 'bot.po'
            if not path.is_file():
                catalog = Catalog(locale=code)
            else:
                with path.open('rb') as stream:
                    catalog = read_po(stream, locale=code, abort_invalid=True)
            if not options['verify']:
                catalog.update(template, no_fuzzy_matching=True)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('wb') as stream:
                    write_po(stream, catalog, sort_output=True)
                continue
            for entry in template:
                if not entry.id:
                    continue
                item = catalog.get(entry.id)
                if not item or item.fuzzy or not isinstance(item.string, str) or not item.string.strip():
                    issues.append(f'{code} missing or fuzzy {entry.id}')
                    continue
                if code == 'en':
                    english[item.id] = placeholders(item.string)
                elif placeholders(item.string) != english.get(item.id):
                    issues.append(f'{code} placeholders differ for {item.id}')
            if not issues:
                compiled = BytesIO()
                write_mo(compiled, catalog)
                destination = path.with_suffix('.mo')
                if not destination.exists() or destination.read_bytes() != compiled.getvalue():
                    temporary = path.with_suffix(f'.{uuid4().hex}.tmp')
                    temporary.write_bytes(compiled.getvalue())
                    temporary.replace(destination)
        if issues:
            raise CommandError('\n'.join(issues))
