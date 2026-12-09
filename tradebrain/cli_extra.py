"""Extra CLI commands: alerts, brief, broker, chain, flows, delivery, publish, optimize."""

from __future__ import annotations

import json
import sys
import time

from . import alerts, brief, config, data, notify


def _cli():
    from . import cli  # late import: cli imports this module

    return cli


def _get_series_fn(args, cfg):
    cli = _cli()

    def get(symbol, interval):
        a = type("A", (), {})()
        a.demo, a.csv, a.interval = getattr(args, "demo", False), None, interval
        a.range = "5d" if interval not in ("1d", "1wk") else "6mo"
        a.source = getattr(args, "source", None)
        return cli._series_soft(a, symbol, cfg)

    return get


# ---------------- alerts ----------------

def cmd_alert(args, cfg):
    cli = _cli()
    if args.action == "add":
        if not args.symbol:
            sys.exit("alert add SYMBOL (या IPO का नाम) --above/--below/...")
        specs = [(k, getattr(args, k)) for k in ("above", "below", "change_above", "change_below", "rsi_above", "rsi_below", "rvol",
                                                 "gmp_above", "gmp_below", "gain_above") if getattr(args, k) is not None]
        specs += [(k, None) for k in ("breakout", "breakdown") if getattr(args, k)]
        if not specs:
            sys.exit("कम से कम एक condition दें: --above 1500, --rsi-below 30, --breakout, --gmp-above 50 …")
        try:
            made = [alerts.add(args.symbol, k, v, args.note or "", args.repeat, args.interval or "1d") for k, v in specs]
        except ValueError as exc:
            sys.exit(f"✕ {exc}")
        cli._out(args, made, "\n".join("✓ " + alerts.describe(a) for a in made))
    elif args.action == "list":
        items = alerts.load()
        text = "\n".join(("🟢 " if a["active"] else "⚪ ") + alerts.describe(a) + (f"  (fired {a['triggered_at']})" if a["triggered_at"] else "")
                         for a in items) or "कोई alert नहीं"
        cli._out(args, items, text)
    elif args.action == "remove":
        if not args.symbol or not args.symbol.isdigit():
            sys.exit("alert remove ID")
        ok = alerts.remove(int(args.symbol))
        cli._out(args, {"removed": ok}, "✓ removed" if ok else "✕ ID नहीं मिला")
    elif args.action == "test":
        res = notify.send("🔔 TradeBrain test", "यह test message है — alerts ठीक से जुड़े हैं।", dry_run=args.dry_run)
        cli._out(args, res, json.dumps(res, ensure_ascii=False))
    else:  # check
        get = _get_series_fn(args, cfg)
        rounds = 0
        while True:
            res = alerts.check(get)
            rounds += 1
            lines = [f"[{time.strftime('%H:%M:%S')}] triggered {len(res['triggered'])} · pending {len(res['pending'])} · errors {len(res['errors'])}"]
            lines += [f"  🔔 {t['alert']} → {t['now']}" for t in res["triggered"]]
            if args.verbose:
                lines += [f"  … {p['alert']} → {p['now']}" for p in res["pending"]]
            lines += [f"  ✕ {e['alert']}: {e['error']}" for e in res["errors"]]
            if res["triggered"] and args.notify:
                res["sent"] = notify.send("🔔 TradeBrain alerts", alerts.format_message(res), dry_run=args.dry_run)
                lines.append(f"  sent: {res['sent']}")
            cli._out(args, res, "\n".join(lines))
            if not args.loop or (args.max_rounds and rounds >= args.max_rounds):
                break
            if not any(a["active"] for a in alerts.load()):
                print("सभी alerts fire हो चुके — loop बंद")
                break
            time.sleep(args.loop)


# ---------------- brief ----------------

def cmd_brief(args, cfg):
    from pathlib import Path

    b = brief.build(cfg, _get_series_fn(args, cfg), sectors=not args.no_sectors)
    text = brief.to_text(b)
    for path, render in ((args.html, brief.to_html), (args.md, brief.to_markdown)):
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(render(b), encoding="utf-8")
    if args.send:
        b["sent"] = notify.send(f"☀️ Pre-market brief {b['date']}", text, brief.to_html(b), dry_run=args.dry_run)
        text += f"\n\nsent: {b['sent']}"
    _cli()._out(args, b, text)


# ---------------- broker ----------------

def cmd_broker(args, cfg):
    from . import broker

    cli = _cli()
    try:
        if args.action == "status":
            st = broker.status()
            st["data_source"] = cfg.get("data_source", "yahoo")
            text = (f"data_source (brain): {st['data_source']}\n"
                    f"Kite:   api_key {'✓' if st['kite']['api_key'] else '✕'} · access_token {'✓' if st['kite']['access_token'] else '✕'}\n"
                    f"Upstox: access_token {'✓' if st['upstox']['access_token'] else '✕'}\n"
                    "Switch: python -m tradebrain brain set data_source kite|upstox|yahoo")
            res = st
        elif args.action == "ltp":
            res = broker.ltp(args.broker, args.symbols or cfg.get("watchlist", []))
            text = "\n".join(f"{k:<14}{v:>12,.2f}" for k, v in res.items())
        elif args.action == "login-url":
            res = {"url": broker.kite_login_url() if args.broker == "kite" else broker.upstox_login_url()}
            text = f"इस link पर login करें:\n{res['url']}\nफिर redirect URL से {'request_token' if args.broker == 'kite' else 'code'} copy करके `broker token` चलाएँ।"
        else:  # token
            if not args.code:
                sys.exit("--code दें (Kite: request_token, Upstox: code)")
            tok = broker.kite_create_token(args.code) if args.broker == "kite" else broker.upstox_create_token(args.code)
            var = "KITE_ACCESS_TOKEN" if args.broker == "kite" else "UPSTOX_ACCESS_TOKEN"
            res = {"env": var}
            text = (f"✓ Token बन गया। अपने terminal में set करें (repo में कभी commit न करें):\nexport {var}={tok}\n"
                    "Token रोज़ expire होता है — हर सुबह दोबारा बनाएँ।")
    except data.DataError as exc:
        sys.exit(f"✕ {exc}")
    cli._out(args, res, text)


# ---------------- option chain ----------------

def cmd_chain(args, cfg):
    from . import optionchain as oc

    source = "demo" if args.demo else f"csv:{args.csv}" if args.csv else args.source
    try:
        chain = oc.get_chain(args.symbol, source, args.expiry, args.spot)
    except (data.DataError, OSError, KeyError, ValueError) as exc:
        sys.exit(f"✕ {exc}")
    a = oc.analyze(chain, args.strikes)
    f = lambda x: f"{x / 1000:,.0f}k" if abs(x) >= 1000 else f"{x:,.0f}"
    lines = [("⚠ DEMO option chain\n" if a["demo"] else "") +
             f"⛓ {a['underlying']} spot {a['spot']:,.2f} · expiry {a['expiry'] or '—'} · source {a['source']}",
             f"PCR {a['pcr_oi']} (Δ-OI PCR {a['pcr_chg_oi']}) · Max pain {a['max_pain']:,.0f} · ATM IV {a['atm_iv']} · skew {a['iv_skew']}",
             f"OI walls: resistance {a['resistance']:,.0f} (CE) · support {a['support']:,.0f} (PE)",
             f"ATM straddle {a['atm_straddle']} → expected range {a['expected_range'][0]:,.0f} – {a['expected_range'][1]:,.0f}",
             f"Fresh OI adds: CE {', '.join(f'{x:,.0f}' for x in a['top_call_oi_adds'])} · PE {', '.join(f'{x:,.0f}' for x in a['top_put_oi_adds'])}",
             "",
             f"{'CE buildup':<16}{'CE ΔOI':>8}{'CE OI':>8}{'CE LTP':>9} | {'STRIKE':^9} | {'PE LTP':<9}{'PE OI':>8}{'PE ΔOI':>8}  PE buildup"]
    for r in a["table"]:
        mark = "◀" if r["atm"] else " "
        lines.append(f"{r['ce_buildup']:<16}{f(r['ce_chg_oi']):>8}{f(r['ce_oi']):>8}{r['ce_ltp']:>9.2f} | {r['strike']:>8,.0f}{mark}| "
                     f"{r['pe_ltp']:<9.2f}{f(r['pe_oi']):>8}{f(r['pe_chg_oi']):>8}  {r['pe_buildup']}")
    lines += ["", f"BIAS: {a['bias']}"] + [f"  • {x}" for x in a["reads"]]
    _cli()._out(args, a, "\n".join(lines))


# ---------------- flows / delivery ----------------

def cmd_flows(args, cfg):
    from . import flows as fl

    cli = _cli()
    if args.action == "fetch":
        try:
            rec = fl.fetch_fii_dii()
        except data.DataError as exc:
            sys.exit(f"✕ {exc}\n  हाथ से जोड़ें: python -m tradebrain flows add --date YYYY-MM-DD --fii -1234.5 --dii 987.6")
        fl.upsert(rec)
    elif args.action == "add":
        if args.fii is None or args.dii is None:
            sys.exit("--fii और --dii (₹ crore, net) दें")
        fl.upsert({"date": args.date or __import__("datetime").date.today().isoformat(), "fii_net": args.fii, "dii_net": args.dii})
    elif args.action == "demo":
        fl.save_flows(fl.demo_flows(), demo=True)
    rows = fl.load_flows()
    a = fl.analyze_flows(rows)
    demo = fl._file_meta().get("demo")
    lines = [("⚠ DEMO flows (synthetic)\n" if demo else "") + "💰 FII / DII (cash, ₹ crore)", a["summary"], ""]
    lines += [f"  {r['date']}  FII {r['fii_net']:>+10,.0f}   DII {r['dii_net']:>+10,.0f}" for r in rows[-args.days:]]
    a["demo"] = bool(demo)
    cli._out(args, a, "\n".join(lines))


def cmd_delivery(args, cfg):
    from . import flows as fl

    cli = _cli()
    if args.action == "fetch":
        try:
            got = fl.fetch_days(args.days)
        except data.DataError as exc:
            sys.exit(f"✕ {exc}\n  NSE archive न खुले तो bhavcopy CSV download करके: delivery import FILE")
        cli._out(args, {"days": got}, f"✓ {len(got)} दिन cached: {', '.join(got[-5:])}{' …' if len(got) > 5 else ''}")
        return
    if args.action == "import":
        if not args.symbols:
            sys.exit("delivery import sec_bhavdata_full_DDMMYYYY.csv")
        for f in args.symbols:
            p = fl.save_bhav(fl.parse_bhavcopy(open(f, encoding="utf-8-sig").read()))
            print(f"✓ {p.name}")
        return
    hist = fl.load_history(args.days)
    if not hist:
        sys.exit("Delivery data नहीं — पहले: python -m tradebrain delivery fetch --days 20")
    if args.action == "top":
        rows = fl.top_delivery(hist, args.symbols or None, args.n)
    else:
        rows = [fl.analyze_delivery(hist, s) for s in (args.symbols or cfg.get("watchlist") or [])]
    lines = [f"📦 Delivery ({hist[-1][0]}, {len(hist)} days)", f"{'SYMBOL':<14}{'CHG%':>7}{'DELIV%':>8}{'AVG%':>7}{'×QTY':>7}  READ"]
    for r in rows:
        if "error" in r:
            lines.append(f"{r['symbol']:<14} {r['error']}")
        else:
            lines.append(f"{r['symbol']:<14}{r['change_pct']:>7.2f}{r['deliv_pct']:>8.1f}{r['avg_deliv_pct']:>7.1f}{(r['deliv_qty_ratio'] or 0):>7.2f}  {r['read']}")
    cli._out(args, rows, "\n".join(lines))


# ---------------- publish (website data) ----------------

def cmd_publish(args, cfg):
    from . import publish

    try:
        snap = publish.snapshot(cfg, _get_series_fn(args, cfg), sectors=not args.no_sectors)
    except data.DataError as exc:
        sys.exit(f"✕ {exc}")
    path = publish.write(snap, args.out)
    text = (f"✓ {path} — regime {snap['regime']['verdict']} · {len(snap['sectors'])} sectors · {len(snap['leaders'])} stocks"
            + (" · ⚠ DEMO" if snap["demo"] else "") + (f" · {len(snap['errors'])} errors" if snap["errors"] else ""))
    _cli()._out(args, {"path": str(path), "errors": snap["errors"]}, text)


def cmd_optimize(args, cfg):
    from . import backtest, data

    cli = _cli()
    interval = args.interval or "1d"
    range_ = args.range or ("5y" if interval in ("1d", "1wk") else "60d")
    source = cli._source(args, cfg)
    try:
        s = data.get_series(args.symbol, interval, range_, source, cfg["market"], demo_bars=750)
    except data.DataError as exc:
        sys.exit(f"✕ {exc}\n  Live data नहीं मिला। --demo, --csv PATH या --source kite|upstox आज़माएँ।")
    strategies = backtest.STRATEGIES if args.strategy == "all" else (args.strategy,)
    try:
        rows = backtest.optimize(s, strategies, folds=args.folds, train_frac=args.train, min_trades=args.min_trades,
                                 allow_short=not args.long_only)
    except ValueError as exc:
        sys.exit(f"✕ {exc}")
    lines = [f"{s.symbol} · {s.interval} · {len(s.candles)} bars · walk-forward {args.folds} folds"
             f"{'  ⚠ DEMO' if s.is_demo else ''}",
             f"{'STRATEGY':<14}{'VERDICT':<16}{'IS EXP':>7}{'OOS EXP':>8}{'OOS N':>6}{'OOS PF':>7}{'DEFAULT':>8}{'GRID+%':>7}  PARAMS (stop×ATR / R / bars)"]
    for r in rows:
        o, p = r["oos"], r["recommended"]
        grid = "-" if r["grid_profitable_pct"] is None else r["grid_profitable_pct"]
        lines.append(f"{r['strategy']:<14}{r['verdict']:<16}{r['in_sample_expectancy_r']:>7}{o['expectancy_r']:>8}{o['trades']:>6}"
                     f"{str(o['profit_factor']):>7}{r['default_oos']['expectancy_r']:>8}{grid:>7}  "
                     f"{p['stop_atr']} / {p['target_r']} / {p['max_bars']}{'' if r['params_stable'] else '  (params changed across folds)'}")
    lines += ["", "IS = in-sample (fit), OOS = out-of-sample (unseen data) — sirf OOS pe bharosa karein.",
              "GRID+% = grid ke kitne % combos profitable the (high = stable edge, low = lucky spike).",
              "ROBUST: IS+OOS dono profitable, stable grid · FRAGILE: edge chhota/unstable · UNPROVEN: OOS profit par IS edge nahi (luck?)",
              "OVERFIT: IS accha, OOS fail · NO EDGE: dono fail · Backtest = past; future ki guarantee nahi."]
    _cli()._out(args, rows, "\n".join(lines))


def cmd_agents(args, cfg):
    from . import agents

    if args.action == "note":
        if not (args.target and args.sentiment and args.text):
            sys.exit("agents note TARGET --sentiment bullish|bearish|neutral --text \"…\" [--url URL] [--tag fundamentals]")
        n = agents.add_note(args.target, args.sentiment, args.text, args.note_url, args.tag)
        return _cli()._out(args, n, f"✓ note saved: {n['target']} [{n['sentiment']}] {n['text']}")
    if args.action == "notes":
        rows = agents.load_notes()
        return _cli()._out(args, rows, "\n".join(f"{n['date']} {n['target']:<24} [{n['sentiment']}] {n['text']}" for n in rows) or "koi note nahi")

    cli = _cli()
    source = cli._source(args, cfg)

    def get(sym, interval):
        return data.get_series(sym, interval, args.range or "2y", source, cfg["market"])

    try:
        res = agents.run(cfg, get, symbols=args.symbols or None, today=args.today, use_sectors=not args.no_sectors,
                         use_quant=not args.no_quant, learn=not args.no_learn, record=args.action == "run")
    except RuntimeError as exc:
        sys.exit(f"✕ {exc}\n  Live data nahi mila — --demo (practice), --csv ya --source kite|upstox try karein.")
    if args.action == "publish" or args.publish:
        path = agents.write(res, args.out)
        if args.action == "publish":
            return cli._out(args, {"path": str(path), "errors": res["errors"]},
                            f"✓ {path} — {len(res['decisions'])} calls · {len(res['messages'])} messages" + (" · ⚠ DEMO" if res["demo"] else ""))
    if args.action == "graph":
        return cli._out(args, {"agents": res["agents"], "relations": res["relations"]}, agents.graph_text(res))
    if args.action == "explain":
        if not args.target:
            sys.exit("agents explain SYMBOL|IPO-naam")
        return cli._out(args, [m for m in res["messages"]], agents.explain(res, args.target))
    if args.action == "scorecard":
        sc = res.get("scorecard")
        text = "Abhi scorecard nahi — live data pe `agents run` kuch hafte chalao, phir agents ki hit-rate dikhegi." if not sc else \
            "\n".join(f"{a:<10} hit {v['hit_rate']}% ({v['samples']} calls) → trust ×{v['trust']}" for a, v in sc["agents"].items())
        return cli._out(args, sc, text)
    cli._out(args, res, agents.to_text(res, cfg, verbose=args.verbose))


# ---------------- autopilot / server ----------------

def cmd_autopilot(args, cfg):
    from . import autopilot as ap
    from . import execution as ex

    cli = _cli()
    a = args.action
    if a == "mode":
        if args.value not in ("suggest", "paper", "live"):
            sys.exit("autopilot mode suggest|paper|live [--broker kite|upstox]")
        upd = dict(cfg.get("autopilot") or {}, mode=args.value)
        if args.broker:
            upd["broker"] = args.broker
        path = config.save_local({"autopilot": upd})
        extra = ""
        if args.value == "live":
            extra = ("\nLive tabhi chalega jab sab gates pass hon — `autopilot gates` dekho. Brain `mode` bhi live karna padega"
                     " (rule 1: 30+ paper trades, positive expectancy) aur server pe TRADEBRAIN_LIVE_CONFIRM=YES.")
        return cli._out(args, {"saved": str(path), "autopilot": upd}, f"✓ autopilot.mode = {args.value} → {path}{extra}")
    state = ap.load_state(cfg)
    if a == "status":
        return cli._out(args, {"state": {k: state[k] for k in ("killed", "halted", "positions", "realized_today")},
                               "paper_record": ap.paper_record(state, cfg), "gates": ap.live_gates(cfg, state)}, ap.status_text(state, cfg))
    if a == "gates":
        s = ap.settings(cfg)
        brk = ex.make(s["broker"]) if s["broker"] in ("kite", "upstox") else None
        why = ap.live_gates(cfg, state, brk)
        return cli._out(args, {"live_allowed": not why, "blocked_by": why},
                        "✓ Live trading allowed" if not why else "Live abhi band:\n" + "\n".join("  • " + w for w in why))
    if a in ("kill", "resume", "flatten"):
        if args.running:
            ap.queue_command(a)
            return cli._out(args, {"queued": a}, f"queued: {a} (chal rahe loop me agle tick pe)")
        msg = ap.command(state, cfg, a)
        ap.save_state(state)
        return cli._out(args, {"ok": True}, msg)
    if a == "test-order":
        s = ap.settings(cfg)
        syms = [x for x in [args.value, *args.symbols] if x]
        if s["broker"] not in ("kite", "upstox") or not syms:
            sys.exit("autopilot test-order SYMBOL --yes   (autopilot.broker kite|upstox hona chahiye)")
        if not args.yes:
            sys.exit("Ye ASLI broker pe 1 share ka LIMIT BUY lagayega (LTP se 5% neeche, fill nahi hoga) aur turant cancel karega."
                     " Pakka? --yes lagao.")
        brk = ex.make(s["broker"])
        sym = syms[0].upper()
        try:
            px = brk.ltp([sym])[sym]
            limit = ex.round_tick(px * 0.95)
            oid = brk.place(sym, "BUY", 1, "LIMIT", limit, product="CNC", tag="tb-test")
            st1 = brk.order(oid)
            brk.cancel(oid)
            st2 = brk.order(oid)
        except (data.DataError, KeyError) as exc:
            sys.exit(f"✕ test order fail: {exc}\n  (static IP registered hai? token aaj ka hai? `broker status`)")
        return cli._out(args, {"order_id": oid, "placed": st1, "after_cancel": st2},
                        f"✓ {s['broker']}: order {oid} @ {limit} → {st1['status']} → cancel → {st2['status']}\n"
                        "Kite/Upstox app me order book check karo. API order path kaam kar raha hai.")
    if a in ("run", "once"):
        source = cli._source(args, cfg)
        if source == "auto":
            source = "yahoo"
        ap.run_loop(cfg, interval=args.interval, once=a == "once", source=source, dry_notify=args.dry_run)
        return None
    sys.exit(f"unknown action {a}")


def cmd_serve(args, cfg):
    from . import server

    server.serve(args.host, args.port)


def register(sub, data_args):
    p = sub.add_parser("autopilot", help="agents → suggest / paper / live trading loop for a server (Kite/Upstox)")
    p.add_argument("action", choices=["run", "once", "status", "gates", "mode", "kill", "resume", "flatten", "test-order"])
    p.add_argument("value", nargs="?", help="mode: suggest | paper | live")
    p.add_argument("symbols", nargs="*", help="test-order: SYMBOL")
    p.add_argument("--broker", choices=["kite", "upstox"])
    p.add_argument("--interval", type=int, default=60, help="seconds between ticks in market hours")
    p.add_argument("--dry-run", action="store_true", help="Telegram/email mat bhejo, sirf console")
    p.add_argument("--running", action="store_true", help="kill/resume/flatten: chal rahe loop ko queue se bhejo")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--source", choices=["yahoo", "kite", "upstox"])
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_autopilot)

    p = sub.add_parser("serve", help="control server: broker login callback, /status, /kill (put HTTPS in front)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.set_defaults(fn=cmd_serve)

    p = sub.add_parser("agents", help="15-agent council: IPO + share calls with holding period, debate log, relations")
    p.add_argument("action", nargs="?", default="run", choices=["run", "publish", "graph", "explain", "note", "notes", "scorecard"])
    p.add_argument("target", nargs="?", help="explain/note: symbol ya IPO id/naam")
    p.add_argument("--symbols", nargs="*", help="watchlist ki jagah ye symbols")
    p.add_argument("--sentiment", help="note: bullish | bearish | neutral")
    p.add_argument("--text", help="note text")
    p.add_argument("--url", dest="note_url", help="note: source URL")
    p.add_argument("--tag", help="note: news | results | fundamentals | governance | gmp")
    p.add_argument("--today", help="YYYY-MM-DD (testing)")
    p.add_argument("--range", help="daily history (default 2y)")
    p.add_argument("--no-sectors", action="store_true")
    p.add_argument("--no-quant", action="store_true", help="backtest agent skip (fast)")
    p.add_argument("--no-learn", action="store_true", help="scorecard/trust use mat karo")
    p.add_argument("--publish", action="store_true", help="run ke saath docs/data/agents.json bhi likho")
    p.add_argument("--out")
    p.add_argument("--verbose", action="store_true", help="har stock pe har agent ka vote")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--source", choices=["yahoo", "kite", "upstox"], help="price data provider")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_agents)

    p = sub.add_parser("optimize", help="walk-forward strategy optimizer (stop ATR × target R × max bars)")
    p.add_argument("symbol")
    p.add_argument("--strategy", default="all", choices=["all", "ema_cross", "breakout", "rsi_reversion", "supertrend"])
    p.add_argument("--folds", type=int, default=3)
    p.add_argument("--train", type=float, default=0.5, help="fraction of bars used as the first training window")
    p.add_argument("--min-trades", type=int, default=10)
    p.add_argument("--long-only", action="store_true")
    data_args(p)
    p.set_defaults(fn=cmd_optimize)

    p = sub.add_parser("publish", help="write docs/data/market.json for the website market dashboard")
    p.add_argument("--out")
    p.add_argument("--no-sectors", action="store_true")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_publish)

    p = sub.add_parser("flows", help="FII/DII cash-market flows: fetch, add, show")
    p.add_argument("action", choices=["show", "fetch", "add", "demo"], nargs="?", default="show")
    p.add_argument("--date")
    p.add_argument("--fii", type=float, help="FII net ₹ crore")
    p.add_argument("--dii", type=float, help="DII net ₹ crore")
    p.add_argument("--days", type=int, default=10)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_flows)

    p = sub.add_parser("delivery", help="delivery %% from NSE bhavcopy: fetch, show, top, import")
    p.add_argument("action", choices=["show", "top", "fetch", "import"])
    p.add_argument("symbols", nargs="*")
    p.add_argument("--days", type=int, default=20)
    p.add_argument("--n", type=int, default=15)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_delivery)

    p = sub.add_parser("chain", help="option chain: PCR, max pain, OI walls, build-up, expected move")
    p.add_argument("symbol", nargs="?", default="NIFTY")
    p.add_argument("--source", choices=["nse", "upstox"], default="nse")
    p.add_argument("--expiry", help="YYYY-MM-DD (default nearest)")
    p.add_argument("--spot", type=float, help="spot for CSV/demo chains")
    p.add_argument("--strikes", type=int, default=6, help="strikes each side of ATM in the table")
    p.add_argument("--csv", help="chain CSV: strike, ce_oi, ce_chg_oi, ce_ltp, ce_chg, ce_iv, pe_…")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_chain)

    p = sub.add_parser("broker", help="Zerodha Kite / Upstox market data: status, LTP, login, token")
    p.add_argument("action", choices=["status", "ltp", "login-url", "token"])
    p.add_argument("symbols", nargs="*")
    p.add_argument("--broker", choices=["kite", "upstox"], default="kite")
    p.add_argument("--code", help="Kite request_token or Upstox auth code")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_broker)

    p = sub.add_parser("brief", help="daily pre-market brief (market, levels, setups, buzz, flows, IPOs, lesson)")
    p.add_argument("--html")
    p.add_argument("--md")
    p.add_argument("--send", action="store_true", help="send via Telegram/email")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--no-sectors", action="store_true")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_brief)

    p = sub.add_parser("alert", help="price / indicator / IPO alerts with Telegram & email")
    p.add_argument("action", choices=["add", "list", "remove", "check", "test"])
    p.add_argument("symbol", nargs="?", help="symbol, IPO name, or alert ID for remove")
    for flag in ("above", "below", "change-above", "change-below", "rsi-above", "rsi-below", "rvol", "gmp-above", "gmp-below", "gain-above"):
        p.add_argument(f"--{flag}", type=float)
    p.add_argument("--breakout", action="store_true")
    p.add_argument("--breakdown", action="store_true")
    p.add_argument("--repeat", action="store_true", help="keep alert active (fires at most once a day)")
    p.add_argument("--note")
    p.add_argument("--interval", help="candle interval for the check (default 1d)")
    p.add_argument("--notify", action="store_true", help="send triggered alerts to Telegram/email")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--loop", type=int, help="re-check every N seconds")
    p.add_argument("--max-rounds", type=int)
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_alert)
