"""Simple bar-by-bar backtester with ATR stops/targets. Entries fill at the next bar's open."""

from __future__ import annotations

from . import indicators as ind

STRATEGIES = ("ema_cross", "breakout", "rsi_reversion", "supertrend")


def _signals(name: str, c, h, l):
    n = len(c)
    sig = [0] * n
    if name == "ema_cross":
        f, s = ind.ema(c, 9), ind.ema(c, 21)
        for i in range(1, n):
            if None in (f[i], s[i], f[i - 1], s[i - 1]):
                continue
            if f[i - 1] <= s[i - 1] and f[i] > s[i]:
                sig[i] = 1
            elif f[i - 1] >= s[i - 1] and f[i] < s[i]:
                sig[i] = -1
    elif name == "breakout":
        for i in range(21, n):
            if c[i] > max(h[i - 20 : i]):
                sig[i] = 1
            elif c[i] < min(l[i - 20 : i]):
                sig[i] = -1
    elif name == "rsi_reversion":
        r = ind.rsi(c, 14)
        for i in range(1, n):
            if r[i] is None or r[i - 1] is None:
                continue
            if r[i - 1] < 30 <= r[i]:
                sig[i] = 1
            elif r[i - 1] > 70 >= r[i]:
                sig[i] = -1
    elif name == "supertrend":
        _, d = ind.supertrend(h, l, c)
        for i in range(1, n):
            if d[i] is not None and d[i - 1] is not None and d[i] != d[i - 1]:
                sig[i] = d[i]
    else:
        raise ValueError(f"unknown strategy {name}; choose from {STRATEGIES}")
    return sig


def _trades(series, strategy, stop_atr, target_r, max_bars, allow_short=True, a=None, sig=None) -> list[dict]:
    o = [x.o for x in series.candles]
    c, h, l = series.closes, series.highs, series.lows
    a = a if a is not None else ind.atr(h, l, c, 14)
    sig = sig if sig is not None else _signals(strategy, c, h, l)
    trades = []
    i = 0
    n = len(c)
    while i < n - 1:
        s = sig[i]
        if s == 0 or a[i] is None or (s == -1 and not allow_short):
            i += 1
            continue
        entry = o[i + 1]
        risk = stop_atr * a[i]
        if risk <= 0:
            i += 1
            continue
        stop = entry - s * risk
        target = entry + s * target_r * risk
        exit_px, reason, j = None, "time", i + 1
        for j in range(i + 1, min(n, i + 1 + max_bars)):
            # Conservative: if both are inside one bar, assume the stop hit first.
            if (s == 1 and l[j] <= stop) or (s == -1 and h[j] >= stop):
                exit_px, reason = stop, "stop"
                break
            if (s == 1 and h[j] >= target) or (s == -1 and l[j] <= target):
                exit_px, reason = target, "target"
                break
        if exit_px is None:
            exit_px = c[j]
        r_mult = (exit_px - entry) * s / risk
        trades.append({"entry_i": i + 1, "exit_i": j, "side": "long" if s == 1 else "short", "entry": entry, "exit": exit_px,
                       "r": round(r_mult, 3), "reason": reason, "date": series.stamp(series.candles[i + 1])})
        i = j + 1
    return trades


def stats(trades: list[dict]) -> dict:
    rs = [t["r"] for t in trades]
    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r <= 0]
    eq = peak = dd = 0.0
    curve = []
    for r in rs:
        eq += r
        peak = max(peak, eq)
        dd = min(dd, eq - peak)
        curve.append(round(eq, 3))
    return {
        "trades": len(trades),
        "win_rate": round(len(wins) / len(rs) * 100, 1) if rs else 0,
        "total_r": round(sum(rs), 2),
        "expectancy_r": round(sum(rs) / len(rs), 3) if rs else 0,
        "profit_factor": round(sum(wins) / abs(sum(losses)), 2) if losses and sum(losses) else None,
        "max_drawdown_r": round(dd, 2),
        "equity_curve_r": curve,
    }


def run(series, strategy: str = "ema_cross", stop_atr: float = 1.5, target_r: float = 2.0, max_bars: int = 50,
        allow_short: bool = True) -> dict:
    trades = _trades(series, strategy, stop_atr, target_r, max_bars, allow_short)
    return {
        "symbol": series.symbol,
        "strategy": strategy,
        "bars": len(series.candles),
        **stats(trades),
        "last_trades": trades[-5:],
        "params": {"stop_atr": stop_atr, "target_r": target_r, "max_bars": max_bars},
        "demo": series.is_demo,
    }


def compare(series, **kw) -> list[dict]:
    return sorted((run(series, s, **kw) for s in STRATEGIES), key=lambda x: -x["expectancy_r"])


# ---------------------------------------------------------------- optimizer
GRID = {"stop_atr": (1.0, 1.5, 2.0, 2.5), "target_r": (1.0, 1.5, 2.0, 3.0), "max_bars": (10, 20, 50)}
DEFAULT_PARAMS = {"stop_atr": 1.5, "target_r": 2.0, "max_bars": 50}


def _score(st: dict, min_trades: int) -> float:
    """Rank in-sample results: expectancy, shrunk towards 0 for small samples, minus a drawdown penalty."""
    n = st["trades"]
    if n < min_trades:
        return float("-inf")
    shrink = n / (n + 10)  # fewer trades → less trust in the average
    return st["expectancy_r"] * shrink + 0.02 * st["max_drawdown_r"] / max(n, 1)


def _verdict(is_exp: float, oos: dict, min_trades: int, grid_pct: int | None = None) -> str:
    """ROBUST, FRAGILE, UNPROVEN, OVERFIT, NO EDGE or TOO FEW TRADES, judged mainly on out-of-sample results."""
    if oos["trades"] < max(3, min_trades // 2):
        return "TOO FEW TRADES"
    if oos["expectancy_r"] <= 0:
        return "NO EDGE" if is_exp <= 0 else "OVERFIT"  # OVERFIT: worked in-sample, failed on unseen data
    if is_exp <= 0:
        return "UNPROVEN"  # OOS profit without an in-sample edge looks like luck
    if oos["expectancy_r"] < 0.5 * is_exp or (grid_pct is not None and grid_pct < 30):
        return "FRAGILE"
    return "ROBUST"


def optimize(series, strategies=STRATEGIES, grid: dict | None = None, folds: int = 3, train_frac: float = 0.5,
             min_trades: int = 10, allow_short: bool = True) -> list[dict]:
    """Anchored walk-forward grid search.

    The bars after the first `train_frac` are cut into `folds` test windows. For each window the best
    parameters are chosen ONLY on the bars before it (in-sample) and then traded on the window
    (out-of-sample). The OOS trades of all windows are stitched together, so the reported numbers never
    use parameters that saw the future. Also reports how much of the grid is profitable (stability) and
    the OOS result of the plain default parameters for comparison.
    """
    grid = grid or GRID
    combos = [dict(stop_atr=sa, target_r=tr, max_bars=mb)
              for sa in grid["stop_atr"] for tr in grid["target_r"] for mb in grid["max_bars"]]
    c, h, l = series.closes, series.highs, series.lows
    n = len(c)
    a = ind.atr(h, l, c, 14)
    start = int(n * train_frac)
    if folds < 1 or n - start < folds * 5:
        raise ValueError("not enough bars for walk-forward; use more history or fewer folds")
    edges = [start + round((n - start) * k / folds) for k in range(folds + 1)]
    out = []
    for name in strategies:
        sig = _signals(name, c, h, l)
        runs = [(p, _trades(series, name, p["stop_atr"], p["target_r"], p["max_bars"], allow_short, a, sig)) for p in combos]
        default_tr = _trades(series, name, allow_short=allow_short, a=a, sig=sig, **DEFAULT_PARAMS)
        oos_trades, default_oos, fold_rows, is_exps = [], [], [], []
        for f in range(folds):
            lo, hi = edges[f], edges[f + 1]
            best, best_score, best_is = None, float("-inf"), None
            for p, tr in runs:
                st = stats([t for t in tr if t["exit_i"] < lo])
                sc = _score(st, min_trades)
                if sc > best_score:
                    best, best_score, best_is = p, sc, st
            fallback = best is None
            if fallback:  # nothing met min_trades in-sample: fall back to defaults
                best = DEFAULT_PARAMS
                best_is = stats([t for t in default_tr if t["exit_i"] < lo])
            tr = next((t for p, t in runs if p == best), default_tr)
            seg = [t for t in tr if lo <= t["entry_i"] < hi]
            oos_trades += seg
            default_oos += [t for t in default_tr if lo <= t["entry_i"] < hi]
            is_exps.append(best_is["expectancy_r"])
            seg_st = stats(seg)
            fold_rows.append({"fold": f + 1, "test_from": series.stamp(series.candles[lo]),
                              "test_to": series.stamp(series.candles[hi - 1]), "params": best, "fallback": fallback,
                              "is_trades": best_is["trades"], "is_expectancy_r": best_is["expectancy_r"],
                              "oos_trades": seg_st["trades"], "oos_expectancy_r": seg_st["expectancy_r"]})
        # Full-history in-sample view (what a naive optimizer would show) + grid stability.
        full = []
        for p, tr in runs:
            st = stats(tr)
            if st["trades"] >= min_trades:
                full.append((p, st))
        profitable = sum(1 for _, st in full if st["expectancy_r"] > 0)
        grid_pct = round(profitable / len(full) * 100) if full else None
        naive = max(full, key=lambda x: _score(x[1], min_trades)) if full else None
        oos = stats(oos_trades)
        is_avg = round(sum(is_exps) / len(is_exps), 3) if is_exps else 0
        last_params = fold_rows[-1]["params"]
        same = all(r["params"] == last_params for r in fold_rows)
        out.append({
            "symbol": series.symbol, "strategy": name, "bars": n, "folds": fold_rows,
            "recommended": last_params, "params_stable": same,
            "in_sample_expectancy_r": is_avg,
            "oos": {k: v for k, v in oos.items() if k != "equity_curve_r"}, "oos_equity_curve_r": oos["equity_curve_r"],
            "default_oos": {k: v for k, v in stats(default_oos).items() if k != "equity_curve_r"},
            "naive_best": {"params": naive[0], "expectancy_r": naive[1]["expectancy_r"], "trades": naive[1]["trades"]} if naive else None,
            "grid_profitable_pct": grid_pct,
            "grid_size": len(combos),
            "verdict": _verdict(is_avg, oos, min_trades, grid_pct),
            "demo": series.is_demo,
        })
    order = {"ROBUST": 0, "FRAGILE": 1, "UNPROVEN": 2, "TOO FEW TRADES": 3, "OVERFIT": 4, "NO EDGE": 5}
    return sorted(out, key=lambda r: (order[r["verdict"]], -r["oos"]["expectancy_r"]))
