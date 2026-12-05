import contextlib
import io
import os
import tempfile
import unittest
from unittest.mock import patch

from mutagen import MutagenError
from mutagen.id3 import ID3NoHeaderError

import title_check


class TitleCheckTests(unittest.TestCase):
    def test_scan_reports_empty_and_special_tags(self):
        tags = {
            'missing.mp3': {},
            'empty.flac': {'title': ['']},
            'spaces.mp3': {'title': [' \t']},
            'special.flac': {'title': ['Title/Name']},
            'valid.mp3': {'title': ['Title Name']},
        }
        with tempfile.TemporaryDirectory() as directory:
            for name in tags:
                open(os.path.join(directory, name), 'w').close()
            with patch.object(title_check, 'EasyID3', side_effect=lambda path: tags[os.path.basename(path)]), \
                 patch.object(title_check, 'FLAC', side_effect=lambda path: tags[os.path.basename(path)]), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                title_check.scan_directory(directory)

        report = output.getvalue()
        for name in ('missing.mp3', 'empty.flac', 'spaces.mp3', 'special.flac'):
            self.assertIn(name, report)
        self.assertNotIn('valid.mp3', report)
        self.assertEqual(report.count('Title Tag: missing or empty'), 3)
        self.assertIn("Found Chars: '/'", report)
        self.assertIn('Found 4 matching file(s) out of 5 audio file(s).', report)

    def test_no_id3_header_is_missing_only_for_readable_mp3(self):
        with patch.object(title_check, 'EasyID3', side_effect=ID3NoHeaderError('no tag')), \
             patch.object(title_check, 'MP3') as mp3:
            self.assertIsNone(title_check.get_title('untagged.mp3'))
            mp3.assert_called_once_with('untagged.mp3')

        with patch.object(title_check, 'EasyID3', side_effect=ID3NoHeaderError('no tag')), \
             patch.object(title_check, 'MP3', side_effect=MutagenError('invalid audio')):
            with self.assertRaises(MutagenError):
                title_check.get_title('broken.mp3')

    def test_read_errors_are_reported_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in ('broken.mp3', 'broken.flac'):
                open(os.path.join(directory, name), 'w').close()
            with patch.object(title_check, 'EasyID3', side_effect=OSError('permission denied')), \
                 patch.object(title_check, 'FLAC', side_effect=MutagenError('invalid FLAC')), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                title_check.scan_directory(directory)

        report = output.getvalue()
        self.assertIn('broken.mp3', report)
        self.assertIn('permission denied', report)
        self.assertIn('broken.flac', report)
        self.assertIn('invalid FLAC', report)
        self.assertIn('Found 0 matching file(s) out of 2 audio file(s).', report)
        self.assertIn('Could not read 2 audio file(s).', report)


if __name__ == '__main__':
    unittest.main()
