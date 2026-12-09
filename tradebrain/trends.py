"""Market trends: trend state, regime, relative strength (RRG quadrants), breadth and sector rotation."""

from __future__ import annotations

import math

from . import indicators as ind

SECTORS_IN = {
    "Bank": "^NSEBANK",
    "IT": "^CNXIT",
    "Auto": "^CNXAUTO",
    "Pharma": "^CNXPHARMA",
    "FMCG": "^CNXFMCG",
    "Metal": "^CNXMETAL",
    "Realty": "^CNXREALTY",
    "Energy": "^CNXENERGY",
    "PSU Bank": "^CNXPSUBANK",
    "Media": "^CNXMEDIA",
    "Infra": "^CNXINFRA",
    "Fin Service": "NIFTY_FIN_SERVICE.NS",
}
SECTORS_US = {
    "Tech": "XLK", "Financials": "XLF", "Energy": "XLE", "Health": "XLV", "Discretionary": "XLY", "Staples": "XLP",
    "Industrials": "XLI", "Materials": "XLB", "Utilities": "XLU", "Real Estate": "XLRE", "Comm": "XLC",
}
BENCHMARK = {"IN": "^NSEI", "US": "^GSPC"}


def _ret(closes, bars: int):
    if len(closes) <= bars or closes[-bars - 1] <= 0:
        return None
    return (closes[-1] / closes[-bars - 1] - 1) * 100


def _slope_pct(values, bars: int = 10):
    v = [x for x in values[-bars - 1 :] if x is not None]
    if len(v) < 2 or not v[0]:
        return None
    return (v[-1] / v[0] - 1) * 100


def _structure(highs, lows, k: int = 3, last: int = 4) -> str:
    """Higher highs + higher lows → 'HH-HL', lower highs + lower lows → 'LH-LL', else 'mixed'."""
    sh = [highs[i] for i in range(k, len(highs) - k) if highs[i] == max(highs[i - k : i + k + 1])][-last:]
    sl = [lows[i] for i in range(k, len(lows) - k) if lows[i] == min(lows[i - k : i + k + 1])][-last:]
    if len(sh) < 2 or len(sl) < 2:
        return "mixed"
    hh = all(b > a for a, b in zip(sh, sh[1:]))
    hl = all(b > a for a, b in zip(sl, sl[1:]))
    lh = all(b < a for a, b in zip(sh, sh[1:]))
    ll = all(b < a for a, b in zip(sl, sl[1:]))
    if hh and hl:
        return "HH-HL"
    if lh and ll:
        return "LH-LL"
    return "mixed"


def trend_state(series) -> dict:
    """Multi-factor trend read for one instrument (works best on daily data)."""
    c, h, l = series.closes, series.highs, series.lows
    if len(c) < 60:
        return {"symbol": series.symbol, "error": "need at least 60 bars"}
    last = c[-1]
    e20, e50, e200 = ind.ema(c, 20)[-1], ind.ema(c, 50)[-1], (ind.ema(c, 200)[-1] if len(c) >= 200 else None)
    adx, pdi, mdi = ind.adx(h, l, c)
    a = ind.atr(h, l, c, 14)
    atr_pct = [x / p * 100 for x, p in zip(a, c) if x is not None and p]
    atr_rank = sum(1 for x in atr_pct if x <= atr_pct[-1]) / len(atr_pct) * 100 if atr_pct else None
    window = c[-252:]
    hi52, lo52 = max(h[-252:]), min(l[-252:])
    score = 0
    reasons = []
    if last > e20:
        score += 1
    else:
        score -= 1
    if last > e50:
        score += 1
    else:
        score -= 1
    if e200 is not None:
        score += 1 if last > e200 else -1
        reasons.append(f"Price {'above' if last > e200 else 'below'} EMA200")
    if e20 > e50:
        score += 1
    else:
        score -= 1
    slope = _slope_pct(ind.ema(c, 50), 10)
    if slope is not None:
        score += 1 if slope > 0.5 else -1 if slope < -0.5 else 0
    st = _structure(h, l)
    score += {"HH-HL": 1, "LH-LL": -1}.get(st, 0)
    reasons.append(f"Structure {st}")
    adx_now = adx[-1]
    trending = adx_now is not None and adx_now >= 25
    if adx_now is not None:
        reasons.append(f"ADX {adx_now:.0f} ({'trending' if trending else 'weak/range'})")

    if score >= 4:
        label = "STRONG UPTREND"
    elif score >= 2:
        label = "UPTREND"
    elif score <= -4:
        label = "STRONG DOWNTREND"
    elif score <= -2:
        label = "DOWNTREND"
    else:
        label = "SIDEWAYS"
    regime = ("trending" if trending else "range-bound") + (
        ", high volatility" if atr_rank and atr_rank >= 80 else ", low volatility" if atr_rank is not None and atr_rank <= 20 else "")
    return {
        "symbol": series.symbol,
        "last": last,
        "trend": label,
        "score": score,
        "regime": regime,
        "adx": adx_now,
        "plus_di": pdi[-1],
        "minus_di": mdi[-1],
        "ema20": e20,
        "ema50": e50,
        "ema200": e200,
        "ema50_slope_pct": slope,
        "structure": st,
        "ret_1w": _ret(c, 5),
        "ret_1m": _ret(c, 21),
        "ret_3m": _ret(c, 63),
        "ret_6m": _ret(c, 126),
        "from_52w_high_pct": (last / hi52 - 1) * 100,
        "from_52w_low_pct": (last / lo52 - 1) * 100,
        "atr_pct": atr_pct[-1] if atr_pct else None,
        "volatility_rank": atr_rank,
        "bars": len(window),
        "reasons": reasons,
        "demo": series.is_demo,
    }


def _align(a, b):
    """Align two series on shared timestamps (falls back to tail alignment)."""
    bm = {x.t: x.c for x in b.candles}
    pairs = [(x.c, bm[x.t]) for x in a.candles if x.t in bm]
    if len(pairs) < 30:
        n = min(len(a.candles), len(b.candles))
        pairs = list(zip(a.closes[-n:], b.closes[-n:]))
    return [p for p, _ in pairs], [q for _, q in pairs]


def relative_strength(series, benchmark, lookback: int = 63, momentum: int = 10) -> dict:
    """RRG-style read: RS-ratio (strength vs benchmark) and RS-momentum (is it improving?)."""
    s, b = _align(series, benchmark)
    if len(s) < lookback + momentum + 1:
        return {"symbol": series.symbol, "error": "not enough overlapping history"}
    raw = [x / y for x, y in zip(s, b) if y]
    sm = ind.ema(raw, 5)  # smooth the ratio so the rotation tail isn't day-to-day noise
    rs = [v for v in sm if v is not None]
    if len(rs) < lookback + momentum + 1:
        return {"symbol": series.symbol, "error": "not enough overlapping history"}

    def point(end: int):
        """(RS-ratio, RS-momentum) as of index `end` (negative, -1 = latest)."""
        upto = len(rs) + end + 1
        cur = rs[:upto]
        ratio_ = cur[-1] / (sum(cur[-lookback:]) / lookback) * 100
        old = cur[:-momentum]
        prev_ = old[-1] / (sum(old[-lookback:]) / lookback) * 100
        return ratio_, 100 + (ratio_ - prev_)

    ratio, mom = point(-1)
    tail = []
    for k in range(4, 0, -1):  # weekly-ish trail showing the rotation direction
        end = -1 - 5 * k
        if len(rs) + end + 1 >= lookback + momentum + 1:
            r_, m_ = point(end)
            tail.append([round(r_, 2), round(m_, 2)])
    if ratio >= 100 and mom >= 100:
        quadrant = "Leading"
    elif ratio >= 100:
        quadrant = "Weakening"
    elif mom >= 100:
        quadrant = "Improving"
    else:
        quadrant = "Lagging"
    rel_1m = None
    if len(s) > 21:
        rel_1m = ((s[-1] / s[-22]) / (b[-1] / b[-22]) - 1) * 100
    return {"symbol": series.symbol, "rs_ratio": round(ratio, 2), "rs_momentum": round(mom, 2), "quadrant": quadrant, "tail": tail,
            "outperformance_1m_pct": None if rel_1m is None else round(rel_1m, 2)}


def breadth(series_list) -> dict:
    """Market breadth across a list (watchlist / index members)."""
    rows = []
    for s in series_list:
        c = s.closes
        if len(c) < 55:
            continue
        e20, e50 = ind.ema(c, 20)[-1], ind.ema(c, 50)[-1]
        rows.append({
            "symbol": s.symbol,
            "up_today": c[-1] > c[-2],
            "above_ema20": c[-1] > e20,
            "above_ema50": c[-1] > e50,
            "new_high_20": c[-1] >= max(s.highs[-20:]),
            "new_low_20": c[-1] <= min(s.lows[-20:]),
        })
    n = len(rows)
    if not n:
        return {"count": 0}
    pct = lambda k: round(sum(1 for r in rows if r[k]) / n * 100, 1)
    adv = sum(1 for r in rows if r["up_today"])
    out = {
        "count": n,
        "advancers": adv,
        "decliners": n - adv,
        "ad_ratio": round(adv / max(n - adv, 1), 2),
        "pct_above_ema20": pct("above_ema20"),
        "pct_above_ema50": pct("above_ema50"),
        "new_highs_20": sum(1 for r in rows if r["new_high_20"]),
        "new_lows_20": sum(1 for r in rows if r["new_low_20"]),
    }
    p50 = out["pct_above_ema50"]
    if p50 >= 70:
        mood = "Broad strength (risk-on)"
    elif p50 >= 50:
        mood = "Healthy but selective"
    elif p50 >= 30:
        mood = "Weak / narrow market"
    else:
        mood = "Broad weakness (risk-off)"
    if p50 >= 85:
        mood += " (overextended, pullback risk)"
    elif p50 <= 15:
        mood += " (oversold, bounce possible)"
    out["mood"] = mood
    return out


def market_regime(bench_state: dict, br: dict | None, vix_last: float | None = None) -> dict:
    """Combine index trend, breadth and volatility into one playbook-ready verdict."""
    t = bench_state.get("trend", "SIDEWAYS")
    p50 = (br or {}).get("pct_above_ema50")
    up = "UP" in t
    down = "DOWN" in t
    if up and (p50 is None or p50 >= 50):
        verdict, bias = "RISK-ON", "long"
        plays = ["breakout", "vwap_pullback", "cpr_breakout"]
    elif down and (p50 is None or p50 < 50):
        verdict, bias = "RISK-OFF", "short / cash"
        plays = ["breakdown shorts", "rsi_reversal (small)", "cash is a position"]
    else:
        verdict, bias = "MIXED / CHOPPY", "selective"
        plays = ["orb with tight risk", "rsi_reversal at levels", "half size"]
    size = "normal"
    notes = []
    if "high volatility" in bench_state.get("regime", ""):
        size = "half"
        notes.append("Volatility top 20% में — size आधा, stops चौड़े")
    if vix_last is not None and vix_last >= 20:
        size = "half"
        notes.append(f"India VIX {vix_last:.1f} ≥ 20 — fear high")
    if up and p50 is not None and p50 < 50:
        notes.append("Index ऊपर पर breadth कमज़ोर — few heavyweights चला रहे हैं (divergence)")
    if down and p50 is not None and p50 >= 50:
        notes.append("Index नीचे पर breadth ठीक — selling narrow है")
    return {"verdict": verdict, "bias": bias, "position_size": size, "preferred_setups": plays, "notes": notes}


def rank_momentum(states: list[dict]) -> list[dict]:
    """Rank by blended 1m/3m/6m return (classic momentum), skipping incomplete rows."""
    def blend(s):
        parts = [(s.get("ret_1m"), 0.4), (s.get("ret_3m"), 0.4), (s.get("ret_6m"), 0.2)]
        got = [(v, w) for v, w in parts if v is not None]
        return sum(v * w for v, w in got) / sum(w for _, w in got) if got else -math.inf

    ok = [s for s in states if "error" not in s]
    for s in ok:
        s["momentum_score"] = round(blend(s), 2)
    return sorted(ok, key=lambda s: -s["momentum_score"])
