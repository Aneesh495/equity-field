"""Redistributable synthetic witnesses. No historical observations are generated."""

from copy import deepcopy

from .engine import RULES
from .market import Market, TICKS

ORIGIN = [{"origin": "Equity Field authored fixture", "rights": "repository license",
           "scope": "invented identities, prices and events for executable specification"}]


def instrument(sid, ticker, first, end=None, sector="Industrials", role="equity", aliases=None):
    return {"id": sid, "currency": "USD", "venue": "XNYS", "listed": first, "delisted": end,
            "known": first + "T00:00:00Z", "sector": sector, "role": role",
            "aliases": aliases or [[ticker, first, end]]}


def data_shell(sessions, securities, bars, actions, fundamentals=None):
    return {"schema": 1, "kind": "synthetic", "currency": "USD", "price_basis": "raw",
            "timezone": "America/New_York", "sources": deepcopy(ORIGIN), "sessions": sessions,
            "instruments": securities, "bars": bars, "actions": actions,
            "fundamentals": fundamentals or []}


def demo():
    dates = ["2024-11-25", "2024-11-26", "2024-11-27", "2024-11-29", "2024-12-02",
             "2024-12-03", "2024-12-04", "2024-12-05", "2024-12-06", "2024-12-09"]
    a, b, c, d, e, f, g, h, i, j = dates
    instruments = [
        instrument("EF-101", "RIV", a, i, aliases=[["RIV", a, e], ["RVR", e, i]]),
        instrument("EF-202", "LFD", e, None, "Technology"),
        instrument("EF-303", "RIV", e, None, "Technology"),
        instrument("EF-404", "STL", a, None),
    ]
    sessions = [[key, "09:30", "13:00" if key == d else "16:00"] for key in dates]
    bars = []
    for key, price in zip(dates[:8], (50, 50, 25, 26, 23, 23, 47, 49), strict=True):
        p = price * TICKS
        bars.append([key, "EF-101", p, p + TICKS, p - TICKS, p, 8000, p if key == b else None,
                     2000 if key == b else 0, False, 0])
    for key in dates[4:]:
        bars.append([key, "EF-202", 6*TICKS, 7*TICKS, 5*TICKS, 6*TICKS, 1200, None, 0, False, 0])
        bars.append([key, "EF-303", 11*TICKS, 12*TICKS, 10*TICKS, 11*TICKS, 1000, None, 0,
                     False, 0])
    for key in dates:
        age = 500 if key == b else 0
        halted = key == c
        bars.append([key, "EF-404", 21*TICKS, 22*TICKS, 20*TICKS, 21*TICKS,
                     0 if halted else 1000, None, 0, halted, age])
    known = "2024-11-25T12:00:00Z"
    actions = [
        {"id": "CA-01", "sid": "EF-101", "date": c, "kind": "split", "num": 2, "den": 1},
        {"id": "CA-02", "sid": "EF-101", "date": d, "kind": "dividend",
         "cash": 5000, "record": d, "pay": f},
        {"id": "CA-03", "sid": "EF-101", "date": e, "kind": "spinoff",
         "num": 1, "den": 2, "child": "EF-202", "child_mark": 6*TICKS, "basis_bps": 1150},
        {"id": "CA-04", "sid": "EF-101", "date": e, "kind": "symbol", "symbol": "RVR"},
        {"id": "CA-05", "sid": "EF-101", "date": g, "kind": "split", "num": 1, "den": 2},
        {"id": "CA-06", "sid": "EF-101", "date": i, "kind": "merger", "cash": 45*TICKS,
         "num": 1, "den": 3, "child": "EF-202", "child_mark": 6*TICKS},
    ]
    for action in actions:
        action["known"] = known
    data = data_shell(sessions, instruments, bars, actions,
                      [["EF-101", "earnings", "2024-09-30", "2024-11-26T23:00:00Z", 100],
                       ["EF-101", "earnings", "2024-09-30", "2024-12-02T15:00:00Z", 120]])
    market = Market(data)
    plan = {"schema": 1, "market_hash": market.hash, "start": a, "end": j, "rules": RULES.copy(),
            "initial_cash": 8000*TICKS, "cancels": [[d, "exit-stale"]], "orders": [
                {"id": "open-auction", "sid": "EF-101", "side": "buy", "qty": 30,
                 "phase": "auction", "ttl": 3, "date": a},
                {"id": "stale-entry", "sid": "EF-404", "side": "buy", "qty": 8,
                 "phase": "regular", "ttl": 2, "date": a},
                {"id": "halfday-entry", "sid": "EF-101", "side": "buy", "qty": 5,
                 "phase": "regular", "ttl": 1, "date": c},
                {"id": "exit-stale", "sid": "EF-404", "side": "sell", "qty": 1,
                 "phase": "regular", "ttl": 2, "date": c},
                {"id": "child-trim", "sid": "EF-202", "side": "sell", "qty": 3,
                 "phase": "regular", "ttl": 1, "date": e},
                {"id": "new-ticker-owner", "sid": "EF-303", "side": "buy", "qty": 4,
                 "phase": "regular", "ttl": 1, "date": f},
            ]}
    return data, plan
