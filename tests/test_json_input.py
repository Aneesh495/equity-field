"""Ensure strict finite numbers at the actual bounded evidence reader."""
import tempfile
import subprocess
import sys
import json
from equity_field.fixtures import demo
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

    def test_market_schema_must_be_an_integer_at_cli(self):
        market, _ = demo()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "market.json"
            for malformed in (True, 1.0, "1"):
                with self.subTest(schema=malformed):
                    market["schema"] = malformed
                    path.write_text(json.dumps(market))
                    result = subprocess.run([sys.executable, "-m", "equity_field",
                                             "history", "--input", str(path)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stdout)
                    self.assertIn("unsupported market schema", result.stderr)
            market["schema"] = 1
            path.write_text(json.dumps(market))
            result = subprocess.run([sys.executable, "-m", "equity_field",
                                     "history", "--input", str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["kind"], "synthetic")

    def test_finite_exponents_and_integers_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"
            path.write_text('{"metrics":[1e308,-1e-12,9007199254740993]}', encoding="utf-8")
            self.assertEqual(read(path), {"metrics": [1e308, -1e-12, 9007199254740993]})
