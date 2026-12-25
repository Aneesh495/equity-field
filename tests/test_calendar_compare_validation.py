"""Reference calendar checks cannot turn malformed dates into outside coverage."""
import unittest
from equity_field.calendar import compare_calendar
from equity_field.storage import Invalid

class CalendarCompareValidation(unittest.TestCase):
    def test_malformed_outside_date_is_not_coverage(self):
        for key in ("not-a-date","20250101","2025-02-30","9999-99-99"):
            with self.subTest(key=key), self.assertRaises((Invalid,ValueError)):
                compare_calendar([[key,"09:30","16:00"]])
    def test_real_outside_date_is_explicit(self):
        self.assertEqual(compare_calendar([["2025-01-02","09:30","16:00"]])["status"],"outside_reference")
    def test_valid_in_range_hours_mismatch_remains_visible(self):
        report=compare_calendar([["2024-11-29","09:30","16:00"]])
        self.assertEqual(report["status"],"mismatch")
        self.assertEqual(report["wrong_hours"][0]["expected"],["09:30","13:00"])

    def test_malformed_hours_cannot_be_classified_outside_reference(self):
        for opening,closing in (("not-time","16:00"),("9:30","16:00"),
                                ("09:30:00","16:00"),("09:30","25:00"),
                                ("16:00","09:30"),("09:30","09:30"),
                                ("09:30",None)):
            with self.subTest(opening=opening,closing=closing), self.assertRaisesRegex(Invalid,"session hours"):
                compare_calendar([["2025-01-02",opening,closing]])

    def test_valid_nonstandard_hours_report_difference(self):
        report=compare_calendar([["2024-11-29","08:00","14:30"]])
        self.assertEqual(report["status"],"mismatch")
        self.assertEqual(report["wrong_hours"][0]["supplied"],["08:00","14:30"])
