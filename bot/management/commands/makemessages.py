# Copyright (c) 2026 Nazar Taran
import os
from pathlib import Path

from django.core.management.base import CommandError
from django.core.management.commands import makemessages

# the bot's texts (domain "bot", read by aiogram) live in these directories, everything else is domain "django"
BOT_DOMAIN_DIRS = ['daemons', 'handlers', 'utils']


class Command(makemessages.Command):
    domain: str
    _domain: str
    include_dirs = []

    def handle(self, *args, **options):
        ignore_patterns = ['venv/*']

        self.stdout.write('processing domain django')
        self._domain = 'django'
        options['ignore_patterns'] = [*ignore_patterns, *(f'{x}/*' for x in BOT_DOMAIN_DIRS)]
        super().handle(*args, **options)

        self.stdout.write('processing domain bot')
        self._domain = 'bot'
        self.include_dirs = [f'bot/{x}' for x in BOT_DOMAIN_DIRS]
        super().handle(*args, **options)

    def build_potfiles(self):
        self.domain = self._domain
        return super().build_potfiles()

    def process_files(self, file_list: list[makemessages.TranslatableFile]):
        if self.include_dirs:
            file_list = [file for path in self.include_dirs for file in self.find_files(path)]
        super().process_files(file_list)

    def process_locale_dir(self, locale_dir: str, files: list[makemessages.TranslatableFile]):
        build_files = []
        for translatable in files:
            if self.verbosity > 1:
                self.stdout.write(f'processing file {translatable.file} in {translatable.dirpath}')
            build_file = self.build_file_class(self, self.domain, translatable)
            try:
                build_file.preprocess()
            except UnicodeDecodeError as e:
                self.stdout.write(
                    f'UnicodeDecodeError: skipped file {translatable.file} in {translatable.dirpath} (reason: {e})'
                )
                continue
            except BaseException:
                # Cleanup before exit.
                for build_file in build_files:
                    build_file.cleanup()
                raise
            build_files.append(build_file)

        args = [
            'xgettext',
            '-d',
            self.domain,
            '--language=Python',
            '--keyword=gettext_noop',
            '--keyword=gettext_lazy',
            '--keyword=ngettext_lazy:1,2',
            '--keyword=pgettext:1c,2',
            '--keyword=npgettext:1c,2,3',
            '--keyword=pgettext_lazy:1c,2',
            '--keyword=npgettext_lazy:1c,2,3',
            '--output=-',
        ]

        input_files = [bf.work_path for bf in build_files]
        with makemessages.NamedTemporaryFile(mode='w+') as input_files_list:
            input_files_list.write('\n'.join(input_files))
            input_files_list.flush()
            args.extend(['--files-from', input_files_list.name])
            args.extend(self.xgettext_options)
            msgs, errors, status = makemessages.popen_wrapper(args)

        if errors:
            if status != makemessages.STATUS_OK:
                for build_file in build_files:
                    build_file.cleanup()
                files = '\n'.join(input_files)
                msg = f'errors happened while running xgettext on {files}\n{errors}'
                raise CommandError(msg)
            if self.verbosity > 0:
                self.stdout.write(errors)

        if msgs:
            if locale_dir is makemessages.NO_LOCALE_DIR:
                for build_file in build_files:
                    build_file.cleanup()
                file_path = os.path.normpath(build_files[0].path)
                msg = (
                    'Unable to find a locale path to store translations for '
                    f"file {file_path}. Make sure the 'locale' directory exists in an "
                    'app or LOCALE_PATHS setting is set.'
                )
                raise CommandError(msg)
            for build_file in build_files:
                msgs = build_file.postprocess_messages(msgs)
            potfile = str(Path(locale_dir) / f'{self.domain}.pot')
            makemessages.write_pot_file(potfile, msgs)

        for build_file in build_files:
            build_file.cleanup()
