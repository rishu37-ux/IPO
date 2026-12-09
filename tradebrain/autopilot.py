"""Autopilot: the agents council turned into a supervised trading loop for a cloud server.

Modes (brain config `autopilot.mode`):
  suggest  agents decide, you get Telegram messages with exact ₹ amount, qty, entry/stop/target and
           how long to hold; nothing is bought.                                   (default)
  paper    same decisions, orders are simulated on LIVE prices through the same order code path
           (PaperBroker). This builds the record that rule 1 asks for.
  live     real orders through Zerodha Kite Connect or Upstox. Allowed only when ALL gates pass:
           brain `mode` = live, ≥30 closed paper trades with positive expectancy (rule 1),
           env TRADEBRAIN_LIVE_CONFIRM=YES, broker logged in today. Otherwise it falls back to paper
           and tells you why.

Every live position gets a stop-loss order AT THE BROKER right after the entry fills, so a crashed
server does not leave a position unprotected. Hard rules enforced here: stop before entry (2),
risk per trade (3), R:R (4), daily loss halt (5), max open positions (6), no entries 9:15–9:30 (9),
MIS square-off before close (10), 30-min break after 2 stops in a row (8).

IPOs cannot be applied through Kite/Upstox order APIs (UPI mandate), so IPO calls stay suggestions.
State: journal/autopilot.json (git-ignored). Audit log: journal/autopilot-log.jsonl.
"""

from __future__ import annotations

import json
import math
import os
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import execution as ex
from . import risk
from .config import JOURNAL

IST = timezone(timedelta(hours=5, minutes=30))
STATE = JOURNAL / "autopilot.json"
LOG = JOURNAL / "autopilot-log.jsonl"
CONTROL = JOURNAL / "autopilot-control.jsonl"

DEFAULTS = {
    "mode": "suggest",            # suggest | paper | live
    "broker": "kite",             # kite | upstox (live only)
    "council_at": "09:20",        # run the agents after the open has settled
    "login_reminder": "08:30",
    "entry_window": ["09:30", "14:30"],
    "squareoff": "15:10",          # MIS exit, before the broker's own auto square-off
    "time_exit_at": "15:00",       # swing/positional time exits
    "max_new_entries_per_day": 3,
    "max_orders_per_day": 25,
    "entry_slippage_pct": 0.10,    # limit price above LTP for entries (and below for exits)
    "max_chase_pct": 1.0,          # skip if price ran this far above the plan entry
    "entry_timeout_min": 20,
    "stop_limit_buffer_pct": 0.5,  # SL order limit below its trigger
    "exit_retry_min": 3,
    "min_paper_trades": 30,
    "holidays": [],                # NSE holidays "YYYY-MM-DD" (add the year's list from nseindia.com)
}


def settings(cfg: dict) -> dict:
    return {**DEFAULTS, **(cfg.get("autopilot") or {})}


def now_ist() -> datetime:
    return datetime.now(IST)


# ---------------- state ----------------

def new_state(cfg: dict) -> dict:
    return {"date": None, "killed": False, "kill_reason": "", "halted": "", "plan": None, "positions": [], "closed": [],
            "realized_today": 0.0, "stops_in_row": 0, "cooldown_until": None, "orders_today": 0, "entries_today": 0,
            "attempted_today": [], "notified": {}, "paper_orders": {}, "paper_cash": float(cfg.get("capital", 0)),
            "tg_offset": 0, "log": []}


def load_state(cfg: dict, path: Path | None = None) -> dict:
    p = Path(path or STATE)
    if p.exists():
        st = json.loads(p.read_text(encoding="utf-8"))
        return {**new_state(cfg), **st}
    return new_state(cfg)


def save_state(state: dict, path: Path | None = None) -> None:
    p = Path(path or STATE)
    p.parent.mkdir(parents=True, exist_ok=True)
    state["log"] = state["log"][-300:]
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    tmp.replace(p)


def _log(state: dict, now: datetime, kind: str, text: str, **data) -> dict:
    row = {"t": now.isoformat(timespec="seconds"), "kind": kind, "text": text, **data}
    state["log"].append(row)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass
    return row


# ---------------- rule 1: has the paper record earned live trading? ----------------

def paper_record(state: dict, cfg: dict) -> dict:
    from . import paper

    trades = [t for t in state["closed"] if t.get("mode") == "paper"]
    try:
        trades += paper.load(cfg)["closed"]
    except Exception:
        pass
    n = len(trades)
    pnl = sum(float(t.get("pnl", 0)) for t in trades)
    wins = sum(1 for t in trades if float(t.get("pnl", 0)) > 0)
    return {"trades": n, "expectancy": round(pnl / n, 2) if n else 0.0, "win_rate": round(100 * wins / n, 1) if n else 0.0}


def live_gates(cfg: dict, state: dict, broker: ex.Broker | None = None) -> list[str]:
    """Reasons live trading is NOT allowed (empty list = allowed)."""
    s = settings(cfg)
    why = []
    if cfg.get("mode") != "live":
        why.append("brain `mode` paper hai (rule 1) — `brain set mode live` tabhi jab paper record ready ho")
    rec = paper_record(state, cfg)
    if rec["trades"] < int(s["min_paper_trades"]):
        why.append(f"paper trades {rec['trades']}/{s['min_paper_trades']} (rule 1)")
    elif rec["expectancy"] <= 0:
        why.append(f"paper expectancy ₹{rec['expectancy']} ≤ 0 (rule 1)")
    if os.environ.get("TRADEBRAIN_LIVE_CONFIRM") != "YES":
        why.append("env TRADEBRAIN_LIVE_CONFIRM=YES set nahi (server pe aapki explicit haan)")
    if s["broker"] not in ("kite", "upstox"):
        why.append(f"autopilot.broker '{s['broker']}' — kite ya upstox chahiye")
    elif broker is not None and broker.live:
        ok, msg = broker.check_session()
        if not ok:
            why.append(f"{s['broker']} login nahi (aaj ka token chahiye): {msg[:120]}")
    if state.get("killed"):
        why.append("kill switch ON")
    return why


# ---------------- helpers ----------------

def _hm(now: datetime) -> str:
    return now.strftime("%H:%M")


def trading_day(now: datetime, cfg: dict) -> bool:
    return now.weekday() < 5 and now.strftime("%Y-%m-%d") not in set(settings(cfg)["holidays"])


def trading_days_between(a: str, b: str) -> int:
    d0, d1 = date.fromisoformat(a), date.fromisoformat(b)
    n, d = 0, d0
    while d < d1:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def product_for(horizon: str | None) -> str:
    return "MIS" if horizon == "intraday" else "CNC"


def size(cfg: dict, price: float, stop: float, funds: float | None) -> tuple[int, str]:
    """Live sizing: min of risk budget (rule 3), per-stock cap and what the account can actually pay."""
    cap = float(cfg["capital"])
    risk_amt = cap * float(cfg["risk_per_trade_pct"]) / 100
    per_share = price - stop
    if per_share <= 0:
        return 0, "stop entry ke upar/barabar"
    by_risk = math.floor(risk_amt / per_share)
    by_cap = math.floor(cap * float(cfg.get("max_position_pct", 25)) / 100 / price)
    limits = {"risk": by_risk, "per-stock cap": by_cap}
    if funds is not None:
        limits["funds"] = math.floor(max(0.0, funds) * 0.95 / price)
    qty = max(0, min(limits.values()))
    return qty, min(limits, key=limits.get)


def _money(x: float) -> str:
    return f"₹{x:,.0f}"


# ---------------- the plan ----------------

def plan_from_council(res: dict) -> dict:
    picks = []
    for d in res["decisions"]:
        p = d.get("plan") or {}
        picks.append({"symbol": d.get("target")} | {k: d.get(k) for k in ("kind", "name", "action", "horizon", "horizon_text", "hold_bars_hint",
                                              "qty", "alloc_pct", "review_on", "exit_plan", "lots", "vetoed", "headline",
                                              "est_gain_pct", "dates", "conviction")}
                     | {"entry": p.get("entry"), "stop": p.get("stop"), "target": p.get("target"), "t1": p.get("t1"),
                        "rr": p.get("rr")})
    return {"date": res.get("today"), "demo": bool(res.get("demo")), "market": res.get("market"),
            "summary": (res.get("summary") or {}).get("lines", []), "picks": picks}


def _plan_lines(plan: dict, cfg: dict, mode: str) -> str:
    L = [f"🧠 Aaj ka plan · mode {mode.upper()}" + ("  ⚠ DEMO DATA (asli nahi)" if plan.get("demo") else "")]
    L += plan.get("summary", [])[:3]
    for p in plan["picks"]:
        if p["kind"] == "stock" and p["action"] == "BUY" and not p.get("vetoed") and p.get("entry"):
            amt = (p.get("qty") or 0) * p["entry"]
            L.append(f"🟢 BUY {p['name']}: ~{_money(amt)} ({p.get('qty')} sh) · entry ≈{p['entry']} · stop {p['stop']} · "
                     f"target {p['target']} · {p.get('horizon_text')} · review {p.get('review_on')}")
        elif p["kind"] == "stock" and p["action"] == "AVOID":
            L.append(f"🔴 AVOID {p['name']}")
        elif p["kind"] == "ipo" and str(p["action"]).startswith("APPLY") and not p.get("vetoed"):
            L.append(f"🆕 {p['action']} {p['name']}: {p.get('lots') or ''} · {p.get('horizon_text') or ''}"
                     + (f" · exit: {p['exit_plan']}" if p.get("exit_plan") else ""))
    L.append(f"🛡 Aaj max loss {_money(risk.daily_loss_limit(cfg))} · max {cfg['max_open_positions']} positions · "
             f"risk/trade {cfg['risk_per_trade_pct']}%")
    if mode == "suggest":
        L.append("Ye suggestions hain — order aap khud lagayein (pehle paper). Not investment advice.")
    return "\n".join(L)


# ---------------- tick: one pass of the loop ----------------

class Deps:
    """Everything the loop touches outside itself, so tests can fake it."""

    def __init__(self, prices_fn, council_fn, broker: ex.Broker | None, notify_fn, login_url_fn=None):
        self.prices_fn, self.council_fn, self.broker, self.notify_fn = prices_fn, council_fn, broker, notify_fn
        self.login_url_fn = login_url_fn or (lambda: None)
        self.checkpoint = lambda: None  # run_loop sets this to save the state right around real orders


def effective_mode(cfg: dict, state: dict, deps: Deps) -> str:
    want = settings(cfg)["mode"]
    if want != "live":
        return want if want in ("suggest", "paper") else "suggest"
    if deps.broker is None or not deps.broker.live:  # a paper broker can never be "live"
        return "paper"
    return "live" if not live_gates(cfg, state, deps.broker) else "paper"


def _notify_once(state, deps, key, subject, text):
    if state["notified"].get(key):
        return False
    state["notified"][key] = True
    deps.notify_fn(subject, text)
    return True


def tick(cfg: dict, state: dict, now: datetime, deps: Deps) -> list[dict]:
    s = settings(cfg)
    events: list[dict] = []
    today = now.strftime("%Y-%m-%d")
    ev = lambda kind, text, **kw: events.append(_log(state, now, kind, text, **kw))

    if state["date"] != today:  # new day
        state.update(date=today, plan=None, realized_today=0.0, stops_in_row=0, cooldown_until=None, orders_today=0,
                     entries_today=0, attempted_today=[], notified={}, halted="")
    if not trading_day(now, cfg):
        return events
    t = _hm(now)
    mode = effective_mode(cfg, state, deps)
    if s["mode"] == "live" and mode != "live":
        why = live_gates(cfg, state, deps.broker)
        if _notify_once(state, deps, "live-blocked", "⚠ Live trading band — paper chal raha hai", "\n".join("• " + w for w in why)):
            ev("gate", "live blocked: " + "; ".join(why))
        stranded = [p["symbol"] for p in state["positions"] if p["mode"] == "live" and p["status"] in ("open", "exiting")]
        if stranded and _notify_once(state, deps, "stranded", "🚨 Live positions bina engine ke",
                                     f"{', '.join(stranded)} broker pe open hain par engine broker se baat nahi kar pa raha "
                                     "(token/gates). Kal ka DAY stop-loss expire ho chuka ho sakta hai — turant login karo "
                                     "ya Kite/Upstox app me khud stop lagao."):
            ev("alert", "live positions stranded: " + ", ".join(stranded))
    if s["mode"] == "live" and s["login_reminder"] <= t < "09:15" and deps.broker and deps.broker.live:
        ok, _ = deps.broker.check_session()
        if not ok:
            url = deps.login_url_fn()
            _notify_once(state, deps, "login", "🔑 Broker login karo", f"Aaj ka token nahi hai. Login: {url or 'python -m tradebrain broker login-url'}")
    if t < "09:15" or t > "15:30":
        if t > "15:30" and state["plan"] and _notify_once(state, deps, "eod", "📒 Aaj ka hisaab", eod_text(state, cfg, mode)):
            ev("eod", "end of day summary sent")
        return events

    # 1) council once a day
    if state["plan"] is None and t >= s["council_at"]:
        if state["notified"].get("council-retry") and t < state["notified"]["council-retry"]:
            pass
        else:
            try:
                state["plan"] = plan_from_council(deps.council_fn())
                deps.notify_fn("🧠 Agents ka plan", _plan_lines(state["plan"], cfg, mode))
                ev("plan", f"council ran: {sum(1 for p in state['plan']['picks'] if p['action'] == 'BUY')} BUY")
            except Exception as exc:  # data down: no entries until the council can see real data
                retry = (now + timedelta(minutes=15)).strftime("%H:%M")
                state["notified"]["council-retry"] = retry
                _notify_once(state, deps, "council-fail", "⚠ Agents nahi chal paaye", f"{exc}\nAaj entries band; {retry} pe dobara try.")
                ev("error", f"council failed: {exc}")

    if mode == "suggest":
        _suggest_watch(cfg, state, now, deps, ev)
        return events

    broker = deps.broker
    if broker is None:
        return events
    # the book this broker owns: a live broker manages live positions even while the gates are closed
    # (kill/flatten must still reach them) but must never be used for paper entries
    book = "live" if broker.live else "paper"
    syms = sorted({p["symbol"] for p in state["positions"]} |
                  {p["symbol"] for p in (state["plan"] or {}).get("picks", []) if p["kind"] == "stock" and p["action"] == "BUY"})
    try:
        prices = broker.ltp(syms) if syms else {}
    except Exception as exc:
        ev("error", f"LTP failed: {exc}")
        return events

    # 2) orders and positions
    for pos in [p for p in state["positions"] if p["mode"] == book]:
        try:
            _manage(pos, cfg, state, now, broker, prices.get(pos["symbol"]), deps, ev)
        except Exception as exc:
            ev("error", f"{pos['symbol']}: {exc}")
    for pos in [p for p in state["positions"] if p["status"] == "closed"]:
        state["positions"].remove(pos)

    # 3) guards, then new entries
    if state["realized_today"] <= -risk.daily_loss_limit(cfg) and not state["halted"]:
        state["halted"] = "daily loss limit (rule 5)"
        _cancel_pending_entries(state, broker, ev, "daily loss limit")
        deps.notify_fn("🛑 Daily loss limit hit", f"Aaj ka loss {_money(-state['realized_today'])} — aaj nayi entry nahi (rule 5).")
        ev("halt", "daily loss limit")
    if mode != book:  # live wanted but gates closed: no paper orders on a real account
        return events
    if state["killed"] or state["halted"] or not state["plan"] or state["plan"].get("demo") and mode == "live":
        return events
    if state["cooldown_until"] and t < state["cooldown_until"]:
        return events
    lo, hi = s["entry_window"]
    if not (lo <= t <= hi):
        return events
    funds = None
    try:
        funds = broker.funds()
    except Exception as exc:
        ev("error", f"funds failed: {exc}")
        return events
    for p in sorted(state["plan"]["picks"], key=lambda x: -(x.get("conviction") or 0)):
        if p["kind"] != "stock" or p["action"] != "BUY" or p.get("vetoed") or not (p.get("stop") and p.get("entry") and p.get("target")):
            continue
        active = [q for q in state["positions"] if q["status"] in ("pending", "open", "exiting")]
        if len(active) >= int(cfg["max_open_positions"]):
            break
        if state["entries_today"] >= int(s["max_new_entries_per_day"]) or state["orders_today"] >= int(s["max_orders_per_day"]):
            break
        sym = p["symbol"]
        if sym in state["attempted_today"] or any(q["symbol"] == sym for q in active):
            continue
        px = prices.get(sym)
        if px is None:
            continue
        why = _entry_check(cfg, p, px)
        if why:
            if _notify_once(state, deps, f"skip-{sym}", f"⏭ {sym} skip", why):
                ev("skip", f"{sym}: {why}")
            if "ran" in why or "stop ke neeche" in why:
                state["attempted_today"].append(sym)
            continue
        qty, limiter = size(cfg, px, p["stop"], funds)
        if qty < 1:
            state["attempted_today"].append(sym)
            ev("skip", f"{sym}: qty 0 ({limiter})")
            continue
        limit = ex.round_tick(px * (1 + s["entry_slippage_pct"] / 100))
        product = product_for(p.get("horizon"))
        # record the intent BEFORE the order goes out: a crash after the broker accepts it can then never
        # lead to a second BUY for this symbol today (restart sees it as attempted)
        state["attempted_today"].append(sym)
        deps.checkpoint()
        try:
            oid = broker.place(sym, "BUY", qty, "LIMIT", limit, product=product, tag="tb-entry")
        except Exception as exc:
            ev("error", f"{sym} entry order failed: {exc}")
            continue
        state["orders_today"] += 1
        state["entries_today"] += 1
        funds -= qty * limit
        pos = {"id": f"{sym}-{now:%Y%m%d%H%M%S}", "symbol": sym, "mode": mode, "broker": broker.name, "qty": qty,
               "product": product, "horizon": p.get("horizon"), "hold_days": int(p.get("hold_bars_hint") or 10),
               "plan_entry": p["entry"], "limit": limit, "stop": p["stop"], "target": p["target"], "t1": p.get("t1"),
               "status": "pending", "entry_order": oid, "placed_at": now.isoformat(timespec="seconds"),
               "stop_order": None, "exit_order": None, "be_moved": False, "opened": None}
        state["positions"].append(pos)
        deps.checkpoint()
        deps.notify_fn(f"🟢 {'PAPER' if mode == 'paper' else 'LIVE'} BUY order: {sym}",
                       f"{qty} × limit {limit} = {_money(qty * limit)} · stop {p['stop']} · target {p['target']} · "
                       f"{product} · {p.get('horizon_text')} (size limit: {limiter})")
        ev("entry", f"{sym} BUY {qty} @ {limit} ({mode})", order=oid)
    return events


def _entry_check(cfg: dict, p: dict, px: float) -> str:
    s = settings(cfg)
    if px <= p["stop"]:
        return f"price {px} stop {p['stop']} ke neeche/barabar — setup toota"
    if px > p["entry"] * (1 + s["max_chase_pct"] / 100):
        return f"price {px} plan entry {p['entry']} se {s['max_chase_pct']}% upar ran — chase nahi"
    rr = (p["target"] - px) / (px - p["stop"])
    if rr < float(cfg["min_reward_risk"]):
        return f"is price pe R:R {rr:.1f} < {cfg['min_reward_risk']} (rule 4)"
    return ""


def _close(pos, state, now, price, reason, ev, deps, cfg=None):
    gross = (price - pos["entry_price"]) * pos["qty"]
    ch = risk.charges(pos["entry_price"] * pos["qty"], price * pos["qty"],
                      "india_intraday" if pos["product"] == "MIS" else "india_delivery", (cfg or {}).get("charge_rates"))["total"]
    pnl = round(gross - ch, 2)
    r = gross / ((pos["entry_price"] - pos["initial_stop"]) * pos["qty"]) if pos["entry_price"] != pos["initial_stop"] else 0
    pos.update(status="closed")
    trade = {k: pos[k] for k in ("id", "symbol", "mode", "broker", "qty", "product", "horizon", "entry_price", "initial_stop", "target")}
    trade.update(exit=price, exit_time=now.isoformat(timespec="seconds"), entry_time=pos["opened_at"], reason=reason,
                 gross=round(gross, 2), charges=ch, pnl=pnl, r=round(r, 2))
    state["closed"].append(trade)
    state["realized_today"] = round(state["realized_today"] + pnl, 2)
    if reason == "stop":
        state["stops_in_row"] += 1
        if state["stops_in_row"] >= 2:
            state["cooldown_until"] = (now + timedelta(minutes=30)).strftime("%H:%M")
            deps.notify_fn("☕ 2 stop-loss lagatar", "30 minute break (rule 8) — no revenge trading.")
    elif pnl > 0:
        state["stops_in_row"] = 0
    deps.notify_fn(f"{'✅' if pnl > 0 else '❌'} EXIT {pos['symbol']} ({reason})",
                   f"{pos['qty']} @ {pos['entry_price']} → {price} · P&L {_money(pnl)} ({r:+.2f}R) · aaj {_money(state['realized_today'])}")
    ev("exit", f"{pos['symbol']} {reason} @ {price} pnl {pnl}", pnl=pnl)


def _place_stop(pos, cfg, state, broker, stop):
    s = settings(cfg)
    limit = ex.round_tick(stop * (1 - s["stop_limit_buffer_pct"] / 100))
    pos["stop_order"] = broker.place(pos["symbol"], "SELL", pos["qty"], "SL", limit, trigger=stop, product=pos["product"], tag="tb-stop")
    pos["stop"] = stop
    state["orders_today"] += 1


def _start_exit(pos, cfg, state, now, broker, px, reason, ev, deps):
    """Cancel the stop at the broker, then sell with a marketable limit. If the stop filled meanwhile, it's a stop exit."""
    s = settings(cfg)
    if pos.get("stop_order"):
        st = broker.order(pos["stop_order"])
        if st["status"] == ex.DONE:
            return _close(pos, state, now, float(st["avg_price"] or pos["stop"]), "stop", ev, deps, cfg)
        if st["status"] in ex.OPEN_STATES:
            broker.cancel(pos["stop_order"])
            st = broker.order(pos["stop_order"])
            if st["status"] == ex.DONE:
                return _close(pos, state, now, float(st["avg_price"] or pos["stop"]), "stop", ev, deps, cfg)
    limit = ex.round_tick(px * (1 - s["entry_slippage_pct"] / 100))
    pos["exit_order"] = broker.place(pos["symbol"], "SELL", pos["qty"], "LIMIT", limit, product=pos["product"], tag="tb-exit")
    pos.update(status="exiting", exit_limit=limit, exit_reason=reason, exit_placed_at=now.isoformat(timespec="seconds"))
    state["orders_today"] += 1
    ev("exit-order", f"{pos['symbol']} SELL {pos['qty']} @ {limit} ({reason})")
    st = broker.order(pos["exit_order"])
    if st["status"] == ex.DONE:
        _close(pos, state, now, float(st["avg_price"] or limit), reason, ev, deps, cfg)


def _manage(pos, cfg, state, now, broker, px, deps, ev):
    s = settings(cfg)
    t = _hm(now)
    if pos["status"] == "pending":
        st = broker.order(pos["entry_order"])
        if st["status"] == ex.DONE:
            pos.update(status="open", entry_price=float(st["avg_price"] or pos["limit"]), initial_stop=pos["stop"],
                       opened=now.strftime("%Y-%m-%d"), opened_at=now.isoformat(timespec="seconds"))
            _place_stop(pos, cfg, state, broker, pos["stop"])
            deps.notify_fn(f"📥 Filled {pos['symbol']}", f"{pos['qty']} @ {pos['entry_price']} · stop order broker pe laga: {pos['stop']}")
            ev("filled", f"{pos['symbol']} filled @ {pos['entry_price']}; stop placed")
        elif st["status"] in ex.DEAD_STATES and int(st.get("filled") or 0) > 0:
            # partly filled, rest cancelled/rejected: the filled shares are real and need a stop
            pos.update(qty=int(st["filled"]), status="open", entry_price=float(st["avg_price"] or pos["limit"]),
                       initial_stop=pos["stop"], opened=now.strftime("%Y-%m-%d"), opened_at=now.isoformat(timespec="seconds"))
            _place_stop(pos, cfg, state, broker, pos["stop"])
            deps.notify_fn(f"📥 Partly filled {pos['symbol']}", f"{pos['qty']} @ {pos['entry_price']} · stop order broker pe laga: {pos['stop']}")
            ev("filled", f"{pos['symbol']} partly filled {pos['qty']} @ {pos['entry_price']}; stop placed")
        elif st["status"] in ex.DEAD_STATES:
            pos["status"] = "closed"
            deps.notify_fn(f"⚠ {pos['symbol']} entry {st['status']}", str(st.get("message") or ""))
            ev("entry-dead", f"{pos['symbol']} {st['status']}: {st.get('message')}")
        else:
            age = (now - datetime.fromisoformat(pos["placed_at"])).total_seconds() / 60
            if age >= s["entry_timeout_min"] or t >= s["squareoff"]:
                broker.cancel(pos["entry_order"])
                st = broker.order(pos["entry_order"])
                if st["status"] == ex.DONE or (st["status"] in ex.DEAD_STATES and int(st.get("filled") or 0) > 0):
                    return _manage(pos, cfg, state, now, broker, px, deps, ev)  # filled (fully or partly) while cancelling
                pos["status"] = "closed"
                ev("entry-timeout", f"{pos['symbol']} entry {age:.0f} min me fill nahi — cancel")
        return

    if pos["status"] == "exiting":
        st = broker.order(pos["exit_order"])
        if st["status"] == ex.DONE:
            return _close(pos, state, now, float(st["avg_price"] or pos.get("exit_limit") or pos["stop"]), pos.get("exit_reason", "exit"), ev, deps, cfg)
        age = (now - datetime.fromisoformat(pos["exit_placed_at"])).total_seconds() / 60
        if px is not None and (st["status"] in ex.DEAD_STATES or age >= s["exit_retry_min"]):
            if st["status"] in ex.OPEN_STATES:
                broker.cancel(pos["exit_order"])
                st = broker.order(pos["exit_order"])
                if st["status"] == ex.DONE:
                    return _close(pos, state, now, float(st["avg_price"] or pos.get("exit_limit") or pos["stop"]), pos.get("exit_reason", "exit"), ev, deps, cfg)
            sold = int(st.get("filled") or 0)
            if 0 < sold < pos["qty"]:  # partly sold: book that part, re-sell only what is still held (never oversell)
                _close(dict(pos, qty=sold), state, now, float(st["avg_price"] or pos.get("exit_limit") or pos["stop"]),
                       pos.get("exit_reason", "exit") + " (part)", ev, deps, cfg)
                pos["qty"] -= sold
            limit = ex.round_tick(px * (1 - 3 * s["entry_slippage_pct"] / 100))
            pos["exit_order"] = broker.place(pos["symbol"], "SELL", pos["qty"], "LIMIT", limit, product=pos["product"], tag="tb-exit")
            pos.update(exit_placed_at=now.isoformat(timespec="seconds"), exit_limit=limit)
            state["orders_today"] += 1
            ev("exit-retry", f"{pos['symbol']} exit re-placed @ {limit}")
        return

    # open
    st = broker.order(pos["stop_order"]) if pos.get("stop_order") else {"status": "NONE"}
    if st["status"] == ex.DONE:
        return _close(pos, state, now, float(st["avg_price"] or pos["stop"]), "stop", ev, deps, cfg)
    if st["status"] not in ex.OPEN_STATES:  # day order expired overnight or rejected: protect again
        _place_stop(pos, cfg, state, broker, pos["stop"])
        ev("stop-replaced", f"{pos['symbol']} stop order dobara lagaya @ {pos['stop']} (was {st['status']})")
    if px is None:
        return
    held = trading_days_between(pos["opened"], now.strftime("%Y-%m-%d"))
    picks = {p["symbol"]: p for p in (state["plan"] or {}).get("picks", []) if p["kind"] == "stock"}
    reason = None
    if pos.get("target") and px >= pos["target"]:
        reason = "target"
    elif pos["product"] == "MIS" and t >= s["squareoff"]:
        reason = "square-off (rule 10)"
    elif pos["product"] == "CNC" and held >= pos["hold_days"] and t >= s["time_exit_at"]:
        reason = f"time exit ({held} din)"
    elif picks.get(pos["symbol"], {}).get("action") == "AVOID":
        reason = "agents ab AVOID bol rahe"
    elif state.get("flatten"):
        reason = "flatten (aapka command)"
    if reason:
        return _start_exit(pos, cfg, state, now, broker, px, reason, ev, deps)
    if pos.get("t1") and not pos["be_moved"] and px >= pos["t1"] and pos["entry_price"] < px * 0.997:
        broker.cancel(pos["stop_order"])
        st = broker.order(pos["stop_order"])
        if st["status"] == ex.DONE:
            return _close(pos, state, now, float(st["avg_price"] or pos["stop"]), "stop", ev, deps, cfg)
        _place_stop(pos, cfg, state, broker, max(pos["stop"], pos["entry_price"]))
        pos["be_moved"] = True
        deps.notify_fn(f"🔒 {pos['symbol']} T1 hit", f"Stop breakeven pe shift: {pos['stop']} (ab ye trade loss nahi dega, gap ko chhodkar)")
        ev("breakeven", f"{pos['symbol']} stop → {pos['stop']}")


def _cancel_pending_entries(state, broker, ev, why):
    for pos in state["positions"]:
        if pos["status"] == "pending":
            try:
                broker.cancel(pos["entry_order"])
            except Exception:
                pass
            pos["status"] = "closed"
            ev("cancel", f"{pos['symbol']} entry cancelled ({why})")


def _suggest_watch(cfg, state, now, deps, ev):
    """Suggest mode: tell the user when a pick reaches its entry zone (once)."""
    plan = state["plan"]
    if not plan or not (settings(cfg)["entry_window"][0] <= _hm(now) <= settings(cfg)["entry_window"][1]):
        return
    buys = [p for p in plan["picks"] if p["kind"] == "stock" and p["action"] == "BUY" and not p.get("vetoed")
            and p.get("stop") and p.get("entry") and p.get("target")]
    if not buys:
        return
    try:
        prices = deps.prices_fn([p["symbol"] for p in buys])
    except Exception as exc:
        ev("error", f"prices failed: {exc}")
        return
    for p in buys:
        px = prices.get(p["symbol"])
        if px is None or _entry_check(cfg, p, px):
            continue
        qty, limiter = size(cfg, px, p["stop"], None)
        if qty and _notify_once(state, deps, f"zone-{p['symbol']}", f"🎯 {p['symbol']} entry zone me",
                                f"LTP {px} · kharidna ho to ~{qty} sh (≈{_money(qty * px)}) · stop {p['stop']} · target {p['target']}"
                                f" · {p.get('horizon_text')}. Stop order turant lagana."):
            ev("suggest", f"{p['symbol']} in zone @ {px}")


def eod_text(state: dict, cfg: dict, mode: str) -> str:
    today = state["date"]
    closed = [t for t in state["closed"] if str(t.get("exit_time", "")).startswith(today)]
    L = [f"Mode {mode.upper()} · aaj {len(closed)} exits · realized {_money(state['realized_today'])}"]
    for t in closed:
        L.append(f"  {t['symbol']}: {t['reason']} · {_money(t['pnl'])} ({t['r']:+.2f}R)")
    held = [p for p in state["positions"] if p["status"] == "open"]
    for p in held:
        L.append(f"  holding {p['symbol']} {p['qty']} @ {p['entry_price']} · stop {p['stop']} · target {p['target']}")
    rec = paper_record(state, cfg)
    L.append(f"Paper record: {rec['trades']} trades · win {rec['win_rate']}% · expectancy {_money(rec['expectancy'])}/trade")
    if any(t["mode"] == "live" for t in closed) or held:
        L.append("Journal me likho: python -m tradebrain journal add …")
    return "\n".join(L)


# ---------------- commands (Telegram / CLI) ----------------

def command(state: dict, cfg: dict, text: str, deps: Deps | None = None) -> str:
    cmd = text.strip().split()[0].lower().lstrip("/") if text.strip() else ""
    if cmd == "kill":
        state.update(killed=True, kill_reason="user command")
        if deps and deps.broker:
            _cancel_pending_entries(state, deps.broker, lambda *a, **k: None, "kill")
        return "🛑 Kill switch ON — nayi entries band. Open positions ke stop broker pe lage hue hain. /flatten se sab bech do."
    if cmd == "resume":
        state.update(killed=False, kill_reason="", flatten=False)
        return "▶ Resume — kill switch OFF."
    if cmd == "flatten":
        state.update(killed=True, kill_reason="flatten", flatten=True)
        return "🧯 Flatten — agle tick pe saari positions limit order se bechi jayengi, nayi entry band."
    if cmd == "status":
        return status_text(state, cfg)
    if cmd == "plan":
        return _plan_lines(state["plan"], cfg, settings(cfg)["mode"]) if state.get("plan") else "Aaj ka plan abhi bana nahi."
    if cmd == "login":
        return f"Login: {(deps.login_url_fn() if deps else None) or 'python -m tradebrain broker login-url'}"
    return "Commands: /status /plan /kill /resume /flatten /login"


def status_text(state: dict, cfg: dict) -> str:
    s = settings(cfg)
    L = [f"Autopilot · mode {s['mode']} · broker {s['broker']} · {'🛑 KILLED' if state['killed'] else '▶ running'}"
         + (f" · halted: {state['halted']}" if state.get("halted") else ""),
         f"Aaj: realized {_money(state['realized_today'])} · entries {state['entries_today']} · orders {state['orders_today']}"]
    for p in state["positions"]:
        L.append(f"  {p['status']:<8} {p['symbol']:<12} {p['qty']} · entry {p.get('entry_price') or p['limit']} · stop {p['stop']} · tgt {p['target']}")
    rec = paper_record(state, cfg)
    L.append(f"Paper record {rec['trades']}/{s['min_paper_trades']} trades · expectancy {_money(rec['expectancy'])}")
    gates = live_gates(cfg, state)
    L.append("Live gates: " + ("✓ sab pass" if not gates else " | ".join(gates)))
    return "\n".join(L)


def queue_command(cmd: str) -> None:
    """For other processes (web server, CLI) while the loop runs: the loop applies queued commands each tick."""
    CONTROL.parent.mkdir(parents=True, exist_ok=True)
    with CONTROL.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"cmd": cmd, "t": now_ist().isoformat(timespec="seconds")}) + "\n")


def apply_queued(state: dict, cfg: dict, deps: Deps | None = None) -> list[str]:
    if not CONTROL.exists():
        return []
    tmp = CONTROL.with_suffix(".work")
    CONTROL.replace(tmp)
    out = []
    for line in tmp.read_text(encoding="utf-8").splitlines():
        try:
            out.append(command(state, cfg, json.loads(line)["cmd"], deps))
        except (ValueError, KeyError):
            pass
    tmp.unlink()
    return out


def poll_telegram(state: dict, cfg: dict, deps: Deps) -> None:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return
    url = f"https://api.telegram.org/bot{token}/getUpdates?" + urllib.parse.urlencode({"offset": state["tg_offset"], "timeout": 0})
    with urllib.request.urlopen(url, timeout=10) as resp:
        updates = json.load(resp).get("result", [])
    for u in updates:
        state["tg_offset"] = u["update_id"] + 1
        msg = u.get("message") or {}
        if str((msg.get("chat") or {}).get("id")) != str(chat):  # only you can command it
            continue
        reply = command(state, cfg, msg.get("text", ""), deps)
        deps.notify_fn("🤖 Autopilot", reply)


# ---------------- wiring for the real loop ----------------

def build_deps(cfg: dict, state: dict, source: str | None = None, dry_notify: bool = False) -> Deps:
    from . import agents, broker as bk, data, notify

    s = settings(cfg)
    source = source or cfg.get("data_source", "yahoo")

    def prices_fn(symbols):
        if source in ("kite", "upstox"):
            return bk.ltp(source, symbols)
        out = {}
        for sym in symbols:
            try:
                out[sym] = data.get_series(sym, "5m", "5d", source, cfg["market"]).closes[-1]
            except Exception:
                pass
        return out

    def council_fn():
        res = agents.run(cfg, lambda sym, iv: data.get_series(sym, iv, "2y", source, cfg["market"]), record=True)
        if res.get("demo") and s["mode"] != "suggest" and source != "demo":
            raise RuntimeError("council demo data pe chala — real data nahi, entries band")
        return res

    def notify_fn(subject, text):
        print(f"[{now_ist():%H:%M}] {subject}\n{text}\n", flush=True)
        if not dry_notify:
            notify.send(subject, text)

    def login_url_fn():
        try:
            return bk.kite_login_url() if s["broker"] == "kite" else bk.upstox_login_url()
        except Exception:
            return None

    mode = s["mode"]
    if mode == "suggest":
        brk = None
    elif mode == "live":
        live = ex.make(s["broker"])
        brk = live if not live_gates(cfg, state, live) else None
    else:
        brk = None
    if brk is None and mode != "suggest":
        brk = ex.PaperBroker(state, prices_fn, state.get("paper_cash", float(cfg["capital"])))
    return Deps(prices_fn, council_fn, brk, notify_fn, login_url_fn)


class SingleInstance:
    """One autopilot per journal: two loops would each place the same orders."""

    def __init__(self, path: Path):
        self.path, self.fh = path, None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path, "a+")
        try:
            try:
                import fcntl
            except ImportError:  # Windows
                import msvcrt

                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.fh.close()
            raise SystemExit(f"✕ ek aur autopilot pehle se chal raha hai ({self.path}). Do loops = double orders, isliye band.")
        return self

    def __exit__(self, *exc):
        self.fh.close()


def run_loop(cfg: dict, interval: int = 60, once: bool = False, source: str | None = None, dry_notify: bool = False) -> None:
    import signal
    import threading

    stop = threading.Event()

    def _stop(signum, _frame):  # finish the current tick, save, then exit (docker stop / systemctl stop send SIGTERM)
        stop.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, _stop)
        except ValueError:  # not the main thread (tests)
            pass

    with SingleInstance(JOURNAL / "autopilot.lock"):
        state = load_state(cfg)

        def fresh_deps():
            d = build_deps(cfg, state, source, dry_notify)
            d.checkpoint = lambda: save_state(state)
            return d

        deps = fresh_deps()
        deps.notify_fn("🤖 Autopilot start", status_text(state, cfg))
        last_live_check = None
        while not stop.is_set():
            now = now_ist()
            try:
                poll_telegram(state, cfg, deps)
            except Exception:
                pass
            for reply in apply_queued(state, cfg, deps):
                deps.notify_fn("🤖 Autopilot", reply)
            # a token saved by the morning login switches paper → live without a restart
            if settings(cfg)["mode"] == "live" and last_live_check != now.strftime("%H"):
                last_live_check = now.strftime("%H")
                deps = fresh_deps()
            try:
                tick(cfg, state, now, deps)
            except Exception as exc:  # keep the loop (and the broker-side stops' supervision) alive; state is saved below
                _log(state, now, "error", f"tick failed: {exc}")
                _notify_once(state, deps, f"tick-error-{_hm(now)}", "⚠ Autopilot tick error", str(exc)[:300])
            if isinstance(deps.broker, ex.PaperBroker):
                state["paper_cash"] = deps.broker.cash
            save_state(state)
            if once:
                return
            market = trading_day(now, cfg) and "08:25" <= _hm(now) <= "15:35"
            stop.wait(interval if market else 300)
        save_state(state)
        deps.notify_fn("⏹ Autopilot stopped", "Process band hua (SIGTERM/SIGINT). State save ho gaya; open positions ke "
                       "stop-loss broker pe lage hain.")
