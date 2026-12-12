"""Raw single-process replay timings with result equivalence checks."""

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from equity_field.audit import verify_book
from equity_field.evidence import source_identity
from equity_field.engine import playback
from equity_field.fixtures import demo
from equity_field.market import Market
from equity_field.storage import digest, read


def sample(label, work, expected, repetitions):
    measurements = []
    for index in range(repetitions):
        try:
            started = time.perf_counter_ns()
            observed = digest(work())
            elapsed = time.perf_counter_ns() - started
            measurements.append({"trial": index + 1, "nanoseconds": elapsed,
                                 "output_sha256": observed, "equal": observed == expected})
        except (ValueError, OSError) as error:
            measurements.append({"trial": index + 1, "failure": str(error), "equal": False})
    values = [row["nanoseconds"] for row in measurements if row["equal"]]
    return {"test": label, "attempted": repetitions, "passed": len(values), "runs": measurements,
            "median_ns": statistics.median(values) if values else None,
            "min_ns": min(values) if values else None, "max_ns": max(values) if values else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle")
    parser.add_argument("--repetitions", type=int, default=15, choices=range(3, 51), metavar="3..50")
    args = parser.parse_args()
    if args.bundle:
        root = Path(args.bundle)
        raw, plan, book = (read(root / filename) for filename in ("input.json", "plan.json", "book.json"))
    else:
        raw, plan = demo()
        book = playback(Market(raw), plan)
    market = Market(raw)
    results = [
        sample("replay without market parsing", lambda: playback(market, plan), digest(book), args.repetitions),
        sample("independent accounting audit", lambda: verify_book(market, plan, book),
               digest(verify_book(market, plan, book)), args.repetitions),
    ]
    print(json.dumps({"runtime": platform.python_version(), "machine": platform.machine(),
                      "platform": platform.platform(), "source": source_identity(), "market": market.hash,
                      "book": digest(book), "bars": len(raw["bars"]), "sessions": len(book["ledger"]),
                      "order_requests": len(plan["orders"]), "processes": 1, "repetitions": args.repetitions,
                      "arguments": sys.argv[1:], "clock": "monotonic wall", "results": results}, indent=2))
    return 0 if all(row["passed"] == args.repetitions for row in results) else 1


if __name__ == "__main__":
    sys.exit(main())
