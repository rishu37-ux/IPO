"""Search trends & attention ("buzz").

1. Google Trends exports: trends.google.com → Explore → ⬇ download
   - "Interest over time" → multiTimeline.csv  (spike, z-score, hype phase per term)
   - "Related queries"    → relatedQueries.csv (TOP and RISING / Breakout queries)
2. Volume attention: unusual volume (RVOL) from price data, a market-side proxy for what traders are chasing.
3. Attention vs price: combines both into a read such as "early interest" or "crowded, don't chase".
"""

from __future__ import annotations

import csv
import io
import math
import re

DATE_HEADS = {"week", "day", "month", "date", "time", "year"}


class TrendsError(ValueError):
    pass


def _num(cell: str) -> float | None:
    cell = (cell or "").strip()
    if cell == "":
        return None
    if cell.startswith("<"):
        return 0.5  # Google writes "<1" for tiny values
    try:
        return float(cell.replace(",", ""))
    except ValueError:
        return None


def parse_interest_csv(text: str) -> dict:
    """Parse Google Trends 'interest over time' CSV (or any date,value[,value…] CSV)."""
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    start = None
    for i, r in enumerate(rows):
        if r and r[0].strip().lower() in DATE_HEADS and len(r) >= 2:
            start = i
            break
    if start is None:
        for i, r in enumerate(rows):
            if r and re.match(r"\d{4}-\d{2}", r[0].strip()) and i > 0:
                start = i - 1
                break
    if start is None:
        raise TrendsError("CSV में date column नहीं मिला (Week/Day/Date/Time header चाहिए)")
    header = rows[start]
    terms = [re.sub(r":\s*\(.*\)$", "", h).strip() or f"term{j}" for j, h in enumerate(header[1:], 1)]
    geo = None
    m = re.search(r"\(([^)]+)\)\s*$", header[1]) if len(header) > 1 else None
    if m:
        geo = m.group(1)
    dates: list[str] = []
    series: dict[str, list[float]] = {t: [] for t in terms}
    for r in rows[start + 1 :]:
        if not r or not r[0].strip():
            continue
        vals = [_num(x) for x in r[1 : 1 + len(terms)]]
        if all(v is None for v in vals):
            continue
        dates.append(r[0].strip())
        for t, v in zip(terms, vals):
            series[t].append(0.0 if v is None else v)
    if len(dates) < 8:
        raise TrendsError("कम से कम 8 data points चाहिए")
    return {"dates": dates, "series": series, "geo": geo}


def parse_related_csv(text: str) -> dict:
    """Parse Google Trends 'related queries/topics' CSV into TOP and RISING lists."""
    out: dict[str, list[dict]] = {"top": [], "rising": []}
    section = None
    for r in csv.reader(io.StringIO(text.lstrip("﻿"))):
        if not r or not r[0].strip():
            continue
        head = r[0].strip().upper()
        if head in ("TOP", "RISING"):
            section = head.lower()
            continue
        if section and len(r) >= 2:
            raw = ",".join(r[1:]).strip()  # "+3,250%" may arrive split if unquoted
            if raw.lower() == "breakout":
                score, label = 5000.0, "Breakout (>5000%)"
            else:
                score = _num(raw.replace("%", "").replace("+", ""))
                label = raw
            if score is None:
                continue
            out[section].append({"query": r[0].strip(), "value": score, "label": label})
    out["rising"].sort(key=lambda x: -x["value"])
    return out


def analyze_term(dates: list[str], values: list[float], recent: int = 4) -> dict:
    n = len(values)
    recent = max(1, min(recent, n // 4))
    base = values[: n - recent]
    mean = sum(base) / len(base)
    sd = math.sqrt(sum((v - mean) ** 2 for v in base) / len(base)) or 1e-9
    latest = values[-1]
    peak = max(values)
    peak_i = values.index(peak)
    last_avg = sum(values[-recent:]) / recent
    prev = values[-2 * recent : -recent] or base[-recent:]
    prev_avg = sum(prev) / len(prev)
    momentum = (last_avg / prev_avg - 1) * 100 if prev_avg > 0 else (100.0 if last_avg > 0 else 0.0)
    z = (latest - mean) / sd
    spike = latest / mean if mean > 0 else None
    of_peak = latest / peak * 100 if peak else 0.0

    if z >= 2 and of_peak >= 80:
        phase, hint = "🔥 PEAK HYPE", "सब search कर रहे हैं — late entry risk, chase मत करो"
    elif momentum >= 30 and z >= 1:
        phase, hint = "📈 RISING", "Interest तेज़ी से बढ़ रहा है — early stage, price confirmation देखो"
    elif of_peak <= 50 and momentum <= -20:
        phase, hint = "📉 FADING", "Interest घट रहा है — hype trade खत्म हो रहा है"
    elif z <= -1:
        phase, hint = "🧊 BELOW NORMAL", "लोग भूल रहे हैं — contrarian watchlist"
    else:
        phase, hint = "😴 NORMAL", "कोई ख़ास buzz नहीं"
    return {
        "latest": latest,
        "latest_date": dates[-1],
        "baseline_mean": round(mean, 2),
        "z_score": round(z, 2),
        "spike_x": None if spike is None else round(spike, 2),
        "momentum_pct": round(momentum, 1),
        "peak": peak,
        "peak_date": dates[peak_i],
        "pct_of_peak": round(of_peak, 1),
        "phase": phase,
        "hint": hint,
        "sparkline": sparkline(values[-26:]),
    }


def analyze_interest(parsed: dict) -> list[dict]:
    rows = []
    for term, vals in parsed["series"].items():
        r = analyze_term(parsed["dates"], vals)
        r["term"] = term
        rows.append(r)
    rows.sort(key=lambda r: -r["z_score"])
    return rows


def sparkline(values) -> str:
    bars = "▁▂▃▄▅▆▇█"
    if not values:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    return "".join(bars[min(7, int((v - lo) / span * 7.999))] for v in values)


def volume_attention(series, lookback: int = 20) -> dict:
    """Relative volume (RVOL) and turnover surge: what the market is crowding into right now."""
    v, c = series.volumes, series.closes
    if len(v) < lookback + 6 or sum(v[-lookback - 1 : -1]) == 0:
        return {"symbol": series.symbol, "error": "volume data नहीं"}
    avg = sum(v[-lookback - 1 : -1]) / lookback
    sd = math.sqrt(sum((x - avg) ** 2 for x in v[-lookback - 1 : -1]) / lookback) or 1e-9
    rvol = v[-1] / avg if avg else 0
    rvol5 = (sum(v[-5:]) / 5) / avg if avg else 0
    z = (v[-1] - avg) / sd
    chg = (c[-1] / c[-2] - 1) * 100
    if rvol >= 3:
        level = "EXTREME"
    elif rvol >= 1.8:
        level = "HIGH"
    elif rvol5 >= 1.4:
        level = "BUILDING"
    else:
        level = "NORMAL"
    return {"symbol": series.symbol, "rvol": round(rvol, 2), "rvol_5": round(rvol5, 2), "volume_z": round(z, 2),
            "change_pct": round(chg, 2), "attention": level, "demo": series.is_demo}


def attention_vs_price(search_phase: str | None, vol: dict | None, trend: dict | None, rsi: float | None = None) -> dict:
    """Blend search buzz, volume attention and price trend into one actionable read."""
    t = (trend or {}).get("trend", "")
    up, down = "UP" in t, "DOWN" in t
    hot_vol = (vol or {}).get("attention") in ("HIGH", "EXTREME")
    sp = search_phase or ""
    if "PEAK" in sp and (rsi or 0) >= 70:
        read, action = "CROWDED", "Hype + overbought — नया long मत लो; profit booking / pullback का इंतज़ार"
    elif "PEAK" in sp and down:
        read, action = "PANIC / BAD-NEWS BUZZ", "Negative buzz — falling knife; बिना reversal signal के मत खरीदो"
    elif "PEAK" in sp and up:
        read, action = "LATE-STAGE MOMENTUM", "Trend चल रहा है पर crowd आ चुकी — size छोटा, tight trailing stop"
    elif "PEAK" in sp:
        read, action = "HYPE WITHOUT PRICE", "Buzz बहुत है पर price नहीं चल रहा — news-driven, confirmation का इंतज़ार"
    elif "RISING" in sp and up:
        read, action = "MOMENTUM CONFIRMED", "Search + price दोनों ऊपर — pullback/VWAP entry देखो, stop ज़रूरी"
    elif "RISING" in sp and not up:
        read, action = "EARLY INTEREST", "Buzz बढ़ रहा पर price ने confirm नहीं किया — breakout alert लगाओ"
    elif hot_vol and up:
        read, action = "SMART-MONEY FOOTPRINT?", "Volume surge + uptrend बिना public buzz — watchlist में top पर रखो"
    elif hot_vol and down:
        read, action = "DISTRIBUTION?", "Volume surge + downtrend — selling pressure"
    elif "FADING" in sp:
        read, action = "HYPE FADING", "Story पुरानी हो रही — momentum trades से बचो"
    else:
        read, action = "NO EDGE FROM BUZZ", "Attention normal — technicals/levels पर चलो"
    return {"read": read, "action": action}
