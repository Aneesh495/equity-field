"""Causal returns, contemporaneous sector residuals, and probabilistic ranking."""

import math
import random
import statistics
from collections import defaultdict
from fractions import Fraction

from .market import instant
from .storage import digest, require

HORIZON = 21
LOOKBACK = 63
MAX_RESEARCH_QUOTE_AGE = 120
MODEL_FIELDS = ("sector_mom21", "sector_mom63", "sector_reversal5", "relative_risk",
                "absolute_mom21", "earnings_revision")
SEEDS = (143, 419, 733)
VARIANTS = tuple({"id": f"m{i}", "penalty": p, "step": step, "epochs": epochs}
                 for i, (p, step, epochs) in enumerate((
                     (0.012, 0.032, 5), (0.020, 0.026, 5), (0.006, 0.032, 7),
                     (0.050, 0.025, 5), (0.005, 0.017, 7), (0.018, 0.055, 4),
                     (0.040, 0.042, 4), (0.009, 0.046, 6), (0.028, 0.021, 8),
                     (0.030, 0.040, 6))))


def compounded(returns):
    return math.prod(1 + value for value in returns) - 1


def clipped(num, threshold=3.0):
    if not math.isfinite(num) or not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("clipping requires a finite score and positive finite threshold")
    return max(-threshold, min(threshold, num))


def sigmoid(value):
    return 1 / (1 + math.exp(-clipped(value, 38)))


def covariance(x, y):
    return statistics.covariance(x, y) if len(x) > 1 else 0.0


def equity_returns(market):
    """Close-to-close raw returns, with separately reconciled distribution legs."""
    returns = defaultdict(dict)
    actions_by_date = defaultdict(dict)
    for key, actions in market.actions.items():
        for event in actions:
            actions_by_date[event["sid"]].setdefault(key, []).append(event)
    for sid, hist in market.histories.items():
        begin = market.index[min(hist)]
        end = market.index[max(hist)]
        if market.master[sid]["delisted"] in market.index:
            end = max(end, market.index[market.master[sid]["delisted"]])
        last = 0
        for index in range(begin, end + 1):
            key = market.dates[index]
            bar = hist.get(key)
            events = actions_by_date[sid].get(key, [])
            ratio, extras, terminal = Fraction(1), Fraction(), False
            for event in events:
                require(instant(event["known"]) <= market.sessions[key][1], "future information in action returns")
                kind = event["kind"]
                if kind == "split":
                    ratio *= Fraction(event["num"], event["den"])
                if kind in {"dividend", "merger", "delist"}:
                    extras += ratio * event["cash"]
                if kind in {"spinoff", "merger"} and event.get("child"):
                    extras += ratio * Fraction(event["num"] * event["child_mark"], event["den"])
                terminal |= kind in {"merger", "delist"}
            if terminal:
                if last:
                    returns[sid][index] = float(extras / last - 1)
                break
            if bar is None or bar[7] or bar[8] > MAX_RESEARCH_QUOTE_AGE:
                if last:
                    # Carry an economic mark, but a research return needs an
                    # observation or an explicitly declared whole-session halt.
                    resulting = max(1, (last - extras) / ratio)
                    if bar is not None and bar[7]:
                        returns[sid][index] = float((resulting * ratio + extras) / last - 1)
                    last = resulting
                continue
            close = bar[3]
            if last:
                returns[sid][index] = float((close * ratio + extras) / last - 1)
            last = close
    return returns


def make_frames(market, returns, indices, market_sid, horizon=HORIZON):
    frames = {}
    market_rows = returns[market_sid]
    for index in indices:
        key = market.dates[index]
        timestamp = market.sessions[key][1]
        trailing = list(range(index - LOOKBACK + 1, index + 1))
        require(all(t in market_rows for t in trailing), "market benchmark missing dated returns")
        benchmarks = [market_rows[t] for t in trailing]
        variance = max(1e-9, statistics.variance(benchmarks))
        dated = market.bars[key]
        records, groups = {}, defaultdict(list)
        end = index + horizon
        full_benchmark = all(t in market_rows for t in range(index + 1, end + 1))
        benchmark_return = compounded(market_rows[t] for t in range(index + 1, end + 1)) if full_benchmark else None
        for sid, item in market.master.items():
            if (item["role"] != "equity" or sid not in dated or dated[sid][7]
                    or dated[sid][8] > MAX_RESEARCH_QUOTE_AGE):
                continue
            history = returns[sid]
            if not all(t in history for t in trailing):
                continue
            r = [history[t] for t in trailing]
            moms = [compounded(r[-21:]), compounded(r), -compounded(r[-5:]), -statistics.stdev(r)]
            data = market.facts(sid, "earnings", timestamp)
            earnings = [data[k] for k in sorted(data)[-2:]]
            revision = (earnings[-1] - earnings[0]) / max(1, abs(earnings[0])) if len(earnings) == 2 else 0
            sector = item["sector"]
            # Only a known terminal event earns a flat cash return after the last mark.
            terminal = market.index.get(item["delisted"], end)
            required = range(index + 1, min(end, terminal) + 1)
            label = None
            if benchmark_return is not None and all(t in history for t in required):
                label = int(compounded(history[t] for t in required) > benchmark_return)
            records[sid] = {"sector": sector, "base": moms, "revision": revision,
                            "volatility": -moms[-1], "beta": covariance(r, benchmarks) / variance,
                            "label": label, "label_end": min(end, len(market.dates) - 1),
                            "raw_mom": moms[0], "raw_close": dated[sid][3],
                            "volume": dated[sid][4]}
            groups[sector].append(moms)
        for row in records.values():
            group = groups[row["sector"]]
            residuals = [clipped((value - statistics.mean(values)) /
                                 max(0.004, statistics.pstdev(values)))
                         for value, values in zip(row.pop("base"), zip(*group, strict=True), strict=True)]
            row["x"] = [round(feature, 10) for feature in
                        (*residuals, clipped(row["raw_mom"] / 0.10), clipped(row["revision"]))]
        frames[index] = records
    return frames


def training_data(frames, start, from_index):
    result = []
    for index, frame in frames.items():
        if from_index <= index < start:
            for sid, row in sorted(frame.items()):
                if row["label"] is not None and row["label_end"] < start:
                    result.append((index, sid, row["x"], row["label"], row["label_end"]))
    require(len(result) >= 20, "insufficient pre-boundary training samples")
    return result


def fit(samples, seed, variant):
    rng = random.Random(seed)
    weights = [rng.uniform(-0.03, 0.03) for _ in range(len(MODEL_FIELDS) + 1)]
    original = weights.copy()
    trace = []
    for epoch in range(variant["epochs"]):
        order = list(range(len(samples)))
        rng.shuffle(order)
        loss = 0.0
        step = variant["step"] / math.sqrt(epoch + 1)
        for index in order:
            _, _, features, target, _ = samples[index]
            x = (1.0, *features)
            prediction = round(sigmoid(sum(w * f for w, f in zip(weights, x, strict=True))), 13)
            loss -= math.log(max(1e-12, prediction if target else 1-prediction))
            for j, value in enumerate(x):
                penalty = variant["penalty"] * weights[j] if j else 0
                weights[j] -= step * ((prediction - target) * value + penalty)
        # Commit each model checkpoint at the same precision as its input features.
        # Full optimizer arithmetic is retained within each epoch.
        weights = [round(value, 10) for value in weights]
        trace.append({"epoch": epoch + 1, "updates": len(order), "mean_log_loss": round(loss/len(order), 10),
                      "weight_hash": digest(weights)})
    return {"weights": weights, "initial_weights": original, "trace": trace,
            "training_hash": digest(samples), "last_label_index": max(row[-1] for row in samples)}


def predict(weights, features):
    return sigmoid(weights[0] + sum(w * f for w, f in zip(weights[1:], features, strict=True)))
