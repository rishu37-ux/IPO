"""Technical indicators on plain lists. Values before warm-up are None."""

from __future__ import annotations

import math
from typing import Optional, Sequence

Num = Optional[float]


def sma(values: Sequence[float], n: int) -> list[Num]:
    out: list[Num] = [None] * len(values)
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(values: Sequence[float], n: int) -> list[Num]:
    out: list[Num] = [None] * len(values)
    if len(values) < n:
        return out
    k = 2 / (n + 1)
    prev = sum(values[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(closes: Sequence[float], n: int = 14) -> list[Num]:
    """Wilder's RSI."""
    out: list[Num] = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def true_range(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float]) -> list[float]:
    tr = []
    for i in range(len(closes)):
        if i == 0:
            tr.append(highs[0] - lows[0])
        else:
            pc = closes[i - 1]
            tr.append(max(highs[i] - lows[i], abs(highs[i] - pc), abs(lows[i] - pc)))
    return tr


def atr(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], n: int = 14) -> list[Num]:
    """Wilder's ATR."""
    tr = true_range(highs, lows, closes)
    out: list[Num] = [None] * len(tr)
    if len(tr) < n:
        return out
    prev = sum(tr[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(tr)):
        prev = (prev * (n - 1) + tr[i]) / n
        out[i] = prev
    return out


def macd(closes: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9):
    ef, es = ema(closes, fast), ema(closes, slow)
    line: list[Num] = [None if a is None or b is None else a - b for a, b in zip(ef, es)]
    start = next((i for i, v in enumerate(line) if v is not None), len(line))
    sig_part = ema([v for v in line[start:]], signal) if start < len(line) else []
    sig: list[Num] = [None] * start + sig_part
    hist: list[Num] = [None if a is None or b is None else a - b for a, b in zip(line, sig)]
    return line, sig, hist


def bollinger(closes: Sequence[float], n: int = 20, k: float = 2.0):
    mid = sma(closes, n)
    upper: list[Num] = [None] * len(closes)
    lower: list[Num] = [None] * len(closes)
    for i in range(n - 1, len(closes)):
        window = closes[i - n + 1 : i + 1]
        m = mid[i]
        sd = math.sqrt(sum((x - m) ** 2 for x in window) / n)
        upper[i], lower[i] = m + k * sd, m - k * sd
    return upper, mid, lower


def vwap(series) -> list[Num]:
    """Session VWAP that resets every trading day (uses typical price)."""
    out: list[Num] = []
    day = None
    pv = vol = 0.0
    for c in series.candles:
        d = series.day(c)
        if d != day:
            day, pv, vol = d, 0.0, 0.0
        tp = (c.h + c.l + c.c) / 3
        pv += tp * c.v
        vol += c.v
        out.append(pv / vol if vol else tp)
    return out


def supertrend(highs, lows, closes, n: int = 10, mult: float = 3.0):
    """Returns (line, direction) where direction is +1 (up) / -1 (down)."""
    a = atr(highs, lows, closes, n)
    line: list[Num] = [None] * len(closes)
    direction: list[Optional[int]] = [None] * len(closes)
    fu = fl = None
    for i in range(len(closes)):
        if a[i] is None:
            continue
        mid = (highs[i] + lows[i]) / 2
        bu, bl = mid + mult * a[i], mid - mult * a[i]
        if fu is None:
            fu, fl, d = bu, bl, 1 if closes[i] >= mid else -1
        else:
            fu = bu if bu < fu or closes[i - 1] > fu else fu
            fl = bl if bl > fl or closes[i - 1] < fl else fl
            d = direction[i - 1] or 1
            if d == 1 and closes[i] < fl:
                d = -1
            elif d == -1 and closes[i] > fu:
                d = 1
        direction[i] = d
        line[i] = fl if d == 1 else fu
    return line, direction


def returns(closes: Sequence[float]) -> list[float]:
    """Log returns."""
    return [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes)) if closes[i - 1] > 0 and closes[i] > 0]
