"""Black-Scholes pricing, Greeks, implied volatility, and strategy payoff at expiry."""

from __future__ import annotations

import math


def _cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)


def bs(spot: float, strike: float, days: float, iv_pct: float, kind: str = "call", rate_pct: float = 6.5) -> dict:
    t = max(days, 1e-6) / 365
    v = iv_pct / 100
    r = rate_pct / 100
    d1 = (math.log(spot / strike) + (r + v * v / 2) * t) / (v * math.sqrt(t))
    d2 = d1 - v * math.sqrt(t)
    disc = math.exp(-r * t)
    if kind == "call":
        price = spot * _cdf(d1) - strike * disc * _cdf(d2)
        delta = _cdf(d1)
        theta = (-spot * _pdf(d1) * v / (2 * math.sqrt(t)) - r * strike * disc * _cdf(d2)) / 365
        rho = strike * t * disc * _cdf(d2) / 100
    else:
        price = strike * disc * _cdf(-d2) - spot * _cdf(-d1)
        delta = _cdf(d1) - 1
        theta = (-spot * _pdf(d1) * v / (2 * math.sqrt(t)) + r * strike * disc * _cdf(-d2)) / 365
        rho = -strike * t * disc * _cdf(-d2) / 100
    gamma = _pdf(d1) / (spot * v * math.sqrt(t))
    vega = spot * _pdf(d1) * math.sqrt(t) / 100
    return {"price": price, "delta": delta, "gamma": gamma, "theta_per_day": theta, "vega_per_1pct": vega, "rho_per_1pct": rho}


def implied_vol(price: float, spot: float, strike: float, days: float, kind: str = "call", rate_pct: float = 6.5) -> float | None:
    lo, hi = 0.1, 500.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if bs(spot, strike, days, mid, kind, rate_pct)["price"] > price:
            hi = mid
        else:
            lo = mid
    iv = (lo + hi) / 2
    return None if iv > 499 or iv < 0.11 else iv


def payoff(legs: list[dict], spot_range: tuple[float, float], steps: int = 200) -> dict:
    """legs: {kind: call|put|stock, strike, premium, qty (+buy/-sell)}. Returns P&L at expiry."""
    lo, hi = spot_range
    pts = []
    for k in range(steps + 1):
        s = lo + (hi - lo) * k / steps
        pnl = 0.0
        for leg in legs:
            q = leg["qty"]
            if leg["kind"] == "stock":
                pnl += (s - leg["premium"]) * q
            else:
                intrinsic = max(0.0, s - leg["strike"]) if leg["kind"] == "call" else max(0.0, leg["strike"] - s)
                pnl += (intrinsic - leg["premium"]) * q
        pts.append((s, pnl))
    be = []
    for (s1, p1), (s2, p2) in zip(pts, pts[1:]):
        if p1 == 0:
            be.append(s1)
        elif p1 * p2 < 0:
            be.append(s1 + (s2 - s1) * (-p1) / (p2 - p1))
    pnls = [p for _, p in pts]
    # Unlimited if the slope at an edge keeps going.
    up_unlimited = pnls[-1] > pnls[-2] and pnls[-1] == max(pnls)
    down_unlimited = pnls[-1] < pnls[-2] and pnls[-1] == min(pnls)
    return {
        "breakevens": [round(x, 2) for x in be],
        "max_profit": "unlimited" if up_unlimited else round(max(pnls), 2),
        "max_loss": "unlimited" if down_unlimited else round(min(pnls), 2),
        "curve": [(round(s, 2), round(p, 2)) for s, p in pts],
    }


def parse_legs(spec: str) -> list[dict]:
    """'+1 call 24000 @120, -1 call 24200 @60' → legs (qty in lots × lot size applied by caller)."""
    legs = []
    for part in spec.split(","):
        bits = part.replace("@", " @ ").split()
        if not bits:
            continue
        qty = float(bits[0])
        kind = bits[1].lower()
        if kind == "stock":
            legs.append({"kind": "stock", "strike": 0.0, "premium": float(bits[-1]), "qty": qty})
        else:
            legs.append({"kind": kind, "strike": float(bits[2]), "premium": float(bits[-1]), "qty": qty})
    return legs
