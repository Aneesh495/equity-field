"""Independent reconciliation of the prespecified passive comparison."""

import math
import random
from decimal import Decimal, localcontext

from .audit import verify_book
from .storage import Invalid, require


def _close(expected, label, observed, tolerance=1e-8):
    require(type(observed) in (int, float) and math.isfinite(observed)
            and abs(expected - observed) <= tolerance, f"research {label} mismatch")


def _quarter_excess(strategy, passive, capital):
    """Compute each quarter from boundary values using the log-return identity."""
    prior_strategy = prior_passive = capital
    last_strategy = last_passive = capital
    quarter = None
    deltas = []
    with localcontext() as context:
        context.prec = 36
        for left, right in zip(strategy, passive, strict=True):
            stamp = left["date"]
            require(stamp == right["date"], "research comparison is not date-aligned")
            require(left["equity"] > 0 and right["equity"] > 0, "research comparison requires positive equity")
            key = (stamp[:4], (int(stamp[5:7]) - 1) // 3)
            if quarter is not None and key != quarter:
                deltas.append(float((Decimal(last_strategy) * prior_passive /
                                     (Decimal(last_passive) * prior_strategy)).ln()))
                prior_strategy, prior_passive = last_strategy, last_passive
            quarter = key
            last_strategy, last_passive = left["equity"], right["equity"]
        deltas.append(float((Decimal(last_strategy) * prior_passive /
                             (Decimal(last_passive) * prior_strategy)).ln()))
    return deltas


def _portfolio_metrics(label, book, capital, declared):
    rows = book["ledger"]
    require(declared["sessions"] == len(rows), f"research {label} session count mismatch")
    fills = sum(row["kind"] == "fill" for row in book["events"])
    require(declared["fills"] == fills, f"research {label} fill count mismatch")
    require(declared["cost_ticks"] == rows[-1]["cost"], f"research {label} execution cost mismatch")
    _close(float(Decimal(rows[-1]["equity"] - capital) / capital),
           f"{label} after-cost net return", declared["net"])


def audit_comparison(market, plan, book, comparator, method, research):
    passive_plan, passive_book = comparator["plan"], comparator["book"]
    require(method["baseline"] == "risk_passive" and set(comparator) == {"plan", "book"},
            "research comparator identity mismatch")
    common = ("market_hash", "start", "end", "initial_cash", "rules")
    require(all(passive_plan[key] == plan[key] for key in common)
            and method["initial_cash"] == plan["initial_cash"] and method["rules"] == plan["rules"],
            "research comparator changes the market, schedule, funding or execution rules")
    try:
        replay = verify_book(market, passive_plan, passive_book)
    except Invalid as error:
        raise Invalid(f"risk-passive ledger: {error}") from error

    capital = plan["initial_cash"]
    left, right = book["ledger"], passive_book["ledger"]
    modes = research["modes"]
    _portfolio_metrics("strategy", book, capital, modes["learned"])
    _portfolio_metrics("risk-passive", passive_book, capital, modes["risk_passive"])
    require(research["reference_curves"]["risk_passive"] == [[row["date"], row["equity"]] for row in right],
            "research risk-passive reference curve mismatch")
    require(len(left) == len(right), "research comparison session count mismatch")
    deltas = _quarter_excess(left, right, capital)
    parameters = method["statistics"]
    count = parameters["draws"]
    require(type(count) is int and 1 <= count <= 10_000 and 0 < parameters["confidence"] < 1,
            "invalid grouped inference parameters")
    observed = math.fsum(deltas)
    rng = random.Random(parameters["seed"])
    estimates = sorted(math.fsum(rng.choices(deltas, k=len(deltas))) for _ in range(count))
    cutoff = estimates[int((1 - parameters["confidence"]) * count)]
    summary = research["primary_inference"]
    require(summary["quarters"] == len(deltas), "research paired quarter count mismatch")
    _close(observed, "paired log excess", summary["paired_log_excess"])
    _close(cutoff, "grouped lower bound", summary["lower_95_log_excess"])
    return {"passive_sessions": replay["sessions"], "paired_quarters": len(deltas)}
