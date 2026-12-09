"""Price / indicator / IPO alerts. Stored in journal/alerts.json (private, git-ignored)."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from . import indicators as ind
from . import ipo as ipo_mod
from .config import JOURNAL

KINDS = {
    "above": "Price ≥ {v}",
    "below": "Price ≤ {v}",
    "change_above": "Day change ≥ {v}%",
    "change_below": "Day change ≤ {v}%",
    "rsi_above": "RSI(14) ≥ {v}",
    "rsi_below": "RSI(14) ≤ {v}",
    "breakout": "20-bar high breakout",
    "breakdown": "20-bar low breakdown",
    "rvol": "Volume ≥ {v}× 20-bar average",
    "gmp_above": "IPO GMP ≥ ₹{v}",
    "gmp_below": "IPO GMP ≤ ₹{v}",
    "gain_above": "IPO est. listing gain ≥ {v}%",
}


def path() -> Path:
    return Path(os.environ.get("TRADEBRAIN_ALERTS", JOURNAL / "alerts.json"))


def load() -> list[dict]:
    p = path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def save(items: list[dict]) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def add(symbol: str, kind: str, value: float | None = None, note: str = "", repeat: bool = False, interval: str = "1d") -> dict:
    if kind not in KINDS:
        raise ValueError(f"unknown alert kind {kind}; choose from {', '.join(KINDS)}")
    if "{v}" in KINDS[kind] and value is None:
        raise ValueError(f"alert '{kind}' needs a value")
    items = load()
    next_id = max((a["id"] for a in items), default=0) + 1
    alert = {"id": next_id, "symbol": symbol.upper() if not kind.startswith(("gmp", "gain")) else symbol, "kind": kind,
             "value": value, "note": note, "repeat": repeat, "interval": interval, "active": True,
             "created": datetime.now().isoformat(timespec="seconds"), "triggered_at": None}
    items.append(alert)
    save(items)
    return alert


def remove(alert_id: int) -> bool:
    items = load()
    kept = [a for a in items if a["id"] != alert_id]
    save(kept)
    return len(kept) != len(items)


def describe(a: dict) -> str:
    return f"#{a['id']} {a['symbol']}: {KINDS[a['kind']].format(v=a['value'])}" + (f" — {a['note']}" if a.get("note") else "")


def evaluate(a: dict, series) -> tuple[bool, str]:
    """Check one price/indicator alert against a Series."""
    c, h, l, v = series.closes, series.highs, series.lows, series.volumes
    last = c[-1]
    k, val = a["kind"], a["value"]
    if k == "above":
        return last >= val, f"{series.symbol} {last:,.2f} ≥ {val:,.2f}"
    if k == "below":
        return last <= val, f"{series.symbol} {last:,.2f} ≤ {val:,.2f}"
    if k in ("change_above", "change_below"):
        chg = (last / c[-2] - 1) * 100
        hit = chg >= val if k == "change_above" else chg <= val
        return hit, f"{series.symbol} day change {chg:+.2f}%"
    if k in ("rsi_above", "rsi_below"):
        r = ind.rsi(c)[-1]
        if r is None:
            return False, "RSI not ready"
        return (r >= val if k == "rsi_above" else r <= val), f"{series.symbol} RSI {r:.1f}"
    if k == "breakout":
        lvl = max(h[-21:-1])
        return last > lvl, f"{series.symbol} last {last:,.2f} · 20-bar high {lvl:,.2f}"
    if k == "breakdown":
        lvl = min(l[-21:-1])
        return last < lvl, f"{series.symbol} last {last:,.2f} · 20-bar low {lvl:,.2f}"
    if k == "rvol":
        avg = sum(v[-21:-1]) / 20 if len(v) > 21 else 0
        rv = v[-1] / avg if avg else 0
        return rv >= val, f"{series.symbol} RVOL {rv:.2f}×"
    raise ValueError(k)


def evaluate_ipo(a: dict, ipo_data: dict, today: str | None = None) -> tuple[bool, str]:
    name = a["symbol"].lower()
    match = next((i for i in ipo_data.get("ipos", []) if name in i["name"].lower()), None)
    if not match:
        return False, f"IPO '{a['symbol']}' data में नहीं मिला"
    gmp = match.get("gmp")
    if gmp is None:
        return False, f"{match['name']}: GMP data नहीं"
    gain = gmp / match["priceHigh"] * 100
    k, val = a["kind"], a["value"]
    if k == "gmp_above":
        return gmp >= val, f"{match['name']} GMP ₹{gmp} ({gain:+.1f}%)"
    if k == "gmp_below":
        return gmp <= val, f"{match['name']} GMP ₹{gmp} ({gain:+.1f}%)"
    return gain >= val, f"{match['name']} est. listing gain {gain:+.1f}% (GMP ₹{gmp})"


def check(get_series, ipo_path=None, now: str | None = None) -> dict:
    """Evaluate all active alerts. get_series(symbol, interval) → Series (may raise).

    Returns {"triggered": [...], "pending": [...], "errors": [...]} and persists trigger state.
    """
    items = load()
    now = now or datetime.now().isoformat(timespec="seconds")
    cache: dict = {}
    ipo_data = None
    out = {"triggered": [], "pending": [], "errors": []}
    for a in items:
        if not a["active"]:
            continue
        try:
            if a["kind"].startswith(("gmp", "gain")):
                if ipo_data is None:
                    ipo_data = ipo_mod.load(ipo_path)
                hit, msg = evaluate_ipo(a, ipo_data)
            else:
                key = (a["symbol"], a.get("interval", "1d"))
                if key not in cache:
                    cache[key] = get_series(*key)
                hit, msg = evaluate(a, cache[key])
                if cache[key].is_demo:
                    msg += " [DEMO]"
        except Exception as exc:
            out["errors"].append({"alert": describe(a), "error": str(exc)})
            continue
        row = {"id": a["id"], "alert": describe(a), "now": msg}
        if hit:
            # Repeating alerts fire at most once per day.
            if a.get("repeat") and (a.get("triggered_at") or "")[:10] == now[:10]:
                out["pending"].append(row)
                continue
            a["triggered_at"] = now
            if not a.get("repeat"):
                a["active"] = False
            out["triggered"].append(row)
        else:
            out["pending"].append(row)
    save(items)
    return out


def format_message(result: dict) -> str:
    lines = [f"🔔 {len(result['triggered'])} alert(s) triggered"]
    for t in result["triggered"]:
        lines.append(f"• {t['alert']}\n  → {t['now']}")
    lines.append("\nNot financial advice.")
    return "\n".join(lines)
