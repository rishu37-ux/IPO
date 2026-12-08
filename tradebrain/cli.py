"""Command line: python -m tradebrain <command> ...  (add --json for machine-readable output)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import backtest, config, data, ipo, journal, levels, options, paper, plan, report, risk, scanner
from . import timemachine as tm


def _out(args, obj, text: str):
    if getattr(args, "json", False):
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        print(text)


def _series(args, symbol: str, cfg: dict):
    source = "demo" if args.demo else f"csv:{args.csv}" if args.csv else "auto"
    interval = args.interval or cfg["default_interval"]
    range_ = args.range or (cfg["default_range"] if interval not in ("1d", "1wk") else "1y")
    try:
        return data.get_series(symbol, interval, range_, source, cfg["market"])
    except data.DataError as exc:
        sys.exit(f"✕ {exc}\n  Live data नहीं मिला। Offline practice के लिए --demo, या अपनी file के लिए --csv PATH दें।")


def _data_args(p):
    p.add_argument("--interval", help="1m 5m 15m 1h 1d … (default: brain config)")
    p.add_argument("--range", help="1d 5d 1mo 6mo 1y …")
    p.add_argument("--demo", action="store_true", help="synthetic offline data")
    p.add_argument("--csv", help="OHLCV CSV file instead of live data")
    p.add_argument("--json", action="store_true")


def _money(cfg, x):
    return f"{config.currency_symbol(cfg)}{x:,.2f}"


# ---------------- commands ----------------

def cmd_scan(args, cfg):
    symbols = args.symbols or cfg.get("watchlist") or []
    if not symbols:
        sys.exit("Watchlist खाली है — symbols दें या brain/config.local.json में watchlist भरें।")
    rows = scanner.scan([_series(args, s, cfg) for s in symbols])
    lines = [f"{'SYMBOL':<14}{'LAST':>11}{'CHG%':>7}{'RSI':>6}{'SCORE':>7}  BIAS     SIGNALS"]
    for r in rows:
        if "error" in r:
            lines.append(f"{r['symbol']:<14} {r['error']}")
            continue
        lines.append(f"{r['symbol']:<14}{r['last']:>11,.2f}{r['change_pct']:>7.2f}{(r['rsi'] or 0):>6.0f}{r['score']:>7.1f}  {r['bias']:<8} "
                     + ", ".join(r["signals"]))
    if any(r.get("demo") for r in rows):
        lines.append("\n⚠ DEMO data (synthetic)")
    _out(args, rows, "\n".join(lines))


def cmd_levels(args, cfg):
    s = _series(args, args.symbol, cfg)
    lv = levels.summary(s)
    p, c = lv["pivots"], lv["cpr"]
    text = [f"{s.symbol} last {lv['last']:,.2f}  (pivots from {lv['pivot_from']})",
            "Pivots: " + "  ".join(f"{k} {p[k]:,.2f}" for k in ("S3", "S2", "S1", "P", "R1", "R2", "R3")),
            f"CPR: BC {c['BC']:,.2f}  P {c['P']:,.2f}  TC {c['TC']:,.2f}  width {c['width_pct']:.2f}% → {c['type']}",
            f"Prev day: H {lv['prev_day']['high']:,.2f}  L {lv['prev_day']['low']:,.2f}  C {lv['prev_day']['close']:,.2f}",
            "Swing levels:"]
    text += [f"  {x['price']:>10,.2f}  {x['kind']:<10} touches {x['touches']}" for x in lv["swing_levels"]]
    _out(args, lv, "\n".join(text))


def _plan_text(pl, cfg):
    o, s = pl["odds"], pl["size"]
    lines = [f"{'⚠ DEMO DATA  ' if pl['demo'] else ''}{pl['symbol']} {pl['side'].upper()} · {pl['interval']} · as of {pl['as_of']}",
             f"DECISION: {pl['decision']}", "",
             f"Entry  {_money(cfg, pl['entry'])}", f"Stop   {_money(cfg, pl['stop'])}",
             f"Target {_money(cfg, pl['target'])}" + (f"   (T1 partial {_money(cfg, pl['t1'])})" if pl["t1"] else ""),
             f"R:R {pl['reward_risk']}  ·  Qty {s['qty']}  ·  Max loss {_money(cfg, s['max_loss'])}  ·  Capital used {s['capital_used_pct']}%",
             f"Time Machine ({o['runs']:,} replays, {o['horizon']} bars): target {o['p_target'] * 100:.1f}% · stop {o['p_stop'] * 100:.1f}% · "
             f"neither {o['p_neither'] * 100:.1f}% · expected {o['expected_r']:+.2f}R → {pl['odds_verdict']}", "", "Checklist:"]
    for c in pl["checks"]:
        mark = "✓" if c["ok"] else "?" if c["ok"] is None else "✕"
        lines.append(f"  {mark} {c['step']:<7} {c['msg']}")
    if pl["notes"]:
        lines += ["", "Notes:"] + [f"  • {n}" for n in pl["notes"]]
    return "\n".join(lines)


def cmd_plan(args, cfg):
    s = _series(args, args.symbol, cfg)
    pl = plan.build(s, cfg, args.side, args.entry, args.stop, args.target, args.runs, args.horizon, args.lot)
    text = _plan_text(pl, cfg)
    if args.html:
        Path(args.html).parent.mkdir(parents=True, exist_ok=True)
        Path(args.html).write_text(report.plan_html(s, pl, config.currency_symbol(cfg)), encoding="utf-8")
        text += f"\n\nHTML report: {args.html}"
    _out(args, {k: v for k, v in pl.items() if not k.startswith("_")}, text)


def cmd_odds(args, cfg):
    s = _series(args, args.symbol, cfg)
    sim = tm.simulate(s.closes, args.entry, args.stop, args.target, args.horizon, args.runs, drift=args.drift)
    res = {k: v for k, v in sim.items() if k not in ("fan", "paths")}
    res["verdict"] = tm.verdict(sim)
    text = (f"{s.symbol}: {sim['runs']:,} replays × {sim['horizon']} bars (drift={args.drift})\n"
            f"Target first {sim['p_target'] * 100:.1f}% · Stop first {sim['p_stop'] * 100:.1f}% · Neither {sim['p_neither'] * 100:.1f}%\n"
            f"R:R {sim['reward_risk']:.2f} · break-even win rate {sim['breakeven_win_rate'] * 100:.1f}% · expected {sim['expected_r']:+.2f}R → {res['verdict']}")
    _out(args, res, text)


def cmd_size(args, cfg):
    r = risk.position_size(cfg, args.entry, args.stop, args.lot)
    text = (f"{r['side'].upper()} qty {r['qty']:,} (lot {r['lot_size']}) · risk/share {r['risk_per_share']} · "
            f"risk budget {_money(cfg, r['risk_budget'])} · max loss incl. charges {_money(cfg, r['max_loss'])} · "
            f"position {_money(cfg, r['position_value'])} ({r['capital_used_pct']}% of capital, capped by {r['capped_by']})")
    _out(args, r, text)


def cmd_charges(args, cfg):
    c = risk.charges(args.buy * args.qty, args.sell * args.qty, args.preset or cfg.get("charges", "india_intraday"), cfg.get("charge_rates"))
    gross = (args.sell - args.buy) * args.qty
    c["gross"] = round(gross, 2)
    c["net"] = round(gross - c["total"], 2)
    _out(args, c, "  ".join(f"{k}: {v:,.2f}" for k, v in c.items()))


def cmd_paper(args, cfg):
    if args.action == "open":
        res = paper.open_trade(cfg, args.symbol, args.side, args.qty, args.entry, args.stop, args.target, args.setup or "", args.note or "")
    elif args.action == "close":
        res = paper.close_trade(cfg, args.symbol, args.price, args.reason or "manual")
    elif args.action == "check":
        res = paper.check_exits(cfg, dict(_kv_prices(args.prices)))
    elif args.action == "reset":
        paper.reset(cfg)
        res = {"ok": True, "msg": "paper ledger reset"}
    else:
        res = paper.status(cfg, dict(_kv_prices(args.prices)))
    _out(args, res, json.dumps(res, indent=2, ensure_ascii=False, default=str))


def _kv_prices(items):
    for it in items or []:
        k, v = it.split("=")
        yield k.upper(), float(v)


def cmd_journal(args, cfg):
    if args.action == "add":
        entry = {"symbol": args.symbol, "side": args.side, "setup": args.setup, "pnl": args.pnl, "r": args.r,
                 "emotion": args.emotion, "mistakes": [m.strip() for m in (args.mistakes or "").split(",") if m.strip()], "note": args.note}
        res = journal.add({k: v for k, v in entry.items() if v not in (None, "", [])})
    elif args.action == "lesson":
        res = {"saved_to": str(journal.add_lesson(args.text, args.tag))}
    else:
        res = journal.stats(journal.read_all())
    _out(args, res, json.dumps(res, indent=2, ensure_ascii=False))


def cmd_backtest(args, cfg):
    s = _series(args, args.symbol, cfg)
    kw = dict(stop_atr=args.stop_atr, target_r=args.target_r, max_bars=args.max_bars)
    rows = backtest.compare(s, **kw) if args.strategy == "all" else [backtest.run(s, args.strategy, **kw)]
    lines = [f"{s.symbol} · {s.interval} · {len(s.candles)} bars{'  ⚠ DEMO' if s.is_demo else ''}",
             f"{'STRATEGY':<15}{'TRADES':>7}{'WIN%':>7}{'EXP R':>8}{'TOTAL R':>9}{'PF':>6}{'MAX DD R':>10}"]
    for r in rows:
        lines.append(f"{r['strategy']:<15}{r['trades']:>7}{r['win_rate']:>7}{r['expectancy_r']:>8}{r['total_r']:>9}{str(r['profit_factor']):>6}{r['max_drawdown_r']:>10}")
    _out(args, rows, "\n".join(lines))


def cmd_options(args, cfg):
    if args.action == "price":
        res = options.bs(args.spot, args.strike, args.days, args.iv, args.kind, args.rate)
        text = "  ".join(f"{k}: {v:,.4f}" for k, v in res.items())
    elif args.action == "iv":
        iv = options.implied_vol(args.premium, args.spot, args.strike, args.days, args.kind, args.rate)
        res = {"iv_pct": iv}
        text = f"Implied volatility: {iv:.2f}%" if iv else "IV नहीं निकल पाई (premium check करें)"
    else:
        legs = options.parse_legs(args.legs)
        for leg in legs:
            leg["qty"] *= args.lot
        centre = args.spot
        res = options.payoff(legs, (centre * (1 - args.width / 100), centre * (1 + args.width / 100)))
        text = f"Breakevens: {res['breakevens']}  Max profit: {res['max_profit']}  Max loss: {res['max_loss']}"
        if not args.json:
            res = {k: v for k, v in res.items() if k != "curve"}
    _out(args, res, text)


def cmd_ipo(args, cfg):
    res = ipo.analyze_all(args.file, only_active=args.active)
    lines = ["⚠ DEMO IPO data — docs/data/ipos.json update करें" if res["demo"] else f"Data updated {res['updatedAt']}"]
    for r in res["ipos"]:
        g = "—" if r["est_gain_pct"] is None else f"{r['est_gain_pct']:+.1f}%"
        a = "" if r["allotment_chance_pct"] is None else f" · allotment ~{r['allotment_chance_pct']}%"
        lines.append(f"[{r['score']:>3}] {r['name']:<34} {r['status']:<9} gain {g:>7}  → {r['call']}{a}")
        lines += [f"        • {x}" for x in r["reasons"]]
    _out(args, res, "\n".join(lines))


def cmd_brain(args, cfg):
    if args.action == "set":
        val = args.value
        try:
            val = json.loads(val)
        except (json.JSONDecodeError, TypeError):
            pass
        path = config.save_local({args.key: val})
        _out(args, {"saved": str(path), args.key: val}, f"Saved {args.key} = {val!r} → {path}")
        return
    if args.action == "check":
        problems = []
        if cfg["risk_per_trade_pct"] > 2:
            problems.append("risk_per_trade_pct 2% से ज़्यादा है — बहुत aggressive")
        if cfg["min_reward_risk"] < 1.5:
            problems.append("min_reward_risk 1.5 से कम है")
        if cfg["mode"] != "paper":
            problems.append("mode 'paper' नहीं है — पहले कम से कम 30 paper trades करें")
        if not cfg.get("watchlist"):
            problems.append("watchlist खाली है")
        _out(args, {"config": cfg, "problems": problems}, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n\n" +
             ("\n".join("⚠ " + p for p in problems) or "✓ Brain config ठीक है"))
        return
    _out(args, cfg, json.dumps(cfg, indent=2, ensure_ascii=False))


# ---------------- parser ----------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="tradebrain", description="Day-trading toolkit (paper trading first). Not financial advice.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("scan", help="chart scanner on symbols / watchlist")
    p.add_argument("symbols", nargs="*")
    _data_args(p)
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser("levels", help="pivots, CPR, swing support/resistance")
    p.add_argument("symbol")
    _data_args(p)
    p.set_defaults(fn=cmd_levels)

    p = sub.add_parser("plan", help="full trade plan: setup → entry → target → stop → size → odds")
    p.add_argument("symbol")
    p.add_argument("--side", choices=["auto", "long", "short"], default="auto")
    p.add_argument("--entry", type=float)
    p.add_argument("--stop", type=float)
    p.add_argument("--target", type=float)
    p.add_argument("--runs", type=int, default=10000)
    p.add_argument("--horizon", type=int)
    p.add_argument("--lot", type=int, default=1, help="lot size (F&O / SME)")
    p.add_argument("--html", help="write a visual HTML report here")
    _data_args(p)
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser("odds", help="Time Machine Monte Carlo odds for a given entry/stop/target")
    p.add_argument("symbol")
    p.add_argument("--entry", type=float, required=True)
    p.add_argument("--stop", type=float, required=True)
    p.add_argument("--target", type=float, required=True)
    p.add_argument("--runs", type=int, default=10000)
    p.add_argument("--horizon", type=int, default=60)
    p.add_argument("--drift", choices=["none", "hist"], default="none")
    _data_args(p)
    p.set_defaults(fn=cmd_odds)

    p = sub.add_parser("size", help="position size from brain risk rules")
    p.add_argument("--entry", type=float, required=True)
    p.add_argument("--stop", type=float, required=True)
    p.add_argument("--lot", type=int, default=1)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_size)

    p = sub.add_parser("charges", help="estimate brokerage + taxes for a round trip")
    p.add_argument("--buy", type=float, required=True)
    p.add_argument("--sell", type=float, required=True)
    p.add_argument("--qty", type=int, required=True)
    p.add_argument("--preset", choices=list(risk.PRESETS))
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_charges)

    p = sub.add_parser("paper", help="paper trading ledger")
    p.add_argument("action", choices=["status", "open", "close", "check", "reset"])
    p.add_argument("symbol", nargs="?")
    p.add_argument("--side", choices=["long", "short"], default="long")
    p.add_argument("--qty", type=int, default=0)
    p.add_argument("--entry", type=float)
    p.add_argument("--stop", type=float)
    p.add_argument("--target", type=float)
    p.add_argument("--price", type=float, help="exit price for close")
    p.add_argument("--reason")
    p.add_argument("--setup")
    p.add_argument("--note")
    p.add_argument("--prices", nargs="*", help="SYMBOL=price pairs for status/check")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_paper)

    p = sub.add_parser("journal", help="trade journal, stats, lessons")
    p.add_argument("action", choices=["stats", "add", "lesson"])
    p.add_argument("--symbol")
    p.add_argument("--side")
    p.add_argument("--setup")
    p.add_argument("--pnl", type=float)
    p.add_argument("--r", type=float)
    p.add_argument("--emotion")
    p.add_argument("--mistakes", help="comma separated")
    p.add_argument("--note")
    p.add_argument("--text", help="lesson text")
    p.add_argument("--tag", default="general")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_journal)

    p = sub.add_parser("backtest", help="backtest built-in strategies")
    p.add_argument("symbol")
    p.add_argument("--strategy", default="all", choices=["all", *backtest.STRATEGIES])
    p.add_argument("--stop-atr", type=float, default=1.5)
    p.add_argument("--target-r", type=float, default=2.0)
    p.add_argument("--max-bars", type=int, default=50)
    _data_args(p)
    p.set_defaults(fn=cmd_backtest)

    p = sub.add_parser("options", help="Black-Scholes price/Greeks, IV, strategy payoff")
    p.add_argument("action", choices=["price", "iv", "payoff"])
    p.add_argument("--spot", type=float, required=True)
    p.add_argument("--strike", type=float)
    p.add_argument("--days", type=float)
    p.add_argument("--iv", type=float, help="implied vol %")
    p.add_argument("--premium", type=float)
    p.add_argument("--kind", choices=["call", "put"], default="call")
    p.add_argument("--rate", type=float, default=6.5)
    p.add_argument("--legs", help="'+1 call 24000 @120, -1 call 24200 @60'")
    p.add_argument("--lot", type=int, default=1)
    p.add_argument("--width", type=float, default=10, help="± % range around spot for payoff")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_options)

    p = sub.add_parser("ipo", help="score IPOs from docs/data/ipos.json")
    p.add_argument("--active", action="store_true", help="only open/upcoming")
    p.add_argument("--file")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_ipo)

    p = sub.add_parser("brain", help="show / check / set brain config")
    p.add_argument("action", choices=["show", "check", "set"], nargs="?", default="show")
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_brain)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    cfg = config.load()
    if args.cmd == "paper" and args.action in ("open", "close") and not args.symbol:
        sys.exit("symbol (या position id) दें")
    if args.cmd == "paper" and args.action == "open" and (args.entry is None or args.stop is None):
        sys.exit("paper open के लिए --entry और --stop ज़रूरी हैं")
    if args.cmd == "paper" and args.action == "close" and args.price is None:
        sys.exit("paper close के लिए --price दें")
    if args.cmd == "brain" and args.action == "set" and (args.key is None or args.value is None):
        sys.exit("brain set KEY VALUE")
    args.fn(args, cfg)


if __name__ == "__main__":
    main()
