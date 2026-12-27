#!/usr/bin/env python3
"""Recursively capitalize words in .mp3 and .flac filenames."""

from __future__ import annotations

import argparse
import os
import re
import sys
import uuid
from pathlib import Path

SUPPORTED_EXTENSIONS = {".mp3", ".flac"}
WORD_START_RE = re.compile(r"(?<!\w)(\w)")


def capitalize_filename(filename: str) -> str:
    """Capitalize the first letter of each word while keeping extension lowercase."""
    path = Path(filename)
    ext = path.suffix.lower()
    stem = path.stem

    # Capitalize the first character of each word-like token (handles _, -, spaces, etc.)
    # without altering internal casing like "Exs" or "McDonald".
    capitalized_stem = WORD_START_RE.sub(lambda m: m.group(1).upper(), stem)
    return f"{capitalized_stem}{ext}"


def iter_audio_files(root: Path) -> list[Path]:
    """Return sorted .mp3 and .flac file paths under root recursively."""
    files: list[Path] = []
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            path = Path(dirpath) / name
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                files.append(path)
    return sorted(files)


def rename_file(src: Path, dst: Path, dry_run: bool) -> str:
    """Rename src to dst, handling case-only renames on case-insensitive filesystems."""
    if src == dst:
        return "unchanged"

    if dry_run:
        return "planned"

    same_path_different_case = (
        src.parent == dst.parent and src.name.lower() == dst.name.lower()
    )

    if dst.exists() and not same_path_different_case:
        raise FileExistsError(f"Target already exists: {dst}")

    if same_path_different_case:
        temp_path = src.with_name(f".tmp_rename_{uuid.uuid4().hex}{src.suffix}")
        src.rename(temp_path)
        temp_path.rename(dst)
    else:
        src.rename(dst)

    return "renamed"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scan a directory recursively for .mp3 and .flac files and capitalize words in their filenames."
    )
    parser.add_argument(
        "directory",
        type=Path,
        help="Root directory to scan recursively.",
    )
    parser.add_argument(
        "-d",
        "--dry-run",
        action="store_true",
        help="Print planned filename changes without modifying files on disk.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.directory

    if not root.exists() or not root.is_dir():
        print(f"Error: '{root}' is not a valid directory.", file=sys.stderr)
        return 1

    audio_files = iter_audio_files(root)
    planned_or_done = 0
    errors = 0

    for src in audio_files:
        new_name = capitalize_filename(src.name)
        dst = src.with_name(new_name)

        if src.name == new_name:
            continue

        action = "WOULD RENAME" if args.dry_run else "RENAMED"
        print(f"[{action}] {src} -> {dst.name}")

        try:
            status = rename_file(src, dst, dry_run=args.dry_run)
            if status in {"planned", "renamed"}:
                planned_or_done += 1
        except OSError as exc:
            print(f"[ERROR] {src}: {exc}", file=sys.stderr)
            errors += 1

    summary_verb = "Would rename" if args.dry_run else "Renamed"
    print(f"\nScanned {len(audio_files)} file(s). {summary_verb} {planned_or_done} file(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())