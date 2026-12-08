"""IPO analysis on docs/data/ipos.json (same file the GMP tracker website uses)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .config import ROOT

DATA = ROOT / "docs" / "data" / "ipos.json"


def load(path: Path | None = None) -> dict:
    return json.loads(Path(path or DATA).read_text(encoding="utf-8"))


def status(ipo: dict, today: str | None = None) -> str:
    today = today or date.today().isoformat()
    if ipo.get("openDate") and today < ipo["openDate"]:
        return "upcoming"
    if ipo.get("closeDate") and today <= ipo["closeDate"]:
        return "open"
    if (ipo.get("listingDate") and today >= ipo["listingDate"]) or ipo.get("listingPrice") is not None:
        return "listed"
    return "closed"


def score(ipo: dict, today: str | None = None) -> dict:
    """0–100 score from GMP gain, subscription quality, GMP trend and issue size. A heuristic, not advice."""
    price = ipo["priceHigh"]
    gmp = ipo.get("gmp")
    gain = (gmp / price * 100) if gmp is not None and price else None
    sub = ipo.get("subscription") or {}
    hist = ipo.get("gmpHistory") or []
    reasons = []
    pts = 50.0

    if gain is not None:
        pts += max(-30, min(30, gain * 0.9))
        reasons.append(f"GMP से est. listing gain {gain:+.1f}%")
    else:
        reasons.append("GMP data नहीं")
    if sub:
        qib = sub.get("qib") or 0
        total = sub.get("total") or 0
        pts += min(12, qib * 0.25) + min(8, total * 0.2)
        if qib >= 20:
            reasons.append(f"QIB {qib}x — institutions का भरोसा मज़बूत")
        elif qib < 1:
            pts -= 8
            reasons.append(f"QIB सिर्फ {qib}x — institutions कमज़ोर")
    if len(hist) >= 2:
        trend = hist[-1]["gmp"] - hist[0]["gmp"]
        pts += max(-10, min(10, trend / price * 100))
        reasons.append(f"GMP trend {'↑ बढ़ रहा' if trend > 0 else '↓ गिर रहा' if trend < 0 else '→ स्थिर'} ({hist[0]['gmp']} → {hist[-1]['gmp']})")
    if ipo.get("type") == "SME":
        pts -= 5
        reasons.append("SME IPO — कम liquidity, ज़्यादा risk")
    pts = max(0, min(100, pts))

    st = status(ipo, today)
    listing = ipo.get("listingPrice")
    actual = (listing / price - 1) * 100 if listing is not None and price else None
    if st == "listed":
        call = "LISTED" + ("" if actual is None else f" — actual listing gain {actual:+.1f}%")
    elif st == "closed":
        call = "CLOSED — allotment/listing का इंतज़ार"
    elif gain is None:
        call = "DATA नहीं — GMP आने का इंतज़ार करें"
    elif pts >= 70 and not sub:
        call = "WATCH — GMP अच्छा है, subscription data आने दें"
    elif pts >= 70:
        call = "APPLY (listing gain की संभावना अच्छी)"
    elif pts >= 55:
        call = "APPLY छोटे amount से / सावधानी"
    else:
        call = "AVOID / SKIP"

    retail_x = sub.get("retail")
    min_lots = ipo.get("minLots", 1)
    allot = None
    if retail_x and ipo.get("type") == "Mainboard":
        allot = min(100.0, 100 / retail_x) if retail_x > 1 else 100.0
    invest = price * ipo["lotSize"] * min_lots
    return {
        "name": ipo["name"],
        "status": st,
        "actual_gain_pct": None if actual is None else round(actual, 2),
        "type": ipo.get("type"),
        "score": round(pts),
        "call": call,
        "est_gain_pct": None if gain is None else round(gain, 2),
        "est_listing": None if gmp is None else price + gmp,
        "min_investment": invest,
        "est_profit_per_min_application": None if gmp is None else gmp * ipo["lotSize"] * min_lots,
        "allotment_chance_pct": None if allot is None else round(allot, 1),
        "reasons": reasons,
    }


def analyze_all(path: Path | None = None, today: str | None = None, only_active: bool = False) -> dict:
    data = load(path)
    rows = [score(i, today) for i in data.get("ipos", [])]
    if only_active:
        rows = [r for r in rows if r["status"] in ("open", "upcoming")]
    rows.sort(key=lambda r: (r["status"] not in ("open", "upcoming"), -r["score"]))
    return {"demo": bool(data.get("demo")), "updatedAt": data.get("updatedAt"), "ipos": rows}
