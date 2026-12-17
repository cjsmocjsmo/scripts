#!/usr/bin/env python3

import argparse
import os
import re
import sys

from mutagen import MutagenError
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC


WORD_PATTERN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
TAG_NAMES = (("albumartist", "Album Artist"), ("title", "Title"))


def has_uncapitalized_word(value: str) -> bool:
    """Check word initials without changing the rest of each word."""
    return any(match.group()[0].islower() for match in WORD_PATTERN.finditer(value))


def walk_and_report(root_dir: str) -> int:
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
                invalid_tags = [
                    (label, value)
                    for key, label in TAG_NAMES
                    for value in audio.get(key, [])
                    if has_uncapitalized_word(value)
                ]
            except (MutagenError, OSError) as error:
                errors += 1
                print(f"Error reading {path}: {error}", file=sys.stderr)
                continue

            if invalid_tags:
                print(f"File: {path}")
                for label, value in invalid_tags:
                    print(f"  {label}: {value}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Report MP3 and FLAC tags with uncapitalized words."
    )
    parser.add_argument("directory", nargs="?", default=".", help="directory to scan")
    args = parser.parse_args()

    if not os.path.isdir(args.directory):
        print(f"Error: '{args.directory}' is not a valid directory.", file=sys.stderr)
        return 1
    return 1 if walk_and_report(args.directory) else 0


if __name__ == "__main__":
    raise SystemExit(main())
