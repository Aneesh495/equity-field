"""Audit normalized scope and receipt hashes before starting a historical run."""

from collections import Counter
from hashlib import file_digest
from pathlib import Path

from .calendar import compare_calendar
from .market import day
from .signals import MAX_RESEARCH_QUOTE_AGE
from .storage import require


def check_sources(receipts, paths):
    declared = {item["sha256"] for item in receipts if "sha256" in item}
    observed = []
    for raw in paths:
        path = Path(raw)
        require(path.is_file(), "source audit requires ordinary files")
        with path.open("rb") as stream:
            fingerprint = file_digest(stream, "sha256").hexdigest()
        observed.append(fingerprint)
    matched = set(observed) & declared
    status = "not_checked"
    if observed:
        status = "match" if matched == declared == set(observed) else "mismatch"
    return {"status": status, "declared_sha256": sorted(declared), "matched_sha256": sorted(matched),
            "missing_sha256": sorted(declared - matched), "unmatched_sha256": sorted(set(observed) - declared),
            "submitted_files": len(observed), "rights": "operator declaration, independent authorization unverified"}


def inspect_input(market, paths=()):
    """Measure actual coverage against the supplied listing and session denominator."""
    role_counts = Counter(row["role"] for row in market.master.values())
    counts = Counter()
    by_listing = []
    for sid, item in sorted(market.master.items()):
        lo = market.session_on_or_after(item["listed"])
        hi = market.session_on_or_after(item["delisted"]) if item["delisted"] else len(market.dates)
        active = hi - lo
        history = market.histories.get(sid, {})
        halted = sum(bar[7] for bar in history.values())
        stale = sum(not bar[7] and bar[8] > MAX_RESEARCH_QUOTE_AGE for bar in history.values())
        fresh = len(history) - stale - halted
        missing = active - len(history)
        if item["role"] == "equity":
            counts.update({"listing_sessions": active, "fresh": fresh, "halted": halted,
                           "stale": stale, "absent": missing, "observed_equity_ids": int(bool(history))})
        if missing or stale or halted:
            by_listing.append({"sid": sid, "role": item["role"], "active": active,
                               "fresh": fresh, "halted": halted, "stale": stale, "absent": missing})
    first, last = (day(market.dates[index]) for index in (0, -1))
    if first.year <= 9991:
        try:
            eighth_year = first.replace(year=first.year + 8)
        except ValueError:
            eighth_year = first.replace(year=first.year + 8, day=28)
    else:
        eighth_year = None
    actions = Counter(item["kind"] for group in market.actions.values() for item in group)
    return {"schema": 1, "market_hash": market.hash, "kind": market.data["kind"],
            "scope": {"first": str(first), "last": str(last), "sessions": len(market.dates),
                      "instrument_roles": dict(sorted(role_counts.items())),
                      "eight_year_span_present": eighth_year is not None and last >= eighth_year,
                      "100_observed_equity_ids_present": counts["observed_equity_ids"] >= 100},
            "equity_observations": dict(sorted(counts.items())), "nonfresh_by_listing": by_listing,
            "actions": dict(sorted(actions.items())), "calendar": compare_calendar(market.data["sessions"]),
            "source_receipts": check_sources(market.data["sources"], paths),
            "historical_gate": "blocked" if market.data["kind"] == "synthetic" else "unverified"}
