import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import file_size_check


SCRIPT = Path(file_size_check.__file__).resolve()


class FileSizeCheckTests(unittest.TestCase):
    def test_recursive_scan_and_strict_decimal_gb_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "nested"
            nested.mkdir()
            sizes = {
                root / "large.mkv": 1_250_000_001,
                nested / "large.MP4": 1_500_000_000,
                nested / "equal.avi": 1_250_000_000,
                root / "small.mp4": 1,
                root / "ignored.txt": 1_500_000_000,
            }
            for path, size in sizes.items():
                with path.open("wb") as file:
                    file.truncate(size)

            result = subprocess.run(
                [sys.executable, str(SCRIPT), "1.25", directory],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(set(result.stdout.splitlines()), {
                f"{root / 'large.mkv'}: 1.25 GB",
                f"{nested / 'large.MP4'}: 1.50 GB",
            })

    def test_limit_with_high_precision(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "boundary.avi"
            with path.open("wb") as file:
                file.truncate(1_000_000_000)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "0.99999999999999999999999999999", directory],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(result.stdout.strip(), f"{path}: 1.00 GB")

    def test_human_readable_sizes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, size in (("tiny.mkv", 12), ("small.avi", 1_500),
                               ("medium.mp4", 1_500_000), ("large.mkv", 1_500_000_000)):
                with (root / name).open("wb") as file:
                    file.truncate(size)

            result = subprocess.run(
                [sys.executable, str(SCRIPT), "0", directory],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(set(result.stdout.splitlines()), {
                f"{root / 'tiny.mkv'}: 12 B",
                f"{root / 'small.avi'}: 1.50 KB",
                f"{root / 'medium.mp4'}: 1.50 MB",
                f"{root / 'large.mkv'}: 1.50 GB",
            })

    def test_invalid_arguments_and_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            for arguments in (
                [], ["bad", directory], ["-1", directory], ["NaN", directory],
                ["1", os.path.join(directory, "missing")],
            ):
                with self.subTest(arguments=arguments):
                    result = subprocess.run(
                        [sys.executable, str(SCRIPT), *arguments],
                        capture_output=True, text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("error:", result.stderr)

    def test_walk_errors_return_failure(self):
        def fail_walk(root, onerror):
            onerror(OSError("access denied"))
            return iter(())

        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sys, "argv", [str(SCRIPT), "1", directory]), \
             patch.object(file_size_check.os, "walk", side_effect=fail_walk), \
             contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(file_size_check.main(), 1)
        self.assertIn("access denied", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
