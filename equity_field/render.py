"""Assemble a local, script-safe report from stored execution and research artifacts."""

import json
from importlib.resources import files


def render(market, plan, book, research, run_id):
    source = files("equity_field").joinpath("web")
    dates = {row["date"] for row in book["ledger"]}
    brief = {key: research[key] for key in
             ("modes", "heldout", "regimes", "primary_inference", "risk_match", "reference_curves", "rebalance")} if research else None
    data = {"kind": market.data["kind"], "plan": {"initial_cash": plan["initial_cash"]},
            "book": book, "research": brief, "run_id": run_id,
            "sessions": {key: close for key, _, close in market.data["sessions"] if key in dates}}
    payload = json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":")).replace("<", "\\u003c")
    return (source.joinpath("report.html").read_text(encoding="utf-8")
            .replace("/* STYLE */", source.joinpath("report.css").read_text(encoding="utf-8"))
            .replace("/* SCRIPT */", source.joinpath("report.js").read_text(encoding="utf-8"))
            .replace("/* PAYLOAD */", payload)).encode("utf-8")
