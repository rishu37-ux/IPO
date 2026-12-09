"""Extra CLI commands: alerts, brief, broker, chain, flows, delivery, publish, optimize."""

from __future__ import annotations

import json
import sys
import time

from . import alerts, brief, data, notify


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


def register(sub, data_args):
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

    p = sub.add_parser("delivery", help="delivery % from NSE bhavcopy: fetch, show, top, import")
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
