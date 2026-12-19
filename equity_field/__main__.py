"""Command-line workflows for Equity Field."""

import argparse
import platform
import sys
from pathlib import Path

from . import __version__
from .acceptance import controls
from .calendar import FIRST, LAST, schedule
from .campaign import frozen_plan
from .evidence import record, source_identity, verify
from .fixtures import demo
from .intake import inspect_input
from .market import Market
from .panel import diagnostic
from .storage import Invalid, canonical, read, require, write


def emit(value):
    sys.stdout.buffer.write(canonical(value))


def parser():
    root = argparse.ArgumentParser(prog="equity-field")
    root.add_argument("--version", action="version", version=__version__)
    sub = root.add_subparsers(required=True, dest="command")
    sub.add_parser("doctor")
    history = sub.add_parser("history", help="validate or generate a bounded security history")
    history.add_argument("--input")
    history.add_argument("--profile", choices=("demo", "quick", "full"), default="demo")
    history.add_argument("--out")
    calendar = sub.add_parser("calendar", help="export the dated NYSE core reference")
    calendar.add_argument("--first", default=FIRST)
    calendar.add_argument("--last", default=LAST)
    calendar.add_argument("--out")
    intake = sub.add_parser("audit-input", help="audit coverage, calendar and source bytes")
    intake.add_argument("--input", required=True)
    intake.add_argument("--source-file", action="append", default=[])
    intake.add_argument("--out")
    actions = sub.add_parser("actions", help="inspect corporate actions and alias history")
    actions.add_argument("--input")
    run = sub.add_parser("run", help="produce a read-only manual playback report")
    run.add_argument("--input", required=True)
    run.add_argument("--plan", required=True)
    run.add_argument("--out", required=True)
    witness = sub.add_parser("demo", help="publish the synthetic lifecycle witness")
    witness.add_argument("--out", required=True)
    holdout = sub.add_parser("holdout", help="run a frozen research method")
    holdout.add_argument("--input")
    holdout.add_argument("--method")
    holdout.add_argument("--profile", choices=("quick", "full"), default="quick")
    holdout.add_argument("--out", required=True)
    method = sub.add_parser("method", help="print the frozen synthetic profile for inspection")
    method.add_argument("--profile", choices=("quick", "full"), default="full")
    proof = sub.add_parser("verify", help="verify an existing run and its report")
    proof.add_argument("bundle")
    proof.add_argument("--expected-source")
    proof.add_argument("--input")
    proof.add_argument("--method")
    negative = sub.add_parser("controls", help="challenge the verifier with existing demo or research evidence")
    negative.add_argument("bundle")
    negative.add_argument("--out")
    return root


def execute(args):
    command = args.command
    if command == "doctor":
        require(sys.version_info >= (3, 11), "Python 3.11 or newer is required")
        return {"status": "ready", "python": platform.python_version(), "source": source_identity(),
                "dependency_profile": "standard library and America/New_York system zone database"}
    if command == "history":
        value = read(args.input) if args.input else (
            demo()[0] if args.profile == "demo" else diagnostic(args.profile))
        market = Market(value)
        if args.out:
            require(not Path(args.out).exists(), "history output already exists")
            write(args.out, value)
        return {"kind": value["kind"], "first": market.dates[0], "last": market.dates[-1],
                "hash": market.hash, "instruments": len(market.master), "bars": len(value["bars"]),
                "sessions": len(market.dates), "sources": value["sources"]}
    if command == "calendar":
        result = schedule(args.first, args.last)
        if args.out:
            write(args.out, result)
        return result
    if command == "audit-input":
        result = inspect_input(Market(read(args.input)), args.source_file)
        if args.out:
            write(args.out, result)
        return result
    if command == "actions":
        value = read(args.input) if args.input else demo()[0]
        market = Market(value)
        return {"kind": value["kind"], "hash": market.hash, "actions": value["actions"],
                "ticker_history": {sid: row["aliases"] for sid, row in market.master.items()}}
    if command == "demo":
        value, plan = demo()
        return record(args.out, Market(value), "demo", plan)
    if command == "run":
        return record(args.out, Market(read(args.input)), "manual", read(args.plan))
    if command == "method":
        return frozen_plan(args.profile)
    if command == "holdout":
        require(bool(args.input) == bool(args.method), "supply both external input and frozen method")
        value = read(args.input) if args.input else diagnostic(args.profile)
        method = read(args.method) if args.method else frozen_plan(args.profile)
        return record(args.out, Market(value), "research", method=method)
    if command == "verify":
        return verify(args.bundle, args.expected_source, args.input, args.method)
    if command == "controls":
        witness = verify(args.bundle)
        result = controls(args.bundle, witness["mode"])
        if args.out:
            write(args.out, result)
        return result
    raise Invalid("unknown command")


def main():
    args = parser().parse_args()
    try:
        emit(execute(args))
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader closed the pipe early, as head does. Exit quietly instead of
        # letting the interpreter report a flush error during shutdown.
        try:
            sys.stdout.close()
        except BrokenPipeError:
            pass
        return 0
    except (ValueError, OSError, KeyError, TypeError, IndexError, OverflowError) as error:
        print(f"equity-field: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("equity-field: cancelled", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
