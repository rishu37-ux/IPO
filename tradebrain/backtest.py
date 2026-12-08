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


def run(series, strategy: str = "ema_cross", stop_atr: float = 1.5, target_r: float = 2.0, max_bars: int = 50,
        allow_short: bool = True) -> dict:
    o = [x.o for x in series.candles]
    c, h, l = series.closes, series.highs, series.lows
    a = ind.atr(h, l, c, 14)
    sig = _signals(strategy, c, h, l)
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
        "symbol": series.symbol,
        "strategy": strategy,
        "bars": n,
        "trades": len(trades),
        "win_rate": round(len(wins) / len(rs) * 100, 1) if rs else 0,
        "total_r": round(sum(rs), 2),
        "expectancy_r": round(sum(rs) / len(rs), 3) if rs else 0,
        "profit_factor": round(sum(wins) / abs(sum(losses)), 2) if losses and sum(losses) else None,
        "max_drawdown_r": round(dd, 2),
        "equity_curve_r": curve,
        "last_trades": trades[-5:],
        "params": {"stop_atr": stop_atr, "target_r": target_r, "max_bars": max_bars},
        "demo": series.is_demo,
    }


def compare(series, **kw) -> list[dict]:
    return sorted((run(series, s, **kw) for s in STRATEGIES), key=lambda x: -x["expectancy_r"])
