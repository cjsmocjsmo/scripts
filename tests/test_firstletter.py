import contextlib
import io
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from mutagen import MutagenError
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC

import firstletter


class Tags(dict):
    def __init__(self, values):
        super().__init__(values)
        self.save = Mock()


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

    def test_capitalize_word_initials(self):
        for original, expected in (
            ("the 1st movement", "The 1st Movement"),
            ("Rock-and-Roll (hello)", "Rock-And-Roll (Hello)"),
            ("élan don't STOP", "Élan Don't STOP"),
            ("2pac 123abc 1st-violin", "2pac 123abc 1st-Violin"),
        ):
            with self.subTest(value=original):
                self.assertEqual(firstletter.capitalize_word_initials(original), expected)

    def test_walk_corrects_all_values_and_only_matching_files(self):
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
                mp3: Tags({"artist": ["some artist"], "album": ["an album"],
                           "albumartist": ["Good Name", "another 9th Artist"],
                           "title": ["Good Title", "Bad title"]}),
                valid: Tags({"albumartist": ["uncapitalized album artist"],
                             "title": ["Beethovens 9th Symphony"]}),
            }
            flac_tags = Tags({"title": ["bad Song"]})
            with patch.object(firstletter, "EasyID3", side_effect=mp3_tags.get), \
                 patch.object(firstletter, "FLAC", return_value=flac_tags), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(firstletter.walk_and_report(directory, correct=True), 0)

            report = output.getvalue()
            self.assertIn(f"File: {mp3}", report)
            self.assertIn("Artist: some artist -> Some Artist", report)
            self.assertIn("Album: an album -> An Album", report)
            self.assertNotIn("Album Artist:", report)
            self.assertIn("Title: Bad title -> Bad Title", report)
            self.assertIn(f"File: {flac}", report)
            self.assertIn("Title: bad Song -> Bad Song", report)
            self.assertNotIn(valid, report)
            self.assertNotIn(ignored, report)
            self.assertEqual(mp3_tags[mp3]["albumartist"], ["Good Name", "another 9th Artist"])
            mp3_tags[mp3].save.assert_called_once_with()
            flac_tags.save.assert_called_once_with()
            mp3_tags[valid].save.assert_not_called()

    def test_saves_real_mp3_and_flac_tags(self):
        with tempfile.TemporaryDirectory() as directory:
            mp3_path = os.path.join(directory, "track.mp3")
            flac_path = os.path.join(directory, "track.flac")
            valid_path = os.path.join(directory, "valid.mp3")
            tags = EasyID3()
            tags["artist"] = ["some artist", "another artist"]
            tags["albumartist"] = "album artist"
            tags["album"] = "the 1st album"
            tags["title"] = "a Good Song"
            tags["genre"] = "do not change"
            tags.save(mp3_path)
            valid_tags = EasyID3()
            valid_tags["title"] = "Valid Title"
            valid_tags["albumartist"] = "uncapitalized album artist"
            valid_tags.save(valid_path)

            streaminfo = (b"\x00\x10\x00\x10" + bytes(6)
                          + struct.pack(">Q", (44100 << 44) | (15 << 36))
                          + bytes(16))
            with open(flac_path, "wb") as file:
                file.write(b"fLaC\x80\x00\x00\x22" + streaminfo)
            flac_tags = FLAC(flac_path)
            flac_tags["artist"] = ["some artist", "another artist"]
            flac_tags["albumartist"] = "album artist"
            flac_tags["album"] = "the 1st album"
            flac_tags["title"] = "a Good Song"
            flac_tags["genre"] = "do not change"
            flac_tags.save()

            script = os.path.abspath(firstletter.__file__)
            original_bytes = {}
            for path in (mp3_path, flac_path, valid_path):
                with open(path, "rb") as file:
                    original_bytes[path] = file.read()
            report = subprocess.run(
                [sys.executable, script, "-r"], cwd=directory,
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(set(report.stdout.splitlines()), {"./track.mp3", "./track.flac"})
            for path in (mp3_path, flac_path, valid_path):
                with open(path, "rb") as file:
                    self.assertEqual(file.read(), original_bytes[path])

            correction = subprocess.run(
                [sys.executable, script, "-c", directory],
                capture_output=True, text=True, check=True,
            )
            self.assertIn(f"File: {mp3_path}", correction.stdout)
            self.assertIn(f"File: {flac_path}", correction.stdout)
            for tags in (EasyID3(mp3_path), FLAC(flac_path)):
                self.assertEqual(tags["artist"], ["Some Artist", "Another Artist"])
                self.assertEqual(tags["albumartist"], ["album artist"])
                self.assertEqual(tags["album"], ["The 1st Album"])
                self.assertEqual(tags["title"], ["A Good Song"])
                self.assertEqual(tags["genre"], ["do not change"])

            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(firstletter.walk_and_report(directory, correct=True), 0)
            self.assertEqual(output.getvalue(), "")

    def test_cli_mode_selection_and_help(self):
        script = os.path.abspath(firstletter.__file__)
        for arguments in ([], ["-c", "-r"]):
            with self.subTest(arguments=arguments):
                result = subprocess.run(
                    [sys.executable, script, *arguments],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn("error:", result.stderr)

        result = subprocess.run(
            [sys.executable, script, "--help"], capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("-c", result.stdout)
        self.assertIn("-r", result.stdout)
        self.assertIn("without changing", result.stdout)

        with tempfile.TemporaryDirectory() as directory:
            missing = os.path.join(directory, "missing")
            result = subprocess.run(
                [sys.executable, script, "-r", missing], capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a valid directory", result.stderr)

    def test_errors_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "broken.flac")
            open(path, "w").close()
            for correct in (False, True):
                with self.subTest(correct=correct), \
                     patch.object(firstletter, "FLAC", side_effect=MutagenError("bad audio")), \
                     contextlib.redirect_stderr(io.StringIO()) as errors:
                    self.assertEqual(firstletter.walk_and_report(directory, correct=correct), 1)
                self.assertIn(path, errors.getvalue())
                self.assertIn("bad audio", errors.getvalue())

    def test_save_errors_are_reported_without_claiming_success(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "track.mp3")
            open(path, "w").close()
            tags = Tags({"title": ["a song"]})
            tags.save.side_effect = OSError("permission denied")
            with patch.object(firstletter, "EasyID3", return_value=tags), \
                 contextlib.redirect_stdout(io.StringIO()) as output, \
                 contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(firstletter.walk_and_report(directory, correct=True), 1)
            self.assertEqual(output.getvalue(), "")
            self.assertIn(f"Error saving {path}", errors.getvalue())
            self.assertIn("permission denied", errors.getvalue())

    def test_directory_walk_errors_are_reported(self):
        def fail_walk(root, onerror):
            onerror(OSError("access denied"))
            return iter(())

        with patch.object(firstletter.os, "walk", side_effect=fail_walk), \
             contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(firstletter.walk_and_report(".", correct=True), 1)
        self.assertIn("access denied", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
