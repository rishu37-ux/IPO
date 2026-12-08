"""Time Machine: replay the future thousands of times to estimate trade odds.

Block-bootstraps the instrument's own historical returns (keeps volatility clustering)
and checks, for each simulated path, whether the target or the stop is hit first.
Odds come from the past behaviour of this instrument; they are not a forecast.
"""

from __future__ import annotations

import math
import random

from . import indicators as ind


def simulate(
    closes,
    entry: float,
    stop: float,
    target: float,
    horizon: int = 60,
    runs: int = 10000,
    block: int = 5,
    seed: int = 7,
    drift: str = "none",
    keep_paths: int = 40,
) -> dict:
    """drift: 'none' removes the historical average return (neutral), 'hist' keeps it."""
    rets = ind.returns(closes)
    if len(rets) < max(20, block * 2):
        raise ValueError("need at least 20 returns of history")
    if drift == "none":
        mu = sum(rets) / len(rets)
        rets = [r - mu for r in rets]
    long = target > entry
    if (long and not stop < entry) or (not long and not stop > entry):
        raise ValueError("stop must be on the other side of entry from target")

    rng = random.Random(seed)
    n = len(rets)
    hit_t = hit_s = 0
    bars_t: list[int] = []
    bars_s: list[int] = []
    final_r: list[float] = []
    risk = abs(entry - stop)
    fan_cols: list[list[float]] = [[] for _ in range(horizon)]
    paths: list[list[float]] = []
    log_entry = math.log(entry)

    # Every replay runs the full horizon so the fan shows where price could wander;
    # the trade outcome is whichever of target/stop the path touches first.
    for run in range(runs):
        lp = log_entry
        outcome = None
        path = [entry] if run < keep_paths else None
        step = 0
        while step < horizon:
            start = rng.randrange(0, n - block + 1)
            for r in rets[start : start + block]:
                if step >= horizon:
                    break
                lp += r
                p = math.exp(lp)
                fan_cols[step].append(p)
                if path is not None:
                    path.append(p)
                step += 1
                if outcome is None:
                    if (long and p >= target) or (not long and p <= target):
                        outcome = ("T", step)
                    elif (long and p <= stop) or (not long and p >= stop):
                        outcome = ("S", step)
        if path is not None:
            paths.append({"prices": path, "outcome": outcome[0] if outcome else None, "bars": outcome[1] if outcome else None})
        if outcome and outcome[0] == "T":
            hit_t += 1
            bars_t.append(outcome[1])
            final_r.append(abs(target - entry) / risk)
        elif outcome:
            hit_s += 1
            bars_s.append(outcome[1])
            final_r.append(-1.0)
        else:
            last_p = math.exp(lp)
            move = (last_p - entry) if long else (entry - last_p)
            final_r.append(move / risk)

    def pctl(sorted_vals, q):
        if not sorted_vals:
            return None
        k = (len(sorted_vals) - 1) * q
        f = math.floor(k)
        c = min(f + 1, len(sorted_vals) - 1)
        return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)

    fan = []
    for col in fan_cols:
        col.sort()
        fan.append({q: pctl(col, q) for q in (0.05, 0.25, 0.5, 0.75, 0.95)})

    rr = abs(target - entry) / risk
    p_t, p_s = hit_t / runs, hit_s / runs
    breakeven_wr = 1 / (1 + rr)
    return {
        "runs": runs,
        "horizon": horizon,
        "reward_risk": rr,
        "p_target": p_t,
        "p_stop": p_s,
        "p_neither": 1 - p_t - p_s,
        "expected_r": sum(final_r) / runs,
        "breakeven_win_rate": breakeven_wr,
        "edge": p_t / max(p_t + p_s, 1e-9) - breakeven_wr,
        "median_bars_to_target": pctl(sorted(bars_t), 0.5),
        "median_bars_to_stop": pctl(sorted(bars_s), 0.5),
        "fan": fan,
        "paths": paths,
        "drift": drift,
    }


def verdict(sim: dict) -> str:
    er = sim["expected_r"]
    if er >= 0.25 and sim["p_target"] >= sim["breakeven_win_rate"]:
        return "FAVOURABLE"
    if er >= 0:
        return "MARGINAL"
    return "UNFAVOURABLE"
