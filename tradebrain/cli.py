"""Command line: python -m tradebrain <command> ...  (add --json for machine-readable output)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import backtest, config, data, ipo, journal, levels, options, paper, plan, report, risk, scanner, searchtrends, trends
from . import indicators as ind
from . import timemachine as tm


def _out(args, obj, text: str):
    if getattr(args, "json", False):
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        print(text)


def _source(args, cfg: dict) -> str:
    if getattr(args, "demo", False):
        return "demo"
    if getattr(args, "csv", None):
        return f"csv:{args.csv}"
    src = getattr(args, "source", None) or cfg.get("data_source", "yahoo")
    return "auto" if src == "yahoo" else src


def _interval_range(args, cfg: dict) -> tuple[str, str]:
    interval = args.interval or cfg["default_interval"]
    return interval, args.range or (cfg["default_range"] if interval not in ("1d", "1wk") else "1y")


def _series(args, symbol: str, cfg: dict):
    try:
        return data.get_series(symbol, *_interval_range(args, cfg), _source(args, cfg), cfg["market"])
    except data.DataError as exc:
        sys.exit(f"✕ {exc}\n  Live data नहीं मिला। Offline practice के लिए --demo, अपनी file के लिए --csv PATH, "
                 "या broker data के लिए --source kite|upstox दें।")


def _series_many(args, symbols, cfg: dict) -> list:
    """Fetch several symbols; one failing symbol is reported and skipped, not fatal."""
    if getattr(args, "demo", False):
        return [_series(args, sym, cfg) for sym in symbols]
    out, failed = [], []
    for sym in symbols:
        try:
            out.append(data.get_series(sym, *_interval_range(args, cfg), _source(args, cfg), cfg["market"]))
        except data.DataError as exc:
            failed.append(sym)
            print(f"⚠ {sym} छोड़ा: {exc}", file=sys.stderr)
    if symbols and not out:
        sys.exit("✕ किसी भी symbol का live data नहीं मिला। Offline practice के लिए --demo, अपनी file के लिए --csv PATH, "
                 "या broker data के लिए --source kite|upstox दें।")
    if failed:
        print(f"⚠ {len(failed)} symbol छोड़े: {', '.join(failed)}. Watchlist में symbol सही करें "
              "(python -m tradebrain brain set watchlist …).", file=sys.stderr)
    return out


def _data_args(p):
    p.add_argument("--interval", help="1m 5m 15m 1h 1d … (default: brain config)")
    p.add_argument("--range", help="1d 5d 1mo 6mo 1y …")
    p.add_argument("--demo", action="store_true", help="synthetic offline data")
    p.add_argument("--csv", help="OHLCV CSV file instead of live data")
    p.add_argument("--source", choices=["yahoo", "kite", "upstox"], help="live data provider (default: brain data_source)")
    p.add_argument("--json", action="store_true")


def _money(cfg, x):
    return f"{config.currency_symbol(cfg)}{x:,.2f}"


# ---------------- commands ----------------

def cmd_scan(args, cfg):
    symbols = args.symbols or cfg.get("watchlist") or []
    if not symbols:
        sys.exit("Watchlist खाली है — symbols दें या brain/config.local.json में watchlist भरें।")
    rows = scanner.scan(_series_many(args, symbols, cfg))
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


def _live_prices(args, cfg, symbols) -> dict:
    """LTP from the broker if configured, else the last candle close."""
    src = _source(args, cfg)
    if src in ("kite", "upstox"):
        from . import broker

        try:
            return broker.ltp(src, symbols)
        except data.DataError as exc:
            print(f"⚠ broker LTP failed: {exc}", file=sys.stderr)
    out = {}
    for s in symbols:
        try:
            out[s] = data.get_series(s, "5m" if src != "demo" else "1d", "1d" if src != "demo" else "6mo", src, cfg["market"]).last.c
        except data.DataError as exc:
            print(f"⚠ {s}: {exc}", file=sys.stderr)
    return out


def _daily_bars(args, cfg, symbols) -> dict:
    """Completed-or-not daily candles as (date, o, h, l, c) per symbol, for paper.process_bars."""
    out = {}
    for sym in symbols:
        try:
            s = data.get_series(sym, "1d", "3mo", _source(args, cfg), cfg["market"])
        except data.DataError as exc:
            print(f"⚠ {sym}: daily data नहीं मिला ({exc}) — इसका order/stop check नहीं हुआ", file=sys.stderr)
            continue
        out[sym] = [(s.day(c), c.o, c.h, c.l, c.c) for c in s.candles]
    return out


def _paper_events_text(events) -> str:
    icon = {"triggered": "🔔", "filled": "✅", "skipped": "⏭", "expired": "⌛", "rejected": "⛔", "exit": "🏁"}
    lines = []
    for e in events:
        k = e["event"]
        if k == "triggered":
            lines.append(f"{icon[k]} {e['symbol']}: {e['day']} को close {e['close']} — trigger हुआ, अगले दिन limit order")
        elif k == "filled":
            lines.append(f"{icon[k]} {e['symbol']}: {e['day']} को {e['price']} पर fill — position खुली")
        elif k == "skipped":
            lines.append(f"{icon[k]} {e['symbol']}: skip — {e['why']}")
        elif k == "expired":
            lines.append(f"{icon[k]} {e['symbol']}: {e['day']} तक trigger नहीं हुआ — order expire")
        elif k == "rejected":
            lines.append(f"{icon[k]} {e['symbol']}: fill reject — {'; '.join(e['problems'])}")
        else:
            lines.append(f"{icon[k]} {e['symbol']}: exit {e['exit']} ({e['reason']}) · P&L {e['pnl']} · {e['r']}R")
    return "\n".join(lines) or "कोई नया event नहीं (pending orders इंतज़ार में, positions stop/target से दूर)।"


def cmd_paper(args, cfg):
    prices = dict(_kv_prices(args.prices))
    if args.action == "check" and (args.live or args.demo):
        ledger = paper.load(cfg)
        syms = sorted({o["symbol"] for o in ledger["pending"]} | {p["symbol"] for p in ledger["positions"]})
        events = paper.process_bars(cfg, _daily_bars(args, cfg, syms))
        remaining = [p["symbol"] for p in paper.load(cfg)["positions"]]
        live = _live_prices(args, cfg, remaining) if remaining else {}
        events += [{"event": "exit", "symbol": r["trade"]["symbol"], **{k: r["trade"][k] for k in ("exit", "reason", "pnl", "r")}}
                   for r in paper.check_exits(cfg, {**live, **prices}) if r.get("ok")]
        text = _paper_events_text(events)
        if args.demo:
            text += "\n\n⚠ DEMO data (synthetic) — ये fills/exits असली नहीं हैं"
        _out(args, events, text)
        return
    if args.live and args.action == "status":
        open_syms = [p["symbol"] for p in paper.load(cfg)["positions"]]
        prices = {**_live_prices(args, cfg, open_syms), **prices}
    if args.action == "order":
        if args.trigger is None or args.entry is None or args.stop is None:
            sys.exit("paper order SYMBOL --trigger CLOSE --entry LIMIT --stop S --target T --qty Q")
        res = paper.place_order(cfg, args.symbol, args.side, args.qty, args.trigger, args.entry, args.stop, args.target,
                                args.valid, args.setup or "", args.note or "")
    elif args.action == "cancel":
        res = paper.cancel_order(cfg, args.symbol)
    elif args.action == "open":
        res = paper.open_trade(cfg, args.symbol, args.side, args.qty, args.entry, args.stop, args.target, args.setup or "", args.note or "")
    elif args.action == "close":
        res = paper.close_trade(cfg, args.symbol, args.price, args.reason or "manual")
    elif args.action == "check":
        res = paper.check_exits(cfg, prices)
    elif args.action == "reset":
        paper.reset(cfg)
        res = {"ok": True, "msg": "paper ledger reset"}
    else:
        res = paper.status(cfg, prices)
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
    if args.action == "profile":
        path, created = config.init_profile()
        note = ("✓ बनाई (template से)" if created else "✓ पहले से है") + f": {path}\n  यह file git-ignored है — GitHub पर नहीं जाएगी।"
        _out(args, {"path": str(path), "created": created}, note)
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
        profile = config.profile_path()
        hint = ("" if profile.name == "profile.local.md" else
                "\nℹ Personal profile नहीं मिला — /trader-brain चलाएँ (यह brain/profile.local.md बनाएगा, git-ignored)।")
        _out(args, {"config": cfg, "problems": problems, "profile": str(profile)},
             json.dumps(cfg, indent=2, ensure_ascii=False) + "\n\n" +
             ("\n".join("⚠ " + p for p in problems) or "✓ Brain config ठीक है") + hint)
        return
    _out(args, cfg, json.dumps(cfg, indent=2, ensure_ascii=False))


def _daily(args):
    """Trend tools read daily bars unless the user asks otherwise."""
    if not args.interval:
        args.interval = "1d"
    if not args.range:
        args.range = "1y"
    return args


def _pct(x, d=1):
    return "—" if x is None else f"{x:+.{d}f}%"


def cmd_market(args, cfg):
    _daily(args)
    mkt = cfg["market"].upper()
    bench_sym = cfg.get("benchmark") or trends.BENCHMARK.get(mkt, "^NSEI")
    bench = _series(args, bench_sym, cfg)
    state = trends.trend_state(bench)
    stocks = [s for s in cfg.get("watchlist") or [] if not data.normalize_symbol(s, mkt).startswith("^")]  # breadth = stocks only
    wl = _series_many(args, stocks, cfg)
    br = trends.breadth(wl)
    vix = None
    if mkt == "IN" and not args.demo and not args.csv:
        try:
            vix = data.get_series("^INDIAVIX", "1d", "1mo", "auto", mkt).last.c
        except data.DataError:
            vix = None
    sectors = []
    if not args.no_sectors:
        sec_map = cfg.get("sectors") or (trends.SECTORS_IN if mkt == "IN" else trends.SECTORS_US)
        for name, sym in sec_map.items():
            try:
                ss = _series_soft(args, sym, cfg)
            except data.DataError:
                continue
            rs = trends.relative_strength(ss, bench)
            ts = trends.trend_state(ss)
            if "error" in rs or "error" in ts:
                continue
            sectors.append({"sector": name, "symbol": sym, **rs, "trend": ts["trend"], "ret_1m": ts["ret_1m"]})
        order = {"Leading": 0, "Improving": 1, "Weakening": 2, "Lagging": 3}
        sectors.sort(key=lambda x: (order[x["quadrant"]], -x["rs_ratio"]))
    regime = trends.market_regime(state, br if br.get("count") else None, vix)
    res = {"benchmark": state, "breadth": br, "vix": vix, "sectors": sectors, "regime": regime, "demo": bench.is_demo}

    lines = [("⚠ DEMO DATA\n" if bench.is_demo else "") + f"🌐 MARKET — {bench_sym}  {state['last']:,.2f}",
             f"Trend: {state['trend']} (score {state['score']}) · {state['regime']} · ADX {state['adx'] or 0:.0f}",
             f"Returns: 1W {_pct(state['ret_1w'])} · 1M {_pct(state['ret_1m'])} · 3M {_pct(state['ret_3m'])} · from 52W high {_pct(state['from_52w_high_pct'])}"]
    if vix is not None:
        lines.append(f"India VIX: {vix:.2f}")
    if br.get("count"):
        lines.append(f"Breadth ({br['count']} watchlist): A/D {br['advancers']}/{br['decliners']} · >EMA20 {br['pct_above_ema20']}% · "
                     f">EMA50 {br['pct_above_ema50']}% · 20D highs {br['new_highs_20']} / lows {br['new_lows_20']} → {br['mood']}")
    if sectors:
        lines.append("\nSector rotation (vs benchmark):")
        lines.append(f"  {'SECTOR':<13}{'QUADRANT':<11}{'RS':>7}{'MOM':>8}{'1M':>8}  TREND")
        for x in sectors:
            lines.append(f"  {x['sector']:<13}{x['quadrant']:<11}{x['rs_ratio']:>7.1f}{x['rs_momentum']:>8.1f}{_pct(x['ret_1m']):>8}  {x['trend']}")
    lines += ["", f"REGIME: {regime['verdict']} · bias {regime['bias']} · size {regime['position_size']}",
              "Setups: " + ", ".join(regime["preferred_setups"])] + [f"  • {n}" for n in regime["notes"]]
    if args.html:
        from pathlib import Path as _P
        _P(args.html).parent.mkdir(parents=True, exist_ok=True)
        _P(args.html).write_text(report.market_html(res), encoding="utf-8")
        lines.append(f"\nHTML report: {args.html}")
    _out(args, res, "\n".join(lines))


def _series_soft(args, symbol, cfg):
    """Like _series but raises instead of exiting (one bad sector shouldn't kill the report)."""
    return data.get_series(symbol, args.interval, args.range, _source(args, cfg), cfg["market"])


def cmd_trend(args, cfg):
    _daily(args)
    symbols = args.symbols or cfg.get("watchlist") or []
    bench_sym = cfg.get("benchmark") or trends.BENCHMARK.get(cfg["market"].upper(), "^NSEI")
    bench = _series(args, bench_sym, cfg)
    states = []
    for s in _series_many(args, symbols, cfg):
        st = trends.trend_state(s)
        if "error" not in st:
            rs = trends.relative_strength(s, bench)
            if "error" not in rs:  # missing RS shouldn't drop the stock from the ranking
                st.update({k: v for k, v in rs.items() if k != "symbol"})
        states.append(st)
    ranked = trends.rank_momentum(states)
    lines = [f"{'SYMBOL':<14}{'TREND':<18}{'1M':>8}{'3M':>8}{'52WH':>8}{'ADX':>5}  {'RS QUAD':<10} REGIME"]
    for r in ranked:
        lines.append(f"{r['symbol']:<14}{r['trend']:<18}{_pct(r['ret_1m']):>8}{_pct(r['ret_3m']):>8}{_pct(r['from_52w_high_pct'], 0):>8}"
                     f"{(r['adx'] or 0):>5.0f}  {r.get('quadrant', '—'):<10} {r['regime']}")
    if any(r.get("demo") for r in ranked):
        lines.append("\n⚠ DEMO data (synthetic)")
    _out(args, ranked, "\n".join(lines))


def cmd_buzz(args, cfg):
    _daily(args)
    symbols = args.symbols or cfg.get("watchlist") or []
    rows = []
    for s in _series_many(args, symbols, cfg):
        va = searchtrends.volume_attention(s)
        if "error" in va:
            rows.append(va)
            continue
        st = trends.trend_state(s)
        r = ind.rsi(s.closes)[-1]
        va.update({"trend": st.get("trend"), "rsi": r, **searchtrends.attention_vs_price(None, va, st, r)})
        rows.append(va)
    rows.sort(key=lambda x: -(x.get("rvol") or 0))
    lines = [f"{'SYMBOL':<14}{'RVOL':>6}{'RVOL5':>7}{'CHG%':>7}  {'ATTENTION':<10}{'TREND':<18}READ"]
    for r in rows:
        if "error" in r:
            lines.append(f"{r['symbol']:<14} {r['error']}")
            continue
        lines.append(f"{r['symbol']:<14}{r['rvol']:>6.2f}{r['rvol_5']:>7.2f}{r['change_pct']:>7.2f}  {r['attention']:<10}{r['trend']:<18}{r['read']}")
    if any(r.get("demo") for r in rows):
        lines.append("\n⚠ DEMO data (synthetic)")
    lines.append("Search buzz (Google Trends) के लिए: python -m tradebrain search --csv multiTimeline.csv")
    _out(args, rows, "\n".join(lines))


def cmd_search(args, cfg):
    res = {}
    lines = []
    if args.csv:
        try:
            parsed = searchtrends.parse_interest_csv(open(args.csv, encoding="utf-8-sig").read())
        except (OSError, searchtrends.TrendsError) as exc:
            sys.exit(f"✕ {exc}")
        rows = searchtrends.analyze_interest(parsed)
        res["interest"] = rows
        lines.append(f"🔎 Search interest ({len(parsed['dates'])} points, {parsed['dates'][0]} → {parsed['dates'][-1]}{', ' + parsed['geo'] if parsed['geo'] else ''})")
        for r in rows:
            lines.append(f"  {r['term']:<24} {r['sparkline']}  now {r['latest']:>5.0f} · z {r['z_score']:+.1f} · mom {r['momentum_pct']:+.0f}% · "
                         f"{r['pct_of_peak']:.0f}% of peak → {r['phase']}")
            lines.append(f"  {'':<24} {r['hint']}")
        if args.symbol and rows:
            pargs = _daily(argparse.Namespace(**{**vars(args), "csv": None}))  # --csv here is the Trends file, not prices
            s = _series(pargs, args.symbol, cfg)
            st = trends.trend_state(s)
            va = searchtrends.volume_attention(s)
            rsi_now = ind.rsi(s.closes)[-1]
            want = (args.term or args.symbol).lower()
            pick = next((r for r in rows if r["term"].lower() == want), None) or next(
                (r for r in rows if want in r["term"].lower() or r["term"].lower() in want), rows[0])
            combo = searchtrends.attention_vs_price(pick["phase"], va if "error" not in va else None, st, rsi_now)
            res["vs_price"] = {"symbol": s.symbol, "term": pick["term"], "trend": st.get("trend"), "rsi": rsi_now, **combo}
            lines.append(f"\n{s.symbol}: price {st.get('trend')} · RSI {rsi_now or 0:.0f} · buzz '{pick['term']}' {pick['phase']}"
                         f"\n→ {combo['read']}: {combo['action']}" + ("  ⚠ DEMO price data" if s.is_demo else ""))
    if args.related:
        try:
            rel = searchtrends.parse_related_csv(open(args.related, encoding="utf-8-sig").read())
        except OSError as exc:
            sys.exit(f"✕ {exc}")
        res["related"] = rel
        lines.append("\n🚀 Rising searches:")
        lines += [f"  {x['query']:<40} {x['label']}" for x in rel["rising"][:15]] or ["  —"]
        lines.append("🏆 Top searches:")
        lines += [f"  {x['query']:<40} {x['label']}" for x in rel["top"][:10]] or ["  —"]
    if not res:
        sys.exit("Google Trends CSV दें: --csv multiTimeline.csv और/या --related relatedQueries.csv\n"
                 "(trends.google.com → Explore → chart के ऊपर ⬇ download)")
    _out(args, res, "\n".join(lines))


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
    p.add_argument("action", choices=["status", "open", "order", "cancel", "close", "check", "reset"])
    p.add_argument("symbol", nargs="?")
    p.add_argument("--side", choices=["long", "short"], default="long")
    p.add_argument("--qty", type=int, default=0)
    p.add_argument("--entry", type=float)
    p.add_argument("--stop", type=float)
    p.add_argument("--target", type=float)
    p.add_argument("--price", type=float, help="exit price for close")
    p.add_argument("--trigger", type=float, help="order: daily CLOSE above (long) / below (short) this arms the order")
    p.add_argument("--valid", type=int, default=10, help="order: trading days to wait for the trigger (default 10)")
    p.add_argument("--reason")
    p.add_argument("--setup")
    p.add_argument("--note")
    p.add_argument("--prices", nargs="*", help="SYMBOL=price pairs for status/check")
    p.add_argument("--live", action="store_true",
                   help="check: replay daily candles (orders + stop/target on high/low) then live price; status: mark at live price")
    p.add_argument("--source", choices=["yahoo", "kite", "upstox"])
    p.add_argument("--demo", action="store_true")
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
    p.add_argument("--iv", type=float, help="implied vol %%")
    p.add_argument("--premium", type=float)
    p.add_argument("--kind", choices=["call", "put"], default="call")
    p.add_argument("--rate", type=float, default=6.5)
    p.add_argument("--legs", help="'+1 call 24000 @120, -1 call 24200 @60'")
    p.add_argument("--lot", type=int, default=1)
    p.add_argument("--width", type=float, default=10, help="± %% range around spot for payoff")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_options)

    p = sub.add_parser("ipo", help="score IPOs from docs/data/ipos.json")
    p.add_argument("--active", action="store_true", help="only open/upcoming")
    p.add_argument("--file")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_ipo)

    p = sub.add_parser("brain", help="show / check / set brain config")
    p.add_argument("action", choices=["show", "check", "set", "profile"], nargs="?", default="show")
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_brain)

    p = sub.add_parser("market", help="market trend dashboard: index trend, breadth, sector rotation, regime")
    p.add_argument("--no-sectors", action="store_true")
    p.add_argument("--html", help="write a visual HTML market report")
    _data_args(p)
    p.set_defaults(fn=cmd_market)

    p = sub.add_parser("trend", help="trend state + relative strength + momentum rank")
    p.add_argument("symbols", nargs="*")
    _data_args(p)
    p.set_defaults(fn=cmd_trend)

    p = sub.add_parser("buzz", help="volume attention (RVOL) leaders + attention-vs-price read")
    p.add_argument("symbols", nargs="*")
    _data_args(p)
    p.set_defaults(fn=cmd_buzz)

    p = sub.add_parser("search", help="analyse Google Trends CSV exports (interest over time, related queries)")
    p.add_argument("--csv", help="multiTimeline.csv (interest over time)")
    p.add_argument("--related", help="relatedQueries.csv")
    p.add_argument("--symbol", help="compare a search term with this stock's price")
    p.add_argument("--term", help="which search term to compare (default: one matching the symbol, else the hottest)")
    p.add_argument("--interval")
    p.add_argument("--range")
    p.add_argument("--demo", action="store_true", help="demo price data for --symbol")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_search)

    from . import cli_extra
    cli_extra.register(sub, _data_args)
    return ap


def main(argv=None):
    # Windows consoles default to cp1252, which cannot print Hindi text or symbols like ✓.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass
    args = build_parser().parse_args(argv)
    cfg = config.load()
    if args.cmd == "paper" and args.action in ("open", "order", "cancel", "close") and not args.symbol:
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
