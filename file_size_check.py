#!/usr/bin/env python3
"""Report video files exceeding a size limit in decimal gigabytes."""

import argparse
from decimal import Decimal, InvalidOperation
import os
import stat
import sys


VIDEO_EXTENSIONS = {".mkv", ".avi", ".mp4"}
BYTES_PER_GB = 1_000_000_000


def size_limit(value):
    try:
        limit = Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("size limit must be a non-negative number in GB")
    if not limit.is_finite() or limit < 0:
        raise argparse.ArgumentTypeError("size limit must be a non-negative number in GB")
    return limit


def raise_walk_error(error):
    raise error


def human_size(size):
    for unit, divisor in (("GB", BYTES_PER_GB), ("MB", 1_000_000), ("KB", 1_000)):
        if size >= divisor:
            return f"{Decimal(size) / divisor:.2f} {unit}"
    return f"{size} B"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size_limit", type=size_limit, help="size limit in GB (1 GB = 1,000,000,000 bytes)")
    parser.add_argument("path", help="directory to scan recursively")
    args = parser.parse_args()

    if not os.path.isdir(args.path):
        parser.error(f"not a directory: {args.path}")

    try:
        for directory, _, filenames in os.walk(args.path, onerror=raise_walk_error):
            for filename in filenames:
                if os.path.splitext(filename)[1].lower() not in VIDEO_EXTENSIONS:
                    continue
                path = os.path.join(directory, filename)
                info = os.stat(path)
                size_gb = Decimal(info.st_size) / BYTES_PER_GB
                if stat.S_ISREG(info.st_mode) and size_gb > args.size_limit:
                    print(f"{path}: {human_size(info.st_size)}")
    except OSError as error:
        print(f"Error scanning files: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())