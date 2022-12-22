"""Reference sessions and source-byte preflight regression tests."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from equity_field.calendar import FIRST, LAST, compare_calendar, schedule
from equity_field.fixtures import demo
from equity_field.intake import inspect_input
from equity_field.market import Market
from equity_field.panel import synthetic_sessions
from equity_field.storage import Invalid


class IntakeTest(unittest.TestCase):
    def test_reference_sessions_agree_with_independent_fixture_calendar(self):
        sessions = schedule(FIRST, LAST)["sessions"]
        self.assertEqual(len(sessions), 2264)
        self.assertEqual(sum(row[2] == "13:00" for row in sessions), 18)
        self.assertEqual(compare_calendar(synthetic_sessions(2016, 2024))["status"], "match")
        by_date = {row[0]: row[2] for row in sessions}
        self.assertEqual(by_date["2021-12-31"], "16:00")
        self.assertEqual(by_date["2024-11-29"], "13:00")
        self.assertNotIn("2018-12-05", by_date)
        self.assertNotIn("2022-06-20", by_date)
        with self.assertRaisesRegex(Invalid, "reference covers"):
            schedule("2015-12-31", "2016-01-05")

    def test_calendar_check_localizes_false_closure_and_false_open(self):
        rows = schedule("2024-11-25", "2024-12-02")["sessions"]
        observed = [row for row in rows if row[0] != "2024-11-27"]
        observed.extend([["2024-11-28", "09:30", "16:00"]])
        next(row for row in observed if row[0] == "2024-11-29")[2] = "16:00"
        result = compare_calendar(observed)
        self.assertEqual(result["missing_sessions"], ["2024-11-27"])
        self.assertEqual(result["extra_sessions"], ["2024-11-28"])
        self.assertEqual(result["wrong_hours"], [{"date": "2024-11-29", "expected": ["09:30", "13:00"],
                                                  "supplied": ["09:30", "16:00"]}])

    def test_hashing_received_bytes_never_asserts_data_rights(self):
        raw, _ = demo()
        raw["kind"] = "licensed"  # Exercise the intake contract with authored input.
        source = b"example vendor bytes"
        raw["sources"][0]["sha256"] = hashlib.sha256(source).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vendor.csv"
            path.write_bytes(source)
            market = Market(raw)
            evidence = inspect_input(market, [path])
            self.assertEqual(evidence["source_receipts"]["status"], "match")
            self.assertEqual(evidence["historical_gate"], "unverified")
            self.assertFalse(evidence["scope"]["100_observed_equity_ids_present"])
            self.assertEqual(evidence["calendar"]["status"], "match")
            missing_day = raw["bars"].pop()
            self.assertEqual(inspect_input(Market(raw), [path])["equity_observations"]["absent"], 1)
            raw["bars"].append(missing_day)
            path.write_bytes(source + b" altered")
            self.assertEqual(inspect_input(market, [path])["source_receipts"]["status"], "mismatch")
