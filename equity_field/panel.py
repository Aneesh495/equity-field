"""Bounded authored panel used to exercise the complete research path."""

import calendar
import math
import random
from datetime import date, timedelta

from .fixtures import data_shell, instrument
from .market import TICKS

SECTORS = ("Technology", "Health", "Industrials", "Finance", "Energy", "Consumer")


def easter(year):
    century, remainder = divmod(year, 100)
    moon = (19 * (year % 19) + century - century // 4 - (century - (century + 8) // 25 + 1) // 3 + 15) % 30
    weekday = (32 + 2 * (century % 4) + 2 * (remainder // 4) - moon - remainder % 4) % 7
    offset = moon + weekday - 7 * ((year % 19 + 11 * moon + 22 * weekday) // 451) + 114
    return date(year, offset // 31, offset % 31 + 1)


def nth(year, month, weekday, count):
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (count - 1))


def observed(value):
    return value + timedelta(days={5: -1, 6: 1}.get(value.weekday(), 0))


def synthetic_sessions(first, last):
    for year in range(first, last + 1):
        memorial = date(year, 5, 31) - timedelta(days=date(year, 5, 31).weekday())
        thanks = nth(year, 11, 3, 4)
        jan = date(year, 1, 1)
        holidays = {jan if jan.weekday() == 5 else observed(jan), nth(year, 1, 0, 3),
                    nth(year, 2, 0, 3), easter(year) - timedelta(days=2), memorial,
                    observed(date(year, 7, 4)), nth(year, 9, 0, 1), thanks,
                    observed(date(year, 12, 25)), date(2018, 12, 5)}
        if year >= 2022:
            holidays.add(observed(date(year, 6, 19)))
        half = {date(year, 7, 3), thanks + timedelta(days=1), date(year, 12, 24)}
        for index in range(365 + calendar.isleap(year)):
            key = jan + timedelta(days=index)
            if key.weekday() < 5 and key not in holidays:
                yield str(key), "09:30", "13:00" if key in half else "16:00"


def regime(key):
    if "2020-02-20" <= key <= "2020-04-30":
        return "pandemic-shaped shock"
    if "2022-01-01" <= key <= "2022-10-31":
        return "drawdown"
    return "ordinary"


def diagnostic(profile):
    size, first, last = {"quick": (24, 2019, 2022), "full": (108, 2016, 2024)}[profile]
    sessions = list(synthetic_sessions(first, last))
    keys = [session[0] for session in sessions]
    rng = random.Random(51721)
    names, actions = [], []
    metadata = {}
    market = instrument("BENCH-M", "INDEX", keys[0], None, "Market", "market")
    names.append(market)
    for i, sector in enumerate(SECTORS):
        names.append(instrument(f"BENCH-S{i}", f"INDEX{i}", keys[0], None, sector, "sector"))
    for i in range(size):
        sid = f"EF-{i:03}"
        sector = SECTORS[i % len(SECTORS)]
        start = i * 2 if i < size - 8 else 175 + (i % 8) * 35
        end = len(keys) - 100 - (i % 7) * 55 if i % 9 == 3 else None
        names.append(instrument(sid, f"F{i:03}", keys[start], keys[end] if end else None, sector))
        metadata[sid] = (0.65 + rng.random() * 0.7, rng.random() * 0.00035 - 0.0001)
    prices = {}
    boxes = []
    start_dates, end_dates = {}, {}
    for row in names:
        start_dates.setdefault(row["listed"], []).append(row)
        end_dates.setdefault(row["delisted"], []).append(row)
    active = {}
    trend = {row["id"]: 0.0 for row in names}
    for i, key in enumerate(keys):
        for row in start_dates.get(key, []):
            sid = row["id"]
            active[sid] = row
            prices[sid] = round(TICKS * (24 + rng.random() * 91))
        for row in end_dates.get(key, []):
            sid = row["id"]
            actions.append({"id": f"D-{sid}", "sid": sid, "date": key, "kind": "delist",
                            "known": key + "T12:00:00Z", "cash": round(prices[sid] * 0.66),
                            "pay": keys[min(i + 4, len(keys) - 1)]})
            del active[sid]
        state = regime(key)
        volatility = {"ordinary": 0.007, "drawdown": 0.012, "pandemic-shaped shock": 0.026}[state]
        average = {"ordinary": 0.00045, "drawdown": -0.00055, "pandemic-shaped shock": -0.0017}[state]
        common = rng.gauss(average, volatility)
        shifts = {group: rng.gauss(0, 0.0045) for group in SECTORS}
        for sid, row in active.items():
            opening = previous = prices[sid]
            idx = int(sid[-3:]) if sid.startswith("EF-") else None
            if idx is not None:
                if i % 252 == 80 + idx % 31 and i > 25:
                    cash = max(1, previous // 300)
                    actions.append({"id": f"C-{sid}-{i}", "sid": sid, "date": key, "kind": "dividend",
                                    "known": keys[i-3] + "T22:00:00Z", "cash": cash,
                                    "record": key, "pay": keys[min(i+10, len(keys)-1)]})
                    opening -= cash
                if i == 240 + idx * 3 and idx % 11 == 4:
                    actions.append({"id": f"S-{sid}", "sid": sid, "date": key, "kind": "split",
                                    "known": keys[i-5] + "T22:00:00Z", "num": 2, "den": 1})
                    opening //= 2
                beta, drift = metadata[sid]
                trend[sid] = 0.963 * trend[sid] + rng.gauss(0, 0.00052)
                change = beta * common + shifts[row["sector"]] + trend[sid] + drift + rng.gauss(0, 0.012)
            else:
                change = common + shifts.get(row["sector"], 0)
            target = max(7000, round(opening * math.exp(change)))
            volume = (160000 + rng.randrange(950000)) if idx is not None else 9_000_000
            stop = idx is not None and i % 271 == idx and i > 300
            if stop:
                target, volume = opening, 0
            high = round(max(opening, target) * (1.002 + abs(change)*0.2))
            low = round(min(opening, target) * (0.998 - abs(change)*0.2))
            boxes.append([key, sid, opening, high, low, target, volume, None, 0, stop, 0])
            prices[sid] = target
    return data_shell(sessions, names, boxes, actions)
