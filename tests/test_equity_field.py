"""Domain assertions independent of the summary returned by an acceptance run."""

import copy
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from equity_field.audit import verify_book
from equity_field.campaign import allocation, frozen_plan, _periods
from equity_field.engine import playback
from equity_field.evidence import record, verify
from equity_field.fixtures import demo
from equity_field.market import Market, instant
from equity_field.panel import diagnostic, synthetic_sessions
from equity_field.signals import equity_returns, fit, make_frames, training_data, VARIANTS
from equity_field.storage import Invalid, read


class MarketTest(unittest.TestCase):
    def setUp(self):
        self.raw, self.plan = demo()

    def test_market_snapshot_does_not_alias_caller_input(self):
        market = Market(self.raw)
        original = copy.deepcopy(market.data)
        original_hash = market.hash
        first = self.raw["instruments"][0]
        first["aliases"][0][0] = "MUTATED"
        self.raw["bars"][0][2] = 1
        self.raw["sources"][0]["origin"] = "mutated caller source"
        self.raw["actions"][0]["known"] = "2099-01-01T00:00:00Z"
        self.assertEqual(market.data, original)
        self.assertEqual(market.hash, original_hash)
        self.assertEqual(market.ticker(first["id"], first["listed"]), original["instruments"][0]["aliases"][0][0])
        self.assertEqual(market.by_instrument[self.raw["actions"][0]["sid"]][0]["known"],
                         original["actions"][0]["known"])

    def test_reused_symbol_resolves_by_date(self):
        market = Market(self.raw)
        self.assertEqual(market.resolve("RIV", "2024-11-26", "XNYS"), "EF-101")
        self.assertEqual(market.resolve("RIV", "2024-12-03", "XNYS"), "EF-303")
        self.assertIsNone(market.resolve("RVR", "2024-12-06", "XNYS"))

    def test_reject_overlapping_identity_and_inactive_bar(self):
        reused = copy.deepcopy(self.raw)
        reused["instruments"][2]["aliases"][0][0] = "RVR"
        with self.assertRaisesRegex(Invalid, "overlapping ticker"):
            Market(reused)
        self.raw["bars"][0][0] = "2024-12-06"
        with self.assertRaisesRegex(Invalid, "outside active"):
            Market(self.raw)

    def test_dividend_revision_and_future_split(self):
        market = Market(self.raw)
        sid = "EF-101"
        know = lambda stamp: market.facts(sid, "earnings", instant(stamp))
        self.assertEqual(know("2024-11-26T21:00:00Z"), {})
        self.assertEqual(know("2024-11-27T21:00:00Z"), {"2024-09-30": 100})
        self.assertEqual(know("2024-12-02T21:00:00Z"), {"2024-09-30": 120})
        self.raw["actions"][0]["known"] = "2024-11-29T15:00:00Z"
        with self.assertRaisesRegex(Invalid, "after effective open"):
            Market(self.raw)

    def test_calendar_and_settlement_eras(self):
        sessions = list(synthetic_sessions(2017, 2024))
        market = Market({**self.raw, "sessions": sessions})
        for key, days in (("2017-09-01", 3), ("2017-09-05", 2), ("2024-05-24", 2), ("2024-05-28", 1)):
            self.assertEqual(market.settlement_index(key) - market.index[key], days)
        self.assertNotIn("2018-12-05", market.sessions)
        self.assertNotIn("2024-11-28", market.sessions)
        self.assertEqual(market.sessions["2024-11-29"][1].hour, 18)
        self.assertEqual(market.sessions["2024-07-03"][1].hour, 17)

    def test_requires_terminal_consequence(self):
        self.raw["actions"].pop()
        with self.assertRaisesRegex(Invalid, "explicit terminal"):
            Market(self.raw)

    def test_bad_market_source_before_replay(self):
        self.raw["kind"] = "licensed"
        with self.assertRaisesRegex(Invalid, "source hash"):
            Market(self.raw)


class PortfolioTest(unittest.TestCase):
    def setUp(self):
        self.raw, self.plan = demo()
        self.market = Market(self.raw)
        self.book = playback(self.market, self.plan)
        self.by_day = {row["date"]: row for row in self.book["ledger"]}

    def test_lifecycle_oracle(self):
        rows = self.by_day
        self.assertEqual(rows["2024-11-26"]["cash"], 69_983_700)
        self.assertEqual(rows["2024-11-27"]["positions"][0]["shares"], "40")
        self.assertEqual(rows["2024-11-29"]["receivable"], 200_000)
        self.assertEqual(rows["2024-12-03"]["receivable"], 0)
        self.assertEqual(rows["2024-12-03"]["unsettled"], 179_829)
        self.assertEqual(rows["2024-12-06"]["positions"][0]["shares"], "27")
        self.assertEqual(rows["2024-12-06"]["equity"], 80_807_348)
        self.assertEqual(verify_book(self.market, self.plan, self.book)["orders"], 6)

    def test_stale_halt_size_and_early_close(self):
        fills = [row for row in self.book["events"] if row["kind"] == "fill"]
        self.assertEqual(len(fills), 4)
        self.assertEqual((fills[0]["qty"], fills[0]["volume"]), (20, 2000))
        self.assertEqual(fills[1]["time"], "2024-11-29T18:00:00+00:00")
        self.assertFalse(any(row["sid"] == "EF-404" for row in fills))
        self.assertTrue(any(row.get("reason") == "requested" for row in self.book["events"]))

    def test_deferred_merger_conversion(self):
        self.raw["actions"][-1]["pay"] = "2024-12-09"
        market = Market(self.raw)
        plan = {**self.plan, "market_hash": market.hash}
        report = playback(market, plan)
        self.assertEqual(report["ledger"][-2]["receivable"], 10_125_000)
        self.assertEqual(report["ledger"][-1]["receivable"], 0)
        self.assertEqual(report["ledger"][-1]["equity"], self.book["ledger"][-1]["equity"])
        verify_book(market, plan, report)

    def test_cross_order_participation(self):
        additional = {**self.plan["orders"][0], "id": "auction-duplicate"}
        self.plan["orders"].append(additional)
        report = playback(self.market, self.plan)
        self.assertEqual(sum(row["qty"] for row in report["events"]
                             if row["kind"] == "fill" and row["phase"] == "auction"), 20)
        verify_book(self.market, self.plan, report)

    def test_cash_constraint_and_no_same_day_fills(self):
        self.plan["initial_cash"] = 500_900
        report = playback(self.market, self.plan)
        events = report["events"]
        self.assertEqual(next(row for row in events if row["kind"] == "fill")["qty"], 1)
        self.assertGreaterEqual(min(row["cash"] for row in report["ledger"]), 0)
        for fill in (row for row in events if row["kind"] == "fill"):
            submit = next(row for row in events if row["kind"] == "submit" and row["id"] == fill["id"])
            self.assertLess(submit["date"], fill["date"])
        verify_book(self.market, self.plan, report)

    def test_bundle_cannot_overwrite_and_checks_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bundle"
            record(path, self.market, "demo", self.plan)
            self.assertEqual(verify(path)["status"], "passed")
            original = read(path / "manifest.json")
            with self.assertRaisesRegex(Invalid, "already exists"):
                record(path, self.market, "demo", self.plan)
            self.assertEqual(read(path / "manifest.json"), original)


class ResearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = diagnostic("quick")
        cls.market = Market(cls.raw)
        cls.returns = equity_returns(cls.market)

    def test_future_prices_cannot_change_earlier_features(self):
        index = 126
        frame = make_frames(self.market, self.returns, [index], "BENCH-M")[index]
        adjusted = copy.deepcopy(self.raw)
        edge = self.market.dates[index]
        for row in adjusted["bars"]:
            if row[0] > edge:
                row[2:6] = [price * 2 for price in row[2:6]]
        future = Market(adjusted)
        next_frame = make_frames(future, equity_returns(future), [index], "BENCH-M")[index]
        self.assertEqual({key: row["x"] for key, row in frame.items()},
                         {key: row["x"] for key, row in next_frame.items()})
        self.assertTrue(any(frame[key]["label"] != next_frame[key]["label"] for key in frame)
                        or equity_returns(future)["EF-000"][index+1] != self.returns["EF-000"][index+1])

    def test_unexplained_missing_close_withholds_training_label(self):
        index = 126
        sid = "EF-000"
        missing_date = self.market.dates[index + 2]
        base = make_frames(self.market, self.returns, [index], "BENCH-M")[index][sid]
        amended = copy.deepcopy(self.raw)
        amended["bars"] = [row for row in amended["bars"] if row[:2] != [missing_date, sid]]
        changed = Market(amended)
        returns = equity_returns(changed)
        row = make_frames(changed, returns, [index], "BENCH-M")[index][sid]
        self.assertEqual(row["x"], base["x"])
        self.assertIsNotNone(base["label"])
        self.assertIsNone(row["label"])
        later = make_frames(changed, returns, [index + 4], "BENCH-M")[index + 4]
        self.assertNotIn(sid, later)

    def test_future_universe_cannot_change_earlier_features(self):
        index = 126
        original = make_frames(self.market, self.returns, [index], "BENCH-M")
        amended = copy.deepcopy(self.raw)
        future_only = {item["id"] for item in amended["instruments"] if item["listed"] > self.market.dates[index]}
        amended["instruments"] = [item for item in amended["instruments"] if item["id"] not in future_only]
        amended["bars"] = [item for item in amended["bars"] if item[1] not in future_only]
        amended["actions"] = [item for item in amended["actions"] if item["sid"] not in future_only]
        modified = Market(amended)
        self.assertEqual(original, make_frames(modified, equity_returns(modified), [index], "BENCH-M"))

    def test_labels_must_mature_before_train_and_seeds_train(self):
        beginning, windows = _periods(self.market, frozen_plan("quick"))
        frames = make_frames(self.market, self.returns, range(63, 950, 21), "BENCH-M")
        split = windows[1][0]
        samples = training_data(frames, split, beginning)
        self.assertLess(max(row[-1] for row in samples), split)
        a = fit(samples, 143, VARIANTS[0])
        b = fit(samples, 419, VARIANTS[0])
        self.assertNotEqual(a["initial_weights"], a["weights"])
        self.assertNotEqual(a["weights"], b["weights"])
        self.assertEqual(a["trace"][0]["updates"], len(samples))

    def test_weight_limits(self):
        frame = {str(i): {"volatility": .03 + i * .005, "beta": .5, "sector": "same"} for i in range(10)}
        weights = allocation(list(frame), frame, "learned")
        self.assertLessEqual(sum(weights.values()), .340001)
        self.assertLessEqual(max(weights.values()), .18)

    def test_persisted_model_is_stable_under_exponential_roundoff(self):
        rng = random.Random(9837)
        samples = [(n, f"S{n}", [round(rng.uniform(-3, 3), 10) for _ in range(6)],
                    n % 2, n + 21) for n in range(240)]
        expected = fit(samples, 419, VARIANTS[1])
        platform_exp = math.exp
        with patch("equity_field.signals.math.exp", side_effect=lambda value: platform_exp(value) * (1 + 2e-15)):
            observed = fit(samples, 419, VARIANTS[1])
        self.assertEqual(observed, expected)
        self.assertNotEqual(expected["weights"], expected["initial_weights"])

class CalendarInputTest(unittest.TestCase):
    def test_duplicate_sessions_are_not_silently_collapsed(self):
        from equity_field.calendar import compare_calendar
        with self.assertRaisesRegex(Invalid, "duplicate"):
            compare_calendar([["2024-12-02", "09:30", "12:00"],
                              ["2024-12-02", "09:30", "16:00"]])

    def test_empty_calendar_is_rejected_explicitly(self):
        from equity_field.calendar import compare_calendar
        with self.assertRaisesRegex(Invalid, "empty"):
            compare_calendar([])
