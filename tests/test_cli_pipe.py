"""The CLI should exit quietly when a downstream reader closes the pipe early."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ClosedPipeTest(unittest.TestCase):
    def run_with_closed_reader(self, *args):
        proc = subprocess.Popen(
            [sys.executable, "-m", "equity_field", *args],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        proc.stdout.read(5)
        proc.stdout.close()
        _, err = proc.communicate(timeout=60)
        return proc.returncode, err

    def test_large_calendar_export_exits_quietly_when_reader_stops(self):
        code, err = self.run_with_closed_reader("calendar")
        self.assertEqual(err, b"")
        self.assertEqual(code, 0)

    def test_errors_are_still_reported(self):
        proc = subprocess.run(
            [sys.executable, "-m", "equity_field", "calendar", "--first", "2024-13-01"],
            cwd=ROOT, capture_output=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"equity-field:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
