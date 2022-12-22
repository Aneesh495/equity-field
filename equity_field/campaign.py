"""Frozen research folds, controls and self-financing portfolio comparisons."""

import math
import random
import statistics
from collections import defaultdict
from copy import deepcopy
from datetime import date

from .engine import Engine, RULES
from .market import TICKS
from .panel import regime
from .signals import (HORIZON, LOOKBACK, SEEDS, VARIANTS, MODEL_FIELDS, compounded, covariance,
                      equity_returns, fit, make_frames, predict, training_data)
from .storage import digest, require

CAPITAL = 1_000_000 * TICKS
MODES = ("learned", "risk_passive", "market", "sector", "relative_momentum",
         "absolute_momentum", "reversal", "equal_selected", "randomized", "lagged",
         "shuffled_membership", "double_cost", "slow_arrival")
RISK = {"target_beta": 0.70, "gross_limit": 0.97, "sector_cap": 0.34,
        "name_cap": 0.18, "turnover_cap": 0.48, "selected_names": 12}


def frozen_plan(profile):
    if profile == "quick":
        validation = ["2020-01-01", "2020-12-31"]
        folds = [(2021, "01-01", "06-30"), (2021, "07-01", "12-31"),
                 (2022, "01-01", "06-30"), (2022, "07-01", "12-31")]
        development_start = "2019-01-01"
    else:
        validation = ["2019-01-01", "2019-12-31"]
        development_start = "2016-01-01"
        folds = [(year, "01-01", "12-31") for year in range(2020, 2025)]
    return {"schema": 1, "profile": profile, "development_start": development_start,
            "validation": validation, "holdout": [[f"{y}-{first}", f"{y}-{last}"]
                                                 for y, first, last in folds],
            "market_id": "BENCH-M", "initial_cash": CAPITAL, "rules": RULES.copy(),
            "primary": "learned", "baseline": "risk_passive", "risk": RISK.copy(),
            "decision_interval": HORIZON, "seeds": list(SEEDS), "variants": deepcopy(VARIANTS),
            "statistics": {"group": "calendar quarter", "draws": 2000, "seed": 1489,
                           "confidence": 0.95, "correction": "Bonferroni across 30 trials"}}


def _periods(market, spec):
    require(spec["schema"] == 1 and spec["decision_interval"] == HORIZON and spec["risk"] == RISK,
            "unsupported campaign schema or policy")
    for key in ("primary", "baseline", "seeds", "variants", "statistics"):
        require(digest(spec[key]) == digest(frozen_plan("full")[key]), f"campaign changes frozen {key}")
    block = [spec["validation"], *spec["holdout"]]
    require(3 <= len(block) <= 12, "expected validation and multiple held-out folds")
    windows = []
    for left, right in block:
        require(str(date.fromisoformat(left)) == left and str(date.fromisoformat(right)) == right
                and left < right, "invalid dated fold")
        lo = market.session_on_or_after(left)
        hi = market.session_on_or_after(right)
        if hi < len(market.dates) and market.dates[hi] == right:
            hi += 1
        require(0 <= lo < hi <= len(market.dates) and hi - lo >= HORIZON * 2, "missing fold sessions")
        require(market.dates[0][:4] <= left[:4] and right[:4] <= market.dates[-1][:4],
                "fold outside data coverage")
        if windows:
            require(lo == windows[-1][1], "folds must be disjoint and contiguous in sessions")
        windows.append((lo, hi))
    begin = market.session_on_or_after(spec["development_start"])
    require(begin + LOOKBACK + 2 * HORIZON < windows[0][0], "development window too short")
    return begin, windows


def select(mode, frame, forecast, previous, rng):
    keys = sorted(frame)
    if mode == "risk_passive":
        return keys
    if mode == "randomized":
        return rng.sample(keys, min(RISK["selected_names"], len(keys)))
    if mode == "shuffled_membership":
        values = sorted(forecast.values())
        rng.shuffle(values)
        scores = dict(zip(keys, values, strict=True))
    elif mode == "relative_momentum":
        scores = {sid: row["x"][0] for sid, row in frame.items()}
    elif mode == "absolute_momentum":
        scores = {sid: row["raw_mom"] for sid, row in frame.items() if row["raw_mom"] > 0}
    elif mode == "reversal":
        scores = {sid: row["x"][2] for sid, row in frame.items()}
    elif mode == "lagged":
        scores = {sid: previous[sid] for sid in keys if sid in previous}
    else:
        scores = forecast
    return sorted(scores, key=lambda sid: (-scores[sid], sid))[:RISK["selected_names"]]


def allocation(selected, frame, mode):
    if not selected:
        return {}
    variances = [frame[sid]["volatility"] ** 2 for sid in selected]
    center = max(statistics.median(variances), 1e-8)
    raw = {sid: (1.0 if mode in {"risk_passive", "equal_selected"}
                 else 1.0 / (0.65 * center + 0.35 * variance))
           for sid, variance in zip(selected, variances, strict=True)}
    denominator = sum(raw.values())
    weighted_beta = sum(raw[sid] * frame[sid]["beta"] for sid in raw) / denominator
    gross = min(RISK["gross_limit"], RISK["target_beta"] / max(0.3, weighted_beta))
    weights = {sid: min(RISK["name_cap"], gross * strength / denominator) for sid, strength in raw.items()}
    sectors = defaultdict(float)
    for sid, value in weights.items():
        sectors[frame[sid]["sector"]] += value
    return {sid: weight * min(1, RISK["sector_cap"] / sectors[frame[sid]["sector"]])
            for sid, weight in weights.items()}


def run_policy(market, spec, windows, frames, weights, mode, control_seed=321,
               include_trace=False):
    rules = spec["rules"].copy()
    if mode == "double_cost":
        rules["half_spread_bps"] *= 2
        rules["max_impact_bps"] *= 2
        rules["commission_ticks"] *= 2
    if mode == "slow_arrival":
        rules["arrival_seconds"] = 86400
    account = Engine(market, spec["initial_cash"], rules)
    rng = random.Random(control_seed)
    left, right = windows[0][0], windows[-1][1]
    orders = []
    forecast_rows, decision_rows = [], []
    previous = {}
    decisions = 0
    examples = []
    schedule = {lo: num for num, (lo, _) in enumerate(windows)}
    current_fold = 0
    for index in range(left, right):
        if index in schedule:
            current_fold = schedule[index]
        key = market.dates[index]
        account.step(key)
        if index not in frames or index + 1 == right:
            continue
        decisions += 1
        frame = frames[index]
        models = weights[current_fold]
        forecast = {sid: statistics.mean(predict(model, row["x"]) for model in models)
                    for sid, row in frame.items()}
        for sid, row in frame.items():
            if mode == "learned" and row["label"] is not None and row["label_end"] < windows[current_fold][1]:
                examples.append((forecast[sid], row["label"]))
        if mode == "market":
            target = {spec["market_id"]: RISK["gross_limit"]}
        elif mode == "sector":
            proxies = [sid for sid, item in market.master.items() if item["role"] == "sector"
                       and sid in market.bars[key]]
            target = {sid: RISK["gross_limit"] / len(proxies) for sid in proxies}
        else:
            selected = select(mode, frame, forecast, previous, rng)
            target = allocation(selected, frame, mode)
        previous = forecast
        row = account.rows[-1]
        market_bars = market.bars[key]
        nav = row["equity"]
        changes = []
        for sid in sorted(set(target) | set(account.positions)):
            if sid not in market_bars or market_bars[sid][7] or market_bars[sid][8] > rules["max_quote_age"]:
                continue
            mark = market_bars[sid][3]
            held = account.positions.get(sid, 0)
            quantity = int(target.get(sid, 0) * nav / mark - held)
            if quantity:
                changes.append((sid, quantity, mark))
        turnover = sum(abs(qty) * mark for _, qty, mark in changes)
        budget = min(1, (RISK["turnover_cap"] * nav) / max(1, turnover))
        for sid, delta, _ in changes:
            size = int(abs(delta) * budget)
            if size:
                order = {"date": key, "id": f"R{index:05}-{sid}", "sid": sid, "qty": size,
                         "ttl": 3, "phase": "regular", "side": "buy" if delta > 0 else "sell"}
                orders.append(order)
                account.submit(order)
        if include_trace:
            realized_sectors = defaultdict(float)
            for holding in row["positions"]:
                realized_sectors[market.master[holding["sid"]]["sector"]] += holding["value"] / nav
            estimated_beta = sum(target[sid] * frame[sid]["beta"] for sid in target if sid in frame)
            decision_rows.append({"date": key, "eligible": len(frame), "target_gross": round(sum(target.values()), 7),
                                  "target_beta": round(estimated_beta, 7),
                                  "gross_exposure": round(row["exposure"] / nav, 7),
                                  "target_turnover": round(budget * turnover / nav, 7),
                                  "actual_sectors": sorted(realized_sectors.items())})
            forecast_rows.extend({"date": key, "sid": sid, "probability": round(forecast[sid], 7),
                                  "weight": round(target.get(sid, 0), 7),
                                  "trailing_beta": round(frame[sid]["beta"], 7)}
                                 for sid in sorted(forecast, key=lambda sid: (-forecast[sid], sid))[:12])
    report = {"schema": 1, "events": account.events, "ledger": account.rows}
    plan = {"schema": 1, "market_hash": market.hash, "start": market.dates[left],
            "end": market.dates[right-1], "initial_cash": spec["initial_cash"], "rules": rules,
            "orders": orders, "cancels": []}
    trace = {"forecasts": forecast_rows, "decisions": decision_rows, "rebalance_count": decisions,
             "scored_forecasts": len(examples),
             "brier": round(statistics.mean((p - y) ** 2 for p, y in examples), 8) if examples else None}
    return plan, report, trace


def daily_rows(book, starting):
    prior = starting
    output = []
    for row in book["ledger"]:
        output.append((row["date"], row["equity"] / prior - 1))
        prior = row["equity"]
    return output


def evaluate(report, market_series, indices, origin, trace):
    rows = report["ledger"]
    daily = daily_rows(report, origin)
    selected = [num for num in indices if 0 <= num < len(rows)]
    seq = [daily[num][1] for num in selected]
    benchmark = [market_series[num] for num in selected]
    group = [rows[num] for num in selected]
    peak = equity = 1
    max_drawdown = 0.0
    for change in seq:
        equity *= 1 + change
        peak = max(peak, equity)
        max_drawdown = min(max_drawdown, equity/peak - 1)
    variance = statistics.variance(benchmark) if len(benchmark) > 1 else 0
    dates = {row["date"] for row in group}
    fills = [event for event in report["events"] if event["kind"] == "fill" and event["date"] in dates]
    modeled_cost = sum((abs(event["price"]-event["reference"])*event["qty"] + event["fee"])
                       for event in fills)
    turnover = sum(event["price"] * event["qty"] for event in fills)
    utilization = max((event["qty"] / event["volume"] for event in fills), default=0)
    return {"sessions": len(selected), "net": round(equity-1, 8),
            "market_net": round(compounded(benchmark), 8),
            "beta": round(covariance(seq, benchmark)/variance, 7) if variance else None,
            "annual_volatility": round(statistics.stdev(seq) * math.sqrt(252), 7) if len(seq) > 1 else None,
            "drawdown": round(max_drawdown, 8),
            "excess_vs_market": round(equity - 1 - compounded(benchmark), 8),
            "mean_idle_cash": round(statistics.mean(row["cash"]/row["equity"] for row in group), 7),
            "turnover": round(turnover / origin, 8), "fills": len(fills), "cost_ticks": modeled_cost,
            "max_fill_participation": round(utilization, 8),
            "brier": trace["brier"] if len(selected) == len(rows) else None}


def grouped_inference(primary, passive, origin, parameters):
    groups = defaultdict(list)
    for (key, x), (_, y) in zip(daily_rows(primary, origin), daily_rows(passive, origin), strict=True):
        quarter = (int(key[5:7])-1)//3 + 1
        groups[(key[:4], quarter)].append(math.log1p(x) - math.log1p(y))
    group_values = [sum(block) for block in groups.values()]
    observed = sum(group_values)
    rng = random.Random(parameters["seed"])
    draws = parameters["draws"]
    estimates = sorted(sum(rng.choices(group_values, k=len(group_values))) for _ in range(draws))
    null = [value - observed for value in estimates]
    p_value = (1 + sum(value >= observed for value in null)) / (1 + len(null))
    lower = estimates[int((1 - parameters["confidence"]) * draws)]
    return {"quarters": len(group_values), "paired_log_excess": round(observed, 9),
            "lower_95_log_excess": round(lower, 9), "one_sided_p": round(p_value, 8),
            "bonferroni_p_30": round(min(1, p_value * 30), 8)}


def campaign(market, spec, *, include_comparator=False):
    begin, windows = _periods(market, spec)
    market_id = spec["market_id"]
    require(market_id in market.master and market.master[market_id]["role"] == "market",
            "missing market benchmark identity")
    all_returns = equity_returns(market)
    require(all(i in all_returns[market_id] for i in range(begin + 1, windows[-1][1])),
            "market benchmark missing dated returns")
    steps = range(begin + LOOKBACK, windows[-1][1], HORIZON)
    frames = make_frames(market, all_returns, steps, market_id)
    samples = [training_data(frames, left, begin) for left, _ in windows]
    holdouts = windows[1:]
    origin = spec["initial_cash"]
    market_returns = all_returns[market_id]
    baseline_returns = [market_returns[i] for i in range(holdouts[0][0], holdouts[-1][1])]
    test_range = range(len(baseline_returns))
    models = {}
    for variant in spec["variants"]:
        for seed in spec["seeds"]:
            models[f"{variant['id']}-{seed}"] = [fit(rows, seed, variant) for rows in samples]
    control = [[models[f"m0-{seed}"][fold]["weights"] for seed in spec["seeds"]]
               for fold in range(len(windows))]
    books, result, regimes = {}, {}, {}
    passive_plan = None
    primary_plan, primary_book, primary_trace = run_policy(
        market, spec, holdouts, frames, control[1:], "learned", include_trace=True)
    books["learned"] = primary_book
    result["learned"] = evaluate(primary_book, baseline_returns, test_range, origin, primary_trace)
    for mode in MODES[1:]:
        plan, report, trace = run_policy(market, spec, holdouts, frames, control[1:], mode)
        result[mode] = evaluate(report, baseline_returns, test_range, origin, trace)
        if mode == "risk_passive":
            passive_plan = plan
            books[mode] = report
    trials = []
    for key, folds in models.items():
        weights = [[fold["weights"]] for fold in folds[1:]]
        _, book, details = run_policy(market, spec, holdouts, frames, weights, "learned")
        metrics = evaluate(book, baseline_returns, test_range, origin, details)
        trials.append({"id": key, "metrics": metrics, "confidence": grouped_inference(
            book, books["risk_passive"], origin, spec["statistics"])})
    validation_plan, validation_book, validation_trace = run_policy(
        market, spec, windows[:1], frames, control[:1], "learned")
    validation_returns = [market_returns[i] for i in range(*windows[0])]
    validation = evaluate(validation_book, validation_returns, range(len(validation_returns)),
                          origin, validation_trace)
    for name in sorted({regime(row["date"]) for row in primary_book["ledger"]}):
        indices = [i for i, row in enumerate(primary_book["ledger"]) if regime(row["date"]) == name]
        regimes[name] = {mode: evaluate(book, baseline_returns, indices, origin, primary_trace)
                         for mode, book in books.items()}
    window_rows = []
    for start, end in holdouts:
        positions = range(start - holdouts[0][0], end - holdouts[0][0])
        window_rows.append({"start": market.dates[start], "end": market.dates[end-1],
                            **{mode: evaluate(book, baseline_returns, positions, origin, primary_trace)
                               for mode, book in books.items()}})
    confidence = grouped_inference(primary_book, books["risk_passive"], origin, spec["statistics"])
    coverage = {"eligible_union": len({sid for rows in frames.values() for sid in rows}),
                "min_eligible_on_holdout_decision": min(len(rows) for i, rows in frames.items()
                                                        if i >= holdouts[0][0]),
                "delistings": sum(action["kind"] in {"delist", "merger"}
                                  for actions in market.actions.values() for action in actions),
                "start": market.dates[0], "end": market.dates[-1], "kind": market.data["kind"]}
    champion, passive = result["learned"], result["risk_passive"]
    beta_gap = (abs(champion["beta"] - passive["beta"])
                if champion["beta"] is not None and passive["beta"] is not None else None)
    vol_ratio = (champion["annual_volatility"] / passive["annual_volatility"]
                 if passive["annual_volatility"] else None)
    comparable = (beta_gap is not None and vol_ratio is not None
                  and beta_gap <= 0.10 and 0.75 <= vol_ratio <= 1.25)
    final = primary_book["ledger"][-1]
    unrealized = sum(item["value"] - item["basis"] for item in final["positions"])
    reconciled = final["realized"] + final["income"] + final["carry"] + unrealized
    require(reconciled == final["equity"] - origin, "profit components do not reconcile")
    measures_pass = comparable and champion["net"] > 0 and confidence["lower_95_log_excess"] > 0
    summary = {"schema": 1, "market_hash": market.hash, "spec_hash": digest(spec), "coverage": coverage,
               "modes": result, "validation": validation, "heldout": window_rows,
               "risk_match": {"absolute_beta_gap": round(beta_gap, 8) if beta_gap is not None else None,
                              "volatility_ratio": round(vol_ratio, 8) if vol_ratio is not None else None,
                              "max_beta_gap": 0.10, "volatility_ratio_range": [0.75, 1.25],
                              "comparable": comparable},
               "profit_reconciliation": {"realized_ticks": final["realized"], "income_ticks": final["income"],
                                         "carry_ticks": final["carry"], "unrealized_ticks": unrealized,
                                         "net_gain_ticks": reconciled, "included_cost_ticks": final["cost"]},
               "regimes": regimes, "primary_inference": confidence, "trials": trials,
               "models": models, "features": list(MODEL_FIELDS),
               "attempted_trials": len(models), "completed_trials": len(trials),
               "financial_status": "blocked" if coverage["kind"] == "synthetic" else "unverified",
               "diagnostic_criterion_passed": measures_pass, "rebalance": primary_trace,
               "reference_curves": {mode: [[row["date"], row["equity"]] for row in book["ledger"]]
                                    for mode, book in books.items() if mode != "learned"},
               "validation_order_hash": digest(validation_plan)}
    result = primary_plan, primary_book, summary
    if include_comparator:
        return (*result, {"plan": passive_plan, "book": books["risk_passive"]})
    return result
