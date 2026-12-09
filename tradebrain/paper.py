"""Paper-trading ledger (JSON file). Enforces the brain's risk rules before every order.

Besides instant `open_trade`, a trade can wait as a *pending order* (`place_order`):
"if the daily close crosses TRIGGER, buy next day with a LIMIT at ENTRY". `process_bars`
replays completed daily candles to trigger, fill (only if the next day's range reaches
the limit, else the order is skipped: no chasing), expire, and exit open positions on
the day's high/low, so an evening check sees what happened during market hours.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import risk
from .config import JOURNAL


def _path() -> Path:
    return JOURNAL / "paper-ledger.json"


def load(cfg: dict) -> dict:
    p = _path()
    if p.exists():
        ledger = json.loads(p.read_text(encoding="utf-8"))
    else:
        ledger = {"cash": float(cfg["capital"]), "start_capital": float(cfg["capital"]), "positions": [], "closed": []}
    ledger.setdefault("pending", [])
    ledger.setdefault("order_log", [])
    return ledger


def save(ledger: dict) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def realized_today(ledger: dict) -> float:
    return sum(t["pnl"] for t in ledger["closed"] if t["exit_time"].startswith(_today()))


def _risk_problems(cfg: dict, ledger: dict, side: str, qty: int, entry: float, stop: float) -> list[str]:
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
    return problems


def open_trade(cfg: dict, symbol: str, side: str, qty: int, entry: float, stop: float, target: float | None = None,
               setup: str = "", note: str = "", when: str | None = None) -> dict:
    """Open a position now (or at `when`, an ISO date/time, for a filled pending order)."""
    ledger = load(cfg)
    problems = _risk_problems(cfg, ledger, side, qty, entry, stop)
    if problems:
        return {"ok": False, "problems": problems}

    stamp = when or datetime.now().isoformat(timespec="seconds")
    pos = {
        "id": f"{symbol.upper()}-{stamp.replace('-', '').replace(':', '').replace('T', '')[:14]}",
        "symbol": symbol.upper(),
        "side": side,
        "qty": qty,
        "entry": entry,
        "stop": stop,
        "target": target,
        "setup": setup,
        "note": note,
        "entry_time": stamp,
    }
    ledger["positions"].append(pos)
    if side == "long":
        ledger["cash"] -= qty * entry
    else:
        ledger["cash"] += qty * entry  # short sale proceeds
    save(ledger)
    return {"ok": True, "position": pos}


def close_trade(cfg: dict, pos_id: str, exit_price: float, reason: str = "manual", when: str | None = None) -> dict:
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
    trade = dict(pos, exit=exit_price, exit_time=when or datetime.now().isoformat(timespec="seconds"), reason=reason,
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


# ---------------- pending (trigger) orders ----------------

IST = timezone(timedelta(hours=5, minutes=30))
CLOSE_TIME = (15, 30)  # NSE close: a day's candle is final after this


def place_order(cfg: dict, symbol: str, side: str, qty: int, trigger: float, entry: float, stop: float,
                target: float | None = None, valid_days: int = 10, setup: str = "", note: str = "",
                today: str | None = None) -> dict:
    """Wait for a daily close beyond `trigger`, then buy (long) / sell (short) next day with a LIMIT at `entry`."""
    ledger = load(cfg)
    problems = [p for p in _risk_problems(cfg, ledger, side, qty, entry, stop)
                if not p.startswith("Max open") and "daily loss" not in p]  # those are checked again at fill time
    if valid_days < 1:
        problems.append("--valid कम से कम 1 दिन")
    if problems:
        return {"ok": False, "problems": problems}
    today = today or datetime.now(IST).strftime("%Y-%m-%d")
    order = {
        "id": f"ORD-{symbol.upper()}-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "symbol": symbol.upper(), "side": side, "qty": qty, "trigger": trigger, "entry": entry, "stop": stop,
        "target": target, "setup": setup, "note": note, "valid_days": valid_days,
        "created": today, "status": "waiting", "triggered_on": None,
    }
    ledger["pending"].append(order)
    save(ledger)
    return {"ok": True, "order": order}


def cancel_order(cfg: dict, key: str) -> dict:
    ledger = load(cfg)
    order = next((o for o in ledger["pending"] if o["id"] == key or o["symbol"] == key.upper()), None)
    if not order:
        return {"ok": False, "problems": [f"Pending order '{key}' नहीं मिला"]}
    ledger["pending"].remove(order)
    ledger["order_log"].append(dict(order, status="cancelled"))
    save(ledger)
    return {"ok": True, "cancelled": order["id"]}


def _complete_bars(bars: list[tuple], now: datetime | None) -> list[tuple]:
    """Keep only finished daily candles: today's candle counts only after the close."""
    now = now or datetime.now(IST)
    today = now.strftime("%Y-%m-%d")
    after_close = (now.hour, now.minute) >= CLOSE_TIME
    return [b for b in bars if b[0] < today or (b[0] == today and after_close)]


def process_bars(cfg: dict, bars_by_symbol: dict[str, list[tuple]], now: datetime | None = None) -> list[dict]:
    """Replay completed daily bars, given as (date 'YYYY-MM-DD', open, high, low, close) oldest first.

    Pending orders: a close beyond the trigger arms the order; the NEXT bar fills it at the limit
    (or at the open, if the open is already better). If that bar never reaches the limit, the order
    is skipped. An order not triggered within `valid_days` bars expires.
    Open positions: a bar whose low/high reaches the stop exits at the stop (at the open on a gap
    through it); otherwise reaching the target exits at the target. On the fill day only the stop
    is checked, and if stop and target fall on the same bar the stop is assumed (conservative).
    """
    events = []
    ledger = load(cfg)
    for order in ledger["pending"]:
        bars = [b for b in _complete_bars(bars_by_symbol.get(order["symbol"], []), now) if b[0] >= order["created"]]
        long = order["side"] == "long"
        waited = 0
        for day, o, h, l, c in bars:
            if order["status"] == "waiting":
                waited += 1
                if (long and c > order["trigger"]) or (not long and c < order["trigger"]):
                    order["status"], order["triggered_on"] = "triggered", day
                    events.append({"event": "triggered", "id": order["id"], "symbol": order["symbol"], "day": day, "close": c})
                elif waited >= order["valid_days"]:
                    order["status"] = "expired"
                    events.append({"event": "expired", "id": order["id"], "symbol": order["symbol"], "day": day})
                    break
            elif order["status"] == "triggered" and day > order["triggered_on"]:
                if not (l <= order["entry"] if long else h >= order["entry"]):
                    order["status"] = "skipped"
                    events.append({"event": "skipped", "id": order["id"], "symbol": order["symbol"], "day": day,
                                   "why": f"{day} की range limit {order['entry']} तक नहीं आई (gap) — chase नहीं किया"})
                else:
                    order["status"], order["fill_day"] = "filling", day
                    order["fill_price"] = min(o, order["entry"]) if long else max(o, order["entry"])
                break
    finished = [o for o in ledger["pending"] if o["status"] in ("expired", "skipped", "filling")]
    ledger["pending"] = [o for o in ledger["pending"] if o not in finished]
    save(ledger)
    for order in finished:
        if order["status"] == "filling":
            res = open_trade(cfg, order["symbol"], order["side"], order["qty"], order["fill_price"], order["stop"],
                             order["target"], order["setup"], order["note"], when=order["fill_day"])
            if res["ok"]:
                order["status"] = "filled"
                events.append({"event": "filled", "id": order["id"], "symbol": order["symbol"], "day": order["fill_day"],
                               "price": order["fill_price"], "position": res["position"]["id"]})
            else:  # e.g. max positions full or daily loss limit hit on the fill day
                order["status"] = "rejected"
                events.append({"event": "rejected", "id": order["id"], "symbol": order["symbol"], "day": order["fill_day"],
                               "problems": res["problems"]})
        led = load(cfg)
        led["order_log"].append(order)
        save(led)

    # exits on daily high/low
    for pos in list(load(cfg)["positions"]):
        entry_day = pos["entry_time"][:10]
        start = pos.get("checked_through") or ""
        bars = [b for b in _complete_bars(bars_by_symbol.get(pos["symbol"], []), now) if b[0] >= entry_day and b[0] > start]
        long = pos["side"] == "long"
        closed = None
        for day, o, h, l, c in bars:
            stop_hit = l <= pos["stop"] if long else h >= pos["stop"]
            if stop_hit:
                gap = (o < pos["stop"]) if long else (o > pos["stop"])
                if day == entry_day:
                    gap = False  # we filled during this bar, so we were not in at the open
                closed = close_trade(cfg, pos["id"], o if gap else pos["stop"], "stop (gap)" if gap else "stop", when=day)
                break
            if day > entry_day and pos.get("target"):
                if (long and h >= pos["target"]) or (not long and l <= pos["target"]):
                    closed = close_trade(cfg, pos["id"], max(o, pos["target"]) if long else min(o, pos["target"]), "target", when=day)
                    break
        if closed:
            events.append({"event": "exit", "symbol": pos["symbol"], **{k: closed["trade"][k] for k in ("exit", "reason", "pnl", "r")}})
        elif bars:
            led = load(cfg)
            for p in led["positions"]:
                if p["id"] == pos["id"]:
                    p["checked_through"] = bars[-1][0]
            save(led)
    return events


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
        "pending": ledger["pending"],
        "closed_count": len(ledger["closed"]),
    }


def reset(cfg: dict) -> None:
    p = _path()
    if p.exists():
        p.unlink()
