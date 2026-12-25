"""NYSE core cash-equity hours transcribed from dated exchange notices."""

from datetime import time, timedelta

from .market import day
from .storage import digest, require

FIRST = "2016-01-01"
LAST = "2024-12-31"

# See docs/SOURCES.md for the notices covering each dated group.
CLOSURES = {
    2016: "01-01 01-18 02-15 03-25 05-30 07-04 09-05 11-24 12-26",
    2017: "01-02 01-16 02-20 04-14 05-29 07-04 09-04 11-23 12-25",
    2018: "01-01 01-15 02-19 03-30 05-28 07-04 09-03 11-22 12-05 12-25",
    2019: "01-01 01-21 02-18 04-19 05-27 07-04 09-02 11-28 12-25",
    2020: "01-01 01-20 02-17 04-10 05-25 07-03 09-07 11-26 12-25",
    2021: "01-01 01-18 02-15 04-02 05-31 07-05 09-06 11-25 12-24",
    2022: "01-17 02-21 04-15 05-30 06-20 07-04 09-05 11-24 12-26",
    2023: "01-02 01-16 02-20 04-07 05-29 06-19 07-04 09-04 11-23 12-25",
    2024: "01-01 01-15 02-19 03-29 05-27 06-19 07-04 09-02 11-28 12-25",
}
EARLY_CLOSES = {
    2016: "11-25",
    2017: "07-03 11-24",
    2018: "07-03 11-23 12-24",
    2019: "07-03 11-29 12-24",
    2020: "11-27 12-24",
    2021: "11-26",
    2022: "11-25",
    2023: "07-03 11-24",
    2024: "07-03 11-29 12-24",
}


def schedule(first, last):
    """Export known core sessions. Refuse extrapolation outside the source dates."""
    left, right = day(first), day(last)
    require(FIRST <= first <= last <= LAST, f"NYSE reference covers {FIRST} through {LAST}")
    closures = {f"{year}-{key}" for year in range(left.year, right.year + 1)
                for key in CLOSURES[year].split()}
    short = {f"{year}-{key}" for year in range(left.year, right.year + 1)
             for key in EARLY_CLOSES[year].split()}
    sessions = []
    for offset in range((right - left).days + 1):
        current = left + timedelta(days=offset)
        key = str(current)
        if current.weekday() < 5 and key not in closures:
            sessions.append([key, "09:30", "13:00" if key in short else "16:00"])
    return {"schema": 1, "reference": "XNYS-core-2016-2024", "first": first, "last": last,
            "sessions": sessions, "sessions_hash": digest(sessions)}


def compare_calendar(sessions):
    """Compare supplied sessions over the intersection with the reference range."""
    actual = {}
    for key, opening, closing in sessions:
        day(key)  # Validate before lexical bounds or outside-reference classification.
        # Compare valid nonstandard hours as mismatches, but never classify
        # malformed or backward sessions as merely outside reference coverage.
        try:
            first_time, last_time = time.fromisoformat(opening), time.fromisoformat(closing)
        except (TypeError, ValueError):
            require(False, "invalid session hours")
        require(first_time.tzinfo is None and last_time.tzinfo is None
                and first_time.strftime("%H:%M") == opening and last_time.strftime("%H:%M") == closing
                and first_time < last_time, "invalid session hours")
        require(key not in actual, f"duplicate calendar session: {key}")
        actual[key] = [opening, closing]
    require(bool(actual), "empty supplied calendar")
    first, last = max(min(actual), FIRST), min(max(actual), LAST)
    if first > last:
        return {"status": "outside_reference", "reference_first": FIRST, "reference_last": LAST}
    reference = schedule(first, last)
    expected = {key: [opening, closing] for key, opening, closing in reference["sessions"]}
    visible = {key for key in actual if first <= key <= last}
    missing, extra = sorted(set(expected) - visible), sorted(visible - set(expected))
    hours = [{"date": key, "expected": expected[key], "supplied": actual[key]}
             for key in sorted(set(expected) & visible) if actual[key] != expected[key]]
    outside = len(actual) - len(visible)
    status = "mismatch" if missing or extra or hours else "partial" if outside else "match"
    return {"status": status, "first_compared": first, "last_compared": last,
            "expected_sessions": len(expected), "compared_supplied_sessions": len(visible),
            "sessions_outside_reference": outside, "missing_sessions": missing,
            "extra_sessions": extra, "wrong_hours": hours, "reference_hash": reference["sessions_hash"]}
