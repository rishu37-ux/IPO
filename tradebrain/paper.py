"""Paper-trading ledger (JSON file). Enforces the brain's risk rules before every order."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import risk
from .config import JOURNAL


def _path() -> Path:
    return JOURNAL / "paper-ledger.json"


def load(cfg: dict) -> dict:
    p = _path()
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"cash": float(cfg["capital"]), "start_capital": float(cfg["capital"]), "positions": [], "closed": []}


def save(ledger: dict) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def realized_today(ledger: dict) -> float:
    return sum(t["pnl"] for t in ledger["closed"] if t["exit_time"].startswith(_today()))


def open_trade(cfg: dict, symbol: str, side: str, qty: int, entry: float, stop: float, target: float | None = None,
               setup: str = "", note: str = "") -> dict:
    ledger = load(cfg)
    problems = []
    if qty <= 0:
        problems.append("qty 0 से ज़्यादा होनी चाहिए")
    if len(ledger["positions"]) >= int(cfg["max_open_positions"]):
        problems.append(f"Max open positions ({cfg['max_open_positions']}) पूरी हैं")
    if realized_today(ledger) <= -risk.daily_loss_limit(cfg):
        problems.append("आज की max daily loss limit hit हो चुकी है — आज और trade नहीं")
    if (side == "long" and stop >= entry) or (side == "short" and stop <= entry):
        problems.append("Stop गलत तरफ है")
    per_trade = float(cfg["capital"]) * float(cfg["risk_per_trade_pct"]) / 100
    if qty * abs(entry - stop) > per_trade * 1.05:
        problems.append(f"Risk {qty * abs(entry - stop):.2f} > per-trade limit {per_trade:.2f}")
    if not cfg.get("allow_leverage") and qty * entry > ledger["cash"]:
        problems.append("Cash कम है")
    if problems:
        return {"ok": False, "problems": problems}

    pos = {
        "id": f"{symbol}-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "symbol": symbol.upper(),
        "side": side,
        "qty": qty,
        "entry": entry,
        "stop": stop,
        "target": target,
        "setup": setup,
        "note": note,
        "entry_time": datetime.now().isoformat(timespec="seconds"),
    }
    ledger["positions"].append(pos)
    if side == "long":
        ledger["cash"] -= qty * entry
    else:
        ledger["cash"] += qty * entry  # short sale proceeds
    save(ledger)
    return {"ok": True, "position": pos}


def close_trade(cfg: dict, pos_id: str, exit_price: float, reason: str = "manual") -> dict:
    ledger = load(cfg)
    pos = next((p for p in ledger["positions"] if p["id"] == pos_id or p["symbol"] == pos_id.upper()), None)
    if not pos:
        return {"ok": False, "problems": [f"Open position '{pos_id}' नहीं मिली"]}
    ledger["positions"].remove(pos)
    long = pos["side"] == "long"
    gross = (exit_price - pos["entry"]) * pos["qty"] * (1 if long else -1)
    buy, sell = (pos["entry"], exit_price) if long else (exit_price, pos["entry"])
    ch = risk.charges(buy * pos["qty"], sell * pos["qty"], cfg.get("charges", "india_intraday"), cfg.get("charge_rates"))["total"]
    pnl = gross - ch
    r_mult = gross / (abs(pos["entry"] - pos["stop"]) * pos["qty"]) if pos["stop"] != pos["entry"] else 0.0
    ledger["cash"] += exit_price * pos["qty"] if long else -exit_price * pos["qty"]
    ledger["cash"] -= ch
    trade = dict(pos, exit=exit_price, exit_time=datetime.now().isoformat(timespec="seconds"), reason=reason,
                 gross=round(gross, 2), charges=ch, pnl=round(pnl, 2), r=round(r_mult, 2))
    ledger["closed"].append(trade)
    save(ledger)
    return {"ok": True, "trade": trade}


def check_exits(cfg: dict, prices: dict[str, float]) -> list[dict]:
    """Close positions whose stop or target has been hit at the given prices."""
    ledger = load(cfg)
    results = []
    for pos in list(ledger["positions"]):
        p = prices.get(pos["symbol"])
        if p is None:
            continue
        long = pos["side"] == "long"
        if (long and p <= pos["stop"]) or (not long and p >= pos["stop"]):
            results.append(close_trade(cfg, pos["id"], pos["stop"], "stop"))
        elif pos.get("target") and ((long and p >= pos["target"]) or (not long and p <= pos["target"])):
            results.append(close_trade(cfg, pos["id"], pos["target"], "target"))
    return results


def status(cfg: dict, prices: dict[str, float] | None = None) -> dict:
    ledger = load(cfg)
    prices = prices or {}
    open_rows, unreal = [], 0.0
    for p in ledger["positions"]:
        px = prices.get(p["symbol"])
        u = None
        if px is not None:
            u = (px - p["entry"]) * p["qty"] * (1 if p["side"] == "long" else -1)
            unreal += u
        open_rows.append(dict(p, mark=px, unrealized=None if u is None else round(u, 2)))
    realized = sum(t["pnl"] for t in ledger["closed"])
    return {
        "cash": round(ledger["cash"], 2),
        "start_capital": ledger["start_capital"],
        "realized_pnl": round(realized, 2),
        "realized_today": round(realized_today(ledger), 2),
        "daily_loss_limit": risk.daily_loss_limit(cfg),
        "unrealized_pnl": round(unreal, 2),
        "open": open_rows,
        "closed_count": len(ledger["closed"]),
    }


def reset(cfg: dict) -> None:
    p = _path()
    if p.exists():
        p.unlink()
