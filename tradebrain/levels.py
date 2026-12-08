"""Support/resistance: classic pivots, CPR, and swing-level clustering."""

from __future__ import annotations

from collections import OrderedDict

from . import indicators as ind


def daily_ohlc(series) -> list[dict]:
    """Collapse any-interval candles into daily OHLC (exchange-local dates)."""
    days: "OrderedDict[str, dict]" = OrderedDict()
    for c in series.candles:
        d = series.day(c)
        if d not in days:
            days[d] = {"date": d, "o": c.o, "h": c.h, "l": c.l, "c": c.c, "v": c.v}
        else:
            x = days[d]
            x["h"], x["l"], x["c"], x["v"] = max(x["h"], c.h), min(x["l"], c.l), c.c, x["v"] + c.v
    return list(days.values())


def pivots(h: float, l: float, c: float) -> dict:
    p = (h + l + c) / 3
    return {
        "P": p,
        "R1": 2 * p - l,
        "S1": 2 * p - h,
        "R2": p + (h - l),
        "S2": p - (h - l),
        "R3": h + 2 * (p - l),
        "S3": l - 2 * (h - p),
    }


def cpr(h: float, l: float, c: float) -> dict:
    p = (h + l + c) / 3
    bc = (h + l) / 2
    tc = 2 * p - bc
    top, bottom = max(tc, bc), min(tc, bc)
    width_pct = (top - bottom) / p * 100 if p else 0.0
    if width_pct < 0.25:
        kind = "narrow (trending day likely)"
    elif width_pct > 0.75:
        kind = "wide (range/sideways day likely)"
    else:
        kind = "normal"
    return {"P": p, "TC": top, "BC": bottom, "width_pct": width_pct, "type": kind}


def swing_points(highs, lows, k: int = 3):
    """Indices of local swing highs and lows (k bars each side)."""
    sh, sl = [], []
    for i in range(k, len(highs) - k):
        if highs[i] == max(highs[i - k : i + k + 1]):
            sh.append(i)
        if lows[i] == min(lows[i - k : i + k + 1]):
            sl.append(i)
    return sh, sl


def swing_levels(series, k: int = 3, max_levels: int = 8) -> list[dict]:
    """Cluster swing highs/lows within 0.5×ATR; rank by touches and recency."""
    highs, lows, closes = series.highs, series.lows, series.closes
    a = ind.atr(highs, lows, closes, 14)
    tol = (a[-1] or (max(highs) - min(lows)) / 50) * 0.5
    sh, sl = swing_points(highs, lows, k)
    pts = [(highs[i], i) for i in sh] + [(lows[i], i) for i in sl]
    pts.sort()
    clusters: list[list[tuple[float, int]]] = []
    for price, idx in pts:
        if clusters and price - clusters[-1][-1][0] <= tol:
            clusters[-1].append((price, idx))
        else:
            clusters.append([(price, idx)])
    n = len(closes)
    last = closes[-1]
    levels = []
    reach = (a[-1] or tol * 2) * 12  # ignore levels too far away to matter for a day trade
    for cl in clusters:
        price = sum(p for p, _ in cl) / len(cl)
        if abs(price - last) > reach:
            continue
        recency = max(i for _, i in cl) / max(n - 1, 1)
        levels.append(
            {
                "price": price,
                "touches": len(cl),
                "kind": "resistance" if price > last else "support",
                "strength": round(len(cl) + recency, 2),
            }
        )
    levels.sort(key=lambda x: -x["strength"])
    return sorted(levels[:max_levels], key=lambda x: x["price"])


def nearest(levels: list[dict], price: float, kind: str) -> dict | None:
    if kind == "support":
        c = [lv for lv in levels if lv["price"] < price]
        return max(c, key=lambda x: x["price"]) if c else None
    c = [lv for lv in levels if lv["price"] > price]
    return min(c, key=lambda x: x["price"]) if c else None


def summary(series) -> dict:
    days = daily_ohlc(series)
    out = {"symbol": series.symbol, "last": series.last.c, "swing_levels": swing_levels(series)}
    # Intraday data: the last day is the live session, so pivots come from the day before.
    # Daily data: levels are for the *next* session, so they come from the last bar.
    intraday = series.interval not in ("1d", "1wk")
    ref = days[-2] if intraday and len(days) >= 2 else days[-1]
    out["pivot_from"] = ref["date"]
    out["pivots"] = pivots(ref["h"], ref["l"], ref["c"])
    out["cpr"] = cpr(ref["h"], ref["l"], ref["c"])
    out["prev_day"] = {"high": ref["h"], "low": ref["l"], "close": ref["c"]}
    return out
