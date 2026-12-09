"""Position sizing and approximate trading charges.

Indian charge rates change from time to time. The defaults below are approximations;
override them in brain/config.json under "charge_rates".
"""

from __future__ import annotations

import math

INDIA_INTRADAY = {
    "brokerage_pct": 0.03,       # % of turnover per order, capped below
    "brokerage_cap": 20.0,       # ₹ per executed order
    "stt_sell_pct": 0.025,       # on sell side (intraday equity)
    "exchange_txn_pct": 0.00297, # NSE equity
    "sebi_per_crore": 10.0,
    "stamp_buy_pct": 0.003,
    "gst_pct": 18.0,             # on brokerage + exchange + SEBI
}

INDIA_DELIVERY = dict(INDIA_INTRADAY, brokerage_pct=0.0, brokerage_cap=0.0, stt_sell_pct=0.1, stt_buy_pct=0.1, stamp_buy_pct=0.015)

PRESETS = {"india_intraday": INDIA_INTRADAY, "india_delivery": INDIA_DELIVERY, "none": {}}


def charges(buy_value: float, sell_value: float, preset: str = "india_intraday", overrides: dict | None = None) -> dict:
    r = dict(PRESETS.get(preset, {}))
    r.update(overrides or {})
    if not r:
        return {"total": 0.0}
    brk = 0.0
    for v in (buy_value, sell_value):
        if v > 0:
            brk += min(v * r.get("brokerage_pct", 0) / 100, r.get("brokerage_cap", 0) or float("inf"))
    stt = sell_value * r.get("stt_sell_pct", 0) / 100 + buy_value * r.get("stt_buy_pct", 0) / 100
    turnover = buy_value + sell_value
    exch = turnover * r.get("exchange_txn_pct", 0) / 100
    sebi = turnover * r.get("sebi_per_crore", 0) / 1e7
    stamp = buy_value * r.get("stamp_buy_pct", 0) / 100
    gst = (brk + exch + sebi) * r.get("gst_pct", 0) / 100
    total = brk + stt + exch + sebi + stamp + gst
    return {k: round(v, 2) for k, v in dict(brokerage=brk, stt=stt, exchange=exch, sebi=sebi, stamp=stamp, gst=gst, total=total).items()}


def position_size(cfg: dict, entry: float, stop: float, lot_size: int = 1) -> dict:
    """How many shares to trade so a stop-out loses at most risk_per_trade_pct of capital."""
    capital = float(cfg["capital"])
    risk_amt = capital * float(cfg["risk_per_trade_pct"]) / 100
    per_share = abs(entry - stop)
    if per_share <= 0:
        raise ValueError("entry and stop must differ")
    qty = math.floor(risk_amt / per_share)
    capped_by = "risk"
    if not cfg.get("allow_leverage") and qty * entry > capital:
        qty = math.floor(capital / entry)
        capped_by = "capital"
    if lot_size > 1:
        qty = (qty // lot_size) * lot_size
    side = "long" if entry > stop else "short"
    buy, sell = (entry, stop) if side == "long" else (stop, entry)
    loss_charges = charges(qty * buy, qty * sell, cfg.get("charges", "india_intraday"), cfg.get("charge_rates"))["total"] if qty else 0.0
    return {
        "side": side,
        "qty": qty,
        "risk_budget": round(risk_amt, 2),
        "risk_per_share": round(per_share, 4),
        "max_loss": round(qty * per_share + loss_charges, 2),
        "position_value": round(qty * entry, 2),
        "capital_used_pct": round(qty * entry / capital * 100, 2) if capital else 0.0,
        "capped_by": capped_by,
        "lot_size": lot_size,
    }


def daily_loss_limit(cfg: dict) -> float:
    return float(cfg["capital"]) * float(cfg["max_daily_loss_pct"]) / 100
