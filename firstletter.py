#!/usr/bin/env python3

import argparse
import os
import re
import sys

from mutagen import MutagenError
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC


WORD_PATTERN = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
TAG_NAMES = (
    ("artist", "Artist"),
    ("album", "Album"),
    ("title", "Title"),
)


def has_uncapitalized_word(value: str) -> bool:
    """Check word initials, ignoring words that start with a number."""
    return any(match.group()[0].islower() for match in WORD_PATTERN.finditer(value))


def capitalize_word_initials(value: str) -> str:
    """Capitalize lowercase word initials without changing the rest of each word."""
    def capitalize(match: re.Match) -> str:
        word = match.group()
        return word[0].upper() + word[1:] if word[0].islower() else word

    return WORD_PATTERN.sub(capitalize, value)


def walk_and_report(root_dir: str, *, correct: bool) -> int:
    errors = 0

    def report_walk_error(error: OSError) -> None:
        nonlocal errors
        errors += 1
        print(f"Error walking directory: {error}", file=sys.stderr)

    for current_dir, _, files in os.walk(root_dir, onerror=report_walk_error):
        for filename in files:
            ext = os.path.splitext(filename)[1].lower()
            if ext not in (".mp3", ".flac"):
                continue

            path = os.path.join(current_dir, filename)
            try:
                audio = FLAC(path) if ext == ".flac" else EasyID3(path)
                if not correct:
                    if any(
                        has_uncapitalized_word(value)
                        for key, _ in TAG_NAMES
                        for value in audio.get(key, [])
                    ):
                        print(path)
                    continue

                changes = []
                for key, label in TAG_NAMES:
                    values = audio.get(key, [])
                    corrected = [capitalize_word_initials(value) for value in values]
                    if corrected != values:
                        audio[key] = corrected
                        changes.extend(
                            (label, original, updated)
                            for original, updated in zip(values, corrected)
                            if original != updated
                        )
            except (MutagenError, OSError) as error:
                errors += 1
                print(f"Error reading {path}: {error}", file=sys.stderr)
                continue

            if changes:
                try:
                    audio.save()
                except (MutagenError, OSError) as error:
                    errors += 1
                    print(f"Error saving {path}: {error}", file=sys.stderr)
                    continue
                print(f"File: {path}")
                for label, original, updated in changes:
                    print(f"  {label}: {original} -> {updated}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Report or correct word initials in artist, album, and title tags."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("-c", "--correct", action="store_true",
                      help="correct and save tags")
    mode.add_argument("-r", "--report", action="store_true",
                      help="report affected files without changing them")
    parser.add_argument("directory", nargs="?", default=".", help="directory to scan")
    args = parser.parse_args()

    if not os.path.isdir(args.directory):
        print(f"Error: '{args.directory}' is not a valid directory.", file=sys.stderr)
        return 1
    return 1 if walk_and_report(args.directory, correct=args.correct) else 0


if __name__ == "__main__":
    raise SystemExit(main())
