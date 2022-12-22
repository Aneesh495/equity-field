"""Run real rehashed mutations against the independent verifier."""

from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copytree

from .evidence import make_manifest, verify
from .storage import Invalid, read, require, write


def change_event(book, kind, name, value, predicate=lambda row: True):
    next(row for row in book["events"] if row["kind"] == kind and predicate(row))[name] = value


def _demo_cases():
    return [
        ("auction_before_open", "book.json", "fill terms or timestamp",
         lambda book: change_event(book, "fill", "time", "2024-11-26T14:29:59+00:00")),
        ("fabricated_fill_qty", "book.json", "fill terms or timestamp",
         lambda book: change_event(book, "fill", "qty", 21)),
        ("incorrect_split_remapping", "book.json", "action CA-01",
         lambda book: change_event(book, "action", "after", "41")),
        ("unfunded_cash", "book.json", "ledger cash",
         lambda book: book["ledger"][2].update({"cash": book["ledger"][2]["cash"] + 1})),
        ("incorrect_delisting_consideration", "book.json", "action CA-06",
         lambda book: change_event(book, "action", "cash", 10124999, lambda row: row["id"] == "CA-06")),
        ("outside_current_universe", "plan.json", "run input or plan identity",
         lambda plan: plan.update({"market_hash": "f" * 64})),
        ("missing_last_ledger", "book.json", "ledger cash", lambda book: book["ledger"].pop()),
        ("mixed_currency", "input.json", "mixed currency",
         lambda market: market["instruments"][0].update({"currency": "EUR"})),
        ("future_adjustment_basis", "input.json", "adjusted information leaks",
         lambda market: market.update({"price_basis": "back-adjusted"})),
        ("terminal_view_diverges", "report.html", "terminal report does not match", None),
        ("unchecked_corruption", "book.json", "digest mismatch", None),
        ("missing_book", "book.json", "evidence file set mismatch", None),
        ("source_mismatch", None, "source identity mismatch", None),
        ("other_trusted_input", None, "trusted input mismatch", None),
    ]


def _research_cases():
    return [
        ("fabricated_passive_fill", "passive.json", "risk-passive ledger:",
         lambda item: change_event(item["book"], "fill", "qty", 10**9)),
        ("erased_passive_costs", "research.json", "risk-passive execution cost mismatch",
         lambda item: item["modes"]["risk_passive"].update({"cost_ticks": -1})),
        ("omitted_passive_equity_point", "research.json", "risk-passive reference curve mismatch",
         lambda item: item["reference_curves"]["risk_passive"].pop()),
        ("fabricated_grouped_lower_bound", "research.json", "grouped lower bound mismatch",
         lambda item: item["primary_inference"].update({"lower_95_log_excess": 999})),
    ]


def controls(bundle, mode="demo"):
    root = Path(bundle).resolve()
    require(mode in {"demo", "research"}, "controls expect demo or research evidence")
    cases = _demo_cases() if mode == "demo" else _research_cases()
    observed = []
    for name, file, expected, mutate in cases:
        with TemporaryDirectory(prefix=".control-", dir=root.parent) as scratch:
            path = Path(scratch) / "mutant"
            copytree(root, path)
            args = {}
            if mutate:
                data = read(path / file)
                mutate(data)
                write(path / file, data)
            elif name == "missing_book":
                (path / file).unlink()
            elif name == "source_mismatch":
                args["expected_source"] = "f" * 40
            elif name == "other_trusted_input":
                trusted = Path(scratch) / "trusted.json"
                write(trusted, {"origin": "different pinned data"})
                args["trusted_input"] = trusted
            else:
                with (path / file).open("ab") as stream:
                    stream.write(b"\n")
            if mutate or name == "terminal_view_diverges":
                write(path / "manifest.json", make_manifest(path, read(root / "manifest.json")["entries"]))
            try:
                verify(path, **args)
            except Invalid as error:
                require(expected in str(error), f"{name}: expected {expected}, observed {error}")
                observed.append({"name": name, "ordinary_hashes_recomputed": bool(mutate or
                                 name == "terminal_view_diverges"), "expected": expected,
                                 "observed": str(error), "status": "rejected", "expected_cli_exit": 2})
            else:
                raise Invalid(f"{name}: verifier accepted invalid evidence")
    return {"attempted": len(cases), "rejected": len(observed), "controls": observed}
