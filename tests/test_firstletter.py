import contextlib
import io
import os
import tempfile
import unittest
from unittest.mock import patch

from mutagen import MutagenError
from mutagen.easyid3 import EasyID3

import firstletter


class FirstLetterTests(unittest.TestCase):
    def test_word_initials(self):
        for value in ("AC/DC", "Don't Stop", "Édith Piaf", "123", "日本語",
                      "Beethovens 9th Symphony", "2pac", "123abc"):
            with self.subTest(value=value):
                self.assertFalse(firstletter.has_uncapitalized_word(value))
        for value in ("The song", "Rock-and-Roll", "(hello)", "Édith piaf",
                      "9th symphony", "the 9th Symphony", "1st-violin"):
            with self.subTest(value=value):
                self.assertTrue(firstletter.has_uncapitalized_word(value))

    def test_walk_reports_all_values_and_only_matching_files(self):
        with tempfile.TemporaryDirectory() as directory:
            nested = os.path.join(directory, "nested")
            os.mkdir(nested)
            mp3 = os.path.join(nested, "bad.MP3")
            flac = os.path.join(directory, "bad.flac")
            valid = os.path.join(directory, "valid.mp3")
            ignored = os.path.join(directory, "ignored.txt")
            for path in (mp3, flac, valid, ignored):
                open(path, "w").close()

            mp3_tags = {
                mp3: {"albumartist": ["Good Name", "another 9th Artist"],
                      "title": ["Good Title", "Bad title"]},
                valid: {"albumartist": ["Artist 2pac"], "title": ["Beethovens 9th Symphony"]},
            }
            with patch.object(firstletter, "EasyID3", side_effect=mp3_tags.get), \
                 patch.object(firstletter, "FLAC", return_value={"title": ["bad Song"]}), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(firstletter.walk_and_report(directory), 0)

            report = output.getvalue()
            self.assertIn(f"File: {mp3}", report)
            self.assertIn("Album Artist: another 9th Artist", report)
            self.assertIn("Title: Bad title", report)
            self.assertIn(f"File: {flac}", report)
            self.assertIn("Title: bad Song", report)
            self.assertNotIn(valid, report)
            self.assertNotIn(ignored, report)

    def test_reads_real_mp3_id3_tags(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "track.mp3")
            tags = EasyID3()
            tags["albumartist"] = "Some artist"
            tags["title"] = "A Good Song"
            tags.save(path)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(firstletter.walk_and_report(directory), 0)
            self.assertIn("Album Artist: Some artist", output.getvalue())
            self.assertNotIn("Title:", output.getvalue())

    def test_errors_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "broken.flac")
            open(path, "w").close()
            with patch.object(firstletter, "FLAC", side_effect=MutagenError("bad audio")), \
                 contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(firstletter.walk_and_report(directory), 1)
            self.assertIn(path, errors.getvalue())
            self.assertIn("bad audio", errors.getvalue())

    def test_directory_walk_errors_are_reported(self):
        def fail_walk(root, onerror):
            onerror(OSError("access denied"))
            return iter(())

        with patch.object(firstletter.os, "walk", side_effect=fail_walk), \
             contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(firstletter.walk_and_report("."), 1)
        self.assertIn("access denied", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
