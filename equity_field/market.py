"""Explicit US sessions, stable security identity, and point-in-time observations."""

from bisect import bisect_right
from collections import defaultdict
from copy import deepcopy
from datetime import date, datetime, time, timezone
from fractions import Fraction
from zoneinfo import ZoneInfo

from .storage import digest, require

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
TICKS = 10_000
ACTION_TYPES = {"split", "dividend", "symbol", "spinoff", "merger", "delist"}
TWO_DAY_SETTLEMENT = date(2017, 9, 5)
ONE_DAY_SETTLEMENT = date(2024, 5, 28)


def day(value):
    parsed = date.fromisoformat(value)
    require(str(parsed) == value, "expected ISO date")
    return parsed


def instant(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.tzinfo is not None, "timestamp must include UTC offset")
    return parsed.astimezone(UTC)


def at(value, wall):
    return datetime.combine(day(value), time.fromisoformat(wall), ET).astimezone(UTC)


def quantity(value, low, high, label):
    require(type(value) is int and low <= value <= high, f"{label} outside [{low}, {high}]")
    return value


def token(value, label):
    require(isinstance(value, str) and 0 < len(value) <= 80 and value.isascii(), f"invalid {label}")
    require(all(c.isalnum() or c in "-_./" for c in value), f"invalid {label}")
    return value


def round_money(value):
    """Round a rational tick amount to nearest, ties away from zero."""
    return int(value + Fraction(1, 2)) if value >= 0 else -round_money(-value)


def shares_string(value):
    return str(Fraction(value))


class Market:
    def __init__(self, data):
        # Keep the indexed observations and provenance bound to the hashed input.
        data = deepcopy(data)
        require(type(data["schema"]) is int and data["schema"] == 1, "unsupported market schema")
        require(data["kind"] in {"synthetic", "licensed"}, "unknown market provenance")
        require(data["currency"] == "USD", "mixed currency or non-USD market")
        require(data["price_basis"] == "raw", "expected raw prices, adjusted information leaks")
        require(data["timezone"] == "America/New_York", "unsupported calendar timezone")
        self.data = data
        self.hash = digest(data)
        self._provenance(data["sources"])
        self.sessions = {}
        for row in data["sessions"]:
            key, opening, closing = row
            require(day(key).weekday() < 5, "weekend trading session")
            first, last = at(key, opening), at(key, closing)
            require(key not in self.sessions and opening == "09:30" and closing in {"13:00", "16:00"}
                    and first < last, "duplicate or unsupported trading session")
            self.sessions[key] = (first, last)
        self.dates = sorted(self.sessions)
        require(2 <= len(self.dates) <= 12_000, "unsupported session count")
        self.index = {value: i for i, value in enumerate(self.dates)}
        self.master = {}
        self.listed = defaultdict(list)
        self.symbols = defaultdict(list)
        require(1 <= len(data["instruments"]) <= 5_000, "unsupported security count")
        for item in data["instruments"]:
            self._security(item)
        self.bars = defaultdict(dict)
        require(len(data["bars"]) <= 500_000, "too many bars")
        for row in data["bars"]:
            self._bar(row)
        self.actions = defaultdict(list)
        self.by_instrument = defaultdict(list)
        self._actions(data.get("actions", []))
        self.fundamentals = defaultdict(list)
        self._fundamentals(data.get("fundamentals", []))
        self.histories = defaultdict(dict)
        for date_key, bars in self.bars.items():
            for sid, bar in bars.items():
                self.histories[sid][date_key] = bar

    def _provenance(self, sources):
        require(0 < len(sources) <= 100, "missing or excessive provenance")
        for source in sources:
            for key in ("origin", "rights", "scope"):
                require(isinstance(source[key], str) and 0 < len(source[key]) <= 1000,
                        f"missing source {key}")
            value = source.get("sha256")
            if self.data["kind"] == "licensed" or value is not None:
                require(isinstance(value, str) and len(value) == 64 and
                        all(c in "0123456789abcdef" for c in value), "missing or invalid source hash")

    def _security(self, item):
        sid = token(item["id"], "instrument ID")
        require(sid not in self.master and item["currency"] == "USD", "duplicate ID or mixed currency")
        opening = day(item["listed"])
        ending = day(item["delisted"]) if item["delisted"] else date.max
        require(opening < ending, "invalid listing interval")
        require(instant(item["known"]) <= at(item["listed"], "09:30"), "listing learned after listing date")
        token(item["sector"], "sector")
        token(item["venue"], "venue")
        require(item["role"] in {"equity", "market", "sector"}, "invalid instrument role")
        require(item["aliases"], "missing ticker history")
        previous = item["listed"]
        for label, start, stop in item["aliases"]:
            token(label, "ticker")
            require(previous == start and start == str(day(start)), "noncontiguous ticker history")
            upper = day(stop) if stop else date.max
            require(day(start) < upper <= ending, "invalid ticker interval")
            previous = str(upper)
            label = (item["venue"], label)
            for lower, end, other in self.symbols[label]:
                require(upper <= lower or day(start) >= end, f"overlapping ticker identity {other}/{sid}")
            self.symbols[label].append((day(start), upper, sid))
        require(previous == str(ending), "ticker history stops before listing")
        self.master[sid] = item
        self.listed[item["listed"]].append(sid)

    def active(self, sid, when):
        item = self.master[sid]
        return item["listed"] <= when and (not item["delisted"] or when < item["delisted"])

    def ticker(self, sid, when):
        for ticker, lower, upper in self.master[sid]["aliases"]:
            if lower <= when and (upper is None or when < upper):
                return ticker
        return sid

    def resolve(self, ticker, when, venue):
        when = day(when)
        for lower, upper, sid in self.symbols.get((venue, ticker), []):
            if lower <= when < upper:
                return sid
        return None

    def _bar(self, row):
        key, sid, opening, high, low, close, volume, auction, auction_volume, halted, age = row
        require(key in self.sessions and sid in self.master and self.active(sid, key),
                "bar outside active listing or session")
        require(sid not in self.bars[key], "duplicate bar")
        for price in (opening, high, low, close):
            quantity(price, 1, 100_000_000_000, "price ticks")
        require(low <= min(opening, close) <= max(opening, close) <= high, "invalid OHLC range")
        quantity(volume, 0, 100_000_000_000, "bar volume")
        quantity(auction_volume, 0, volume, "auction volume")
        require(type(halted) is bool and (not halted or volume == 0), "halted bar with trades")
        quantity(age, 0, 1_000_000, "quote age seconds")
        if auction is None:
            require(auction_volume == 0, "auction volume without auction reference")
        else:
            quantity(auction, low, high, "auction price")
            require(auction_volume > 0, "auction price without auction volume")
        self.bars[key][sid] = row[2:]

    def _actions(self, actions):
        order = {"dividend": 0, "spinoff": 1, "split": 2, "symbol": 3, "merger": 4, "delist": 4}
        ids = set()
        lifecycle = set()
        treatment = set()
        symbol_history = set()
        for action in actions:
            sid, date_key, kind = action["sid"], action["date"], action["kind"]
            token(action["id"], "event ID")
            require(action["id"] not in ids and kind in ACTION_TYPES, "duplicate or unsupported action")
            ids.add(action["id"])
            require(sid in self.master and date_key in self.sessions, "unknown action mapping")
            effective = self.sessions[date_key][0]
            require(instant(action["known"]) <= effective, "corporate action metadata learned after effective open")
            require((sid, date_key, kind) not in treatment, "duplicate action treatment")
            treatment.add((sid, date_key, kind))
            terminal = kind in {"merger", "delist"}
            if terminal:
                require(self.master[sid]["delisted"] == date_key and (sid, date_key) not in lifecycle,
                        "terminal action does not match delisting date")
                lifecycle.add((sid, date_key))
            else:
                require(self.active(sid, date_key), "action outside active listing")
            if kind in {"split", "spinoff"} or kind == "merger" and action.get("child"):
                quantity(action["num"], 1, 10_000, "conversion numerator")
                quantity(action["den"], 1, 10_000, "conversion denominator")
            if kind == "split":
                require(action["num"] != action["den"], "no-op split")
            if kind in {"merger", "spinoff"} and (child := action.get("child")):
                require(child in self.master and child != sid and self.active(child, date_key),
                        "invalid successor ID")
                quantity(action["child_mark"], 1, 100_000_000_000, "successor reference mark")
            elif kind == "spinoff":
                require(False, "spin-off requires successor")
            if kind == "spinoff":
                quantity(action["basis_bps"], 0, 10_000, "spin-off basis allocation")
            if terminal or kind == "dividend":
                quantity(action["cash"], int(kind == "dividend"), 100_000_000_000, "cash treatment")
            if terminal and "pay" in action:
                require(day(action["pay"]) >= day(date_key), "terminal cash payable before delisting")
            if kind == "dividend":
                require(day(action["date"]) <= day(action["record"]) <= day(action["pay"]),
                        "invalid ex/record/pay sequence")
            if kind == "symbol":
                require(self.ticker(sid, date_key) == action["symbol"] and
                        any(label == action["symbol"] and start == date_key
                            for label, start, _ in self.master[sid]["aliases"][1:]), "symbol action mismatch")
                symbol_history.add((sid, date_key))
            self.actions[date_key].append(action)
            self.by_instrument[sid].append(action)
        for sid, item in self.master.items():
            effective = item["delisted"]
            if effective in self.sessions:
                require((sid, effective) in lifecycle, "delisting requires explicit terminal consideration")
            for _, start, _ in item["aliases"][1:]:
                if start in self.sessions:
                    require((sid, start) in symbol_history, "ticker boundary requires symbol event")
        for rows in self.actions.values():
            rows.sort(key=lambda item: (order[item["kind"]], item["id"]))
            require(not any(action.get("child") and
                            any(other["sid"] == action["child"] and other["kind"] not in {"symbol", "dividend"}
                                for other in rows) for action in rows), "ambiguous same-open successor treatment")
        for rows in self.by_instrument.values():
            rows.sort(key=lambda item: (item["date"], order[item["kind"]], item["id"]))

    def _fundamentals(self, rows):
        for sid, field, period, known, value in rows:
            require(sid in self.master, "unknown fundamental ID")
            token(field, "fundamental field")
            ts = instant(known)
            require(day(period) < ts.astimezone(ET).date(), "fundamental available before period end")
            quantity(value, -10**15, 10**15, "fundamental value")
            key = (sid, field)
            self.fundamentals[key].append((ts, period, value))
        for observed in self.fundamentals.values():
            observed.sort()
            require(len({(known, period) for known, period, _ in observed}) == len(observed),
                    "duplicate fundamental release")

    def facts(self, sid, field, timestamp):
        snapshot = {}
        for known, period, value in self.fundamentals.get((sid, field), []):
            if known > timestamp:
                break
            snapshot[period] = value
        return snapshot

    def session_on_or_after(self, when):
        return bisect_right(self.dates, when) - int(when in self.index)

    def settlement_index(self, when):
        trade_date = day(when)
        offset = 1 + int(trade_date < ONE_DAY_SETTLEMENT) + int(trade_date < TWO_DAY_SETTLEMENT)
        return self.index[when] + offset
