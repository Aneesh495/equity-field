"""Ensure strict finite numbers at the actual bounded evidence reader."""
import tempfile
import unittest
from pathlib import Path

from equity_field.storage import Invalid, read


class JsonInputTest(unittest.TestCase):
    def test_overflowed_exponent_is_rejected_on_read(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"
            for token in ("1e309", "-1e309", "NaN", "Infinity", "-Infinity"):
                with self.subTest(token=token):
                    path.write_text('{"metrics":[' + token + ']}', encoding="utf-8")
                    with self.assertRaises(Invalid):
                        read(path)

    def test_finite_exponents_and_integers_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"
            path.write_text('{"metrics":[1e308,-1e-12,9007199254740993]}', encoding="utf-8")
            self.assertEqual(read(path), {"metrics": [1e308, -1e-12, 9007199254740993]})
