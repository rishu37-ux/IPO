"""Chart scanner: detect setups on each symbol and rank them."""

from __future__ import annotations

from . import indicators as ind
from . import levels as lv

# weight of each signal; positive = bullish, negative = bearish
WEIGHTS = {
    "uptrend": 2,
    "downtrend": -2,
    "breakout_20": 3,
    "breakdown_20": -3,
    "ema_bull_cross": 2,
    "ema_bear_cross": -2,
    "rsi_oversold_bounce": 1.5,
    "rsi_overbought_fade": -1.5,
    "supertrend_buy": 2,
    "supertrend_sell": -2,
    "macd_bull": 1,
    "macd_bear": -1,
    "above_vwap": 0.5,
    "below_vwap": -0.5,
    "gap_up": 1,
    "gap_down": -1,
}

NEUTRAL = {"volume_spike", "nr7_squeeze", "inside_bar", "near_support", "near_resistance"}

LABELS_HI = {
    "uptrend": "Uptrend (price > EMA20 > EMA50)",
    "downtrend": "Downtrend (price < EMA20 < EMA50)",
    "breakout_20": "20-bar high breakout",
    "breakdown_20": "20-bar low breakdown",
    "ema_bull_cross": "EMA 9 crossed above EMA 21",
    "ema_bear_cross": "EMA 9 crossed below EMA 21",
    "rsi_oversold_bounce": "RSI oversold से वापसी",
    "rsi_overbought_fade": "RSI overbought से गिरावट",
    "supertrend_buy": "Supertrend BUY flip",
    "supertrend_sell": "Supertrend SELL flip",
    "macd_bull": "MACD bullish cross",
    "macd_bear": "MACD bearish cross",
    "above_vwap": "VWAP के ऊपर",
    "below_vwap": "VWAP के नीचे",
    "gap_up": "Gap up",
    "gap_down": "Gap down",
    "volume_spike": "Volume spike (>1.8× avg)",
    "nr7_squeeze": "NR7 squeeze (breakout ready)",
    "inside_bar": "Inside bar",
    "near_support": "Support के पास",
    "near_resistance": "Resistance के पास",
}


def _crossed(a, b, lookback: int = 3, up: bool = True) -> bool:
    n = len(a)
    for i in range(max(1, n - lookback), n):
        if None in (a[i], b[i], a[i - 1], b[i - 1]):
            continue
        if up and a[i - 1] <= b[i - 1] and a[i] > b[i]:
            return True
        if not up and a[i - 1] >= b[i - 1] and a[i] < b[i]:
            return True
    return False


def analyze(series) -> dict:
    c, h, l, v = series.closes, series.highs, series.lows, series.volumes
    if len(c) < 30:
        return {"symbol": series.symbol, "error": "need at least 30 bars"}
    last = c[-1]
    e9, e21, e20, e50 = ind.ema(c, 9), ind.ema(c, 21), ind.ema(c, 20), ind.ema(c, 50)
    r = ind.rsi(c, 14)
    a = ind.atr(h, l, c, 14)
    _, st_dir = ind.supertrend(h, l, c)
    m_line, m_sig, _ = ind.macd(c)
    signals: list[str] = []

    if e50[-1] is not None:
        if last > e20[-1] > e50[-1]:
            signals.append("uptrend")
        elif last < e20[-1] < e50[-1]:
            signals.append("downtrend")
    if last > max(h[-21:-1]):
        signals.append("breakout_20")
    elif last < min(l[-21:-1]):
        signals.append("breakdown_20")
    if _crossed(e9, e21, 3, True):
        signals.append("ema_bull_cross")
    elif _crossed(e9, e21, 3, False):
        signals.append("ema_bear_cross")
    if r[-2] is not None and r[-1] is not None:
        recent = [x for x in r[-6:-1] if x is not None]
        if recent and min(recent) < 30 and r[-1] > 30 and r[-1] > r[-2]:
            signals.append("rsi_oversold_bounce")
        if recent and max(recent) > 70 and r[-1] < 70 and r[-1] < r[-2]:
            signals.append("rsi_overbought_fade")
    if st_dir[-1] is not None and st_dir[-3] is not None and st_dir[-1] != st_dir[-3]:
        signals.append("supertrend_buy" if st_dir[-1] == 1 else "supertrend_sell")
    if _crossed(m_line, m_sig, 2, True):
        signals.append("macd_bull")
    elif _crossed(m_line, m_sig, 2, False):
        signals.append("macd_bear")
    if series.interval not in ("1d", "1wk"):
        vw = ind.vwap(series)[-1]
        if vw:
            signals.append("above_vwap" if last > vw else "below_vwap")
    else:
        prev_close, today_open = c[-2], series.last.o
        if a[-2] and today_open - prev_close > 0.5 * a[-2]:
            signals.append("gap_up")
        elif a[-2] and prev_close - today_open > 0.5 * a[-2]:
            signals.append("gap_down")
    avg_vol = sum(v[-21:-1]) / 20 if len(v) > 21 else 0
    if avg_vol and v[-1] > 1.8 * avg_vol:
        signals.append("volume_spike")
    ranges = [hh - ll for hh, ll in zip(h[-7:], l[-7:])]
    if ranges[-1] == min(ranges):
        signals.append("nr7_squeeze")
    if h[-1] <= h[-2] and l[-1] >= l[-2]:
        signals.append("inside_bar")
    levels = lv.swing_levels(series)
    sup, res = lv.nearest(levels, last, "support"), lv.nearest(levels, last, "resistance")
    if a[-1]:
        if sup and last - sup["price"] < 0.6 * a[-1]:
            signals.append("near_support")
        if res and res["price"] - last < 0.6 * a[-1]:
            signals.append("near_resistance")

    score = sum(WEIGHTS.get(s, 0) for s in signals)
    if "volume_spike" in signals and score:
        score *= 1.25  # volume confirms whichever way price is moving
    bias = "long" if score >= 2 else "short" if score <= -2 else "neutral"
    return {
        "symbol": series.symbol,
        "last": last,
        "change_pct": (last / c[-2] - 1) * 100,
        "rsi": r[-1],
        "atr": a[-1],
        "atr_pct": (a[-1] / last * 100) if a[-1] else None,
        "signals": signals,
        "score": round(score, 2),
        "bias": bias,
        "support": sup["price"] if sup else None,
        "resistance": res["price"] if res else None,
        "demo": series.is_demo,
    }


def scan(series_list) -> list[dict]:
    rows = [analyze(s) for s in series_list]
    return sorted(rows, key=lambda x: -abs(x.get("score", 0)))
