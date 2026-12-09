"""Daily pre-market brief: one report that pulls every module together.

Each section is built independently: if one data source fails, the rest still ship.
"""

from __future__ import annotations

import hashlib
import html
from datetime import date

from . import ipo, levels, scanner, searchtrends, trends
from .config import BRAIN


def _lesson_of_day(today: str) -> str | None:
    p = BRAIN / "lessons.md"
    if not p.exists():
        return None
    items = [line[2:].strip() for line in p.read_text(encoding="utf-8").splitlines() if line.startswith("- ")]
    if not items:
        return None
    i = int(hashlib.sha256(today.encode()).hexdigest(), 16) % len(items)
    return items[i]


def build(cfg: dict, get_series, sectors: bool = True, today: str | None = None) -> dict:
    """get_series(symbol, interval) → Series (may raise)."""
    today = today or date.today().isoformat()
    mkt = cfg["market"].upper()
    bench_sym = cfg.get("benchmark") or trends.BENCHMARK.get(mkt, "^NSEI")
    sections: list[dict] = []
    errors: list[str] = []
    demo = False

    def section(title, fn):
        try:
            lines, payload = fn()
            sections.append({"title": title, "lines": lines, "data": payload})
        except Exception as exc:  # keep going: a brief with 4/5 sections beats no brief
            errors.append(f"{title}: {exc}")
            sections.append({"title": title, "lines": [f"⚠ data नहीं मिला ({exc.__class__.__name__})"], "data": None})

    cache: dict = {}

    def get(sym, iv="1d"):
        nonlocal demo
        if (sym, iv) not in cache:
            cache[(sym, iv)] = get_series(sym, iv)
            demo = demo or cache[(sym, iv)].is_demo
        return cache[(sym, iv)]

    stocks = [s for s in cfg.get("watchlist") or [] if not s.upper() in ("NIFTY", "NIFTY50", "BANKNIFTY", "SENSEX", "FINNIFTY")]

    def market():
        bench = get(bench_sym)
        st = trends.trend_state(bench)
        series = []
        for s in stocks:
            try:
                series.append(get(s))
            except Exception:
                pass
        br = trends.breadth(series)
        rg = trends.market_regime(st, br if br.get("count") else None)
        lines = [f"{bench_sym} {st['last']:,.2f} · {st['trend']} · {st['regime']}",
                 f"1W {_p(st['ret_1w'])} · 1M {_p(st['ret_1m'])} · from 52W high {_p(st['from_52w_high_pct'])}"]
        if br.get("count"):
            lines.append(f"Breadth: {br['pct_above_ema50']}% > EMA50 · A/D {br['advancers']}/{br['decliners']} → {br['mood']}")
        lead = lag = []
        if sectors:
            sec_map = cfg.get("sectors") or (trends.SECTORS_IN if mkt == "IN" else trends.SECTORS_US)
            rows = []
            for name, sym in sec_map.items():
                try:
                    rs = trends.relative_strength(get(sym), bench)
                except Exception:
                    continue
                if "error" not in rs:
                    rows.append((name, rs["quadrant"], rs["rs_ratio"]))
            lead = [n for n, q, _ in sorted(rows, key=lambda x: -x[2]) if q in ("Leading", "Improving")]
            lag = [n for n, q, _ in sorted(rows, key=lambda x: x[2]) if q == "Lagging"]
            if rows:
                lines.append(f"Sectors ↑ {', '.join(lead[:4]) or '—'} · ↓ {', '.join(lag[:4]) or '—'}")
        lines.append(f"REGIME: {rg['verdict']} · bias {rg['bias']} · size {rg['position_size']}")
        lines += [f"• {n}" for n in rg["notes"]]
        return lines, {"trend": st, "breadth": br, "regime": rg, "leading": lead, "lagging": lag}

    def index_levels():
        lines, payload = [], {}
        for sym in ("NIFTY", "BANKNIFTY") if mkt == "IN" else ("SPX",):
            lv = levels.summary(get(sym))
            p, c = lv["pivots"], lv["cpr"]
            lines.append(f"{sym}: S1 {p['S1']:,.0f} · P {p['P']:,.0f} · R1 {p['R1']:,.0f} · CPR {c['BC']:,.0f}–{c['TC']:,.0f} ({c['type'].split(' ')[0]})")
            payload[sym] = {"pivots": p, "cpr": c}
        return lines, payload

    def setups():
        rows = scanner.scan([get(s) for s in stocks])
        rows = [r for r in rows if "error" not in r and r["bias"] != "neutral"][:5]
        lines = [f"{r['symbol']}: {r['bias'].upper()} (score {r['score']}) — {', '.join(r['signals'][:4])}" for r in rows] or ["कोई साफ़ setup नहीं"]
        return lines, rows

    def buzz():
        rows = []
        for s in stocks:
            va = searchtrends.volume_attention(get(s))
            if "error" not in va:
                rows.append(va)
        rows = sorted(rows, key=lambda r: -r["rvol"])[:3]
        hot = [r for r in rows if r["attention"] != "NORMAL"]
        lines = [f"{r['symbol']}: RVOL {r['rvol']}× · {r['change_pct']:+.2f}% · {r['attention']}" for r in hot] or ["कोई unusual volume नहीं"]
        return lines, rows

    def ipos():
        res = ipo.analyze_all(only_active=True, today=today)
        lines = [f"{r['name']} ({r['status']}): {r['call']}" + ("" if r["est_gain_pct"] is None else f" · est {r['est_gain_pct']:+.1f}%")
                 for r in res["ipos"]] or ["कोई open/upcoming IPO नहीं"]
        if res["demo"]:
            lines.append("⚠ IPO data demo है")
        return lines, res

    def flows():
        from . import flows as fl  # optional module (FII/DII)

        hist = fl.load_flows()
        if not hist:
            return ["FII/DII data नहीं (python -m tradebrain flows fetch)"], None
        a = fl.analyze_flows(hist)
        lines = [a["summary"]]
        if fl._file_meta().get("demo"):
            lines.append("⚠ FII/DII data demo है")
        return lines, a

    section("🌐 Market", market)
    section("📐 Index levels", index_levels)
    section("🎯 Top setups (daily)", setups)
    section("🔊 Buzz (unusual volume)", buzz)
    try:
        from . import flows as _fl  # noqa: F401
        section("💰 FII / DII", flows)
    except ImportError:
        pass
    section("🆕 IPOs", ipos)

    def council():
        from . import agents

        res = agents.run(cfg, lambda sym, iv: get(sym, iv), today=today, use_sectors=sectors, record=False)
        lines = res["summary"]["lines"][:-1] if res["summary"]["lines"][-1].startswith("⚠") else res["summary"]["lines"]
        return lines, {"decisions": [{k: d.get(k) for k in ("target", "name", "action", "horizon", "conviction")} for d in res["decisions"]]}

    section("🤖 Agents council (Chief Advisor)", council)
    lesson = _lesson_of_day(today)
    if lesson:
        sections.append({"title": "🧠 Lesson of the day", "lines": [lesson], "data": None})
    return {"date": today, "demo": demo, "sections": sections, "errors": errors}


def _p(x):
    return "—" if x is None else f"{x:+.1f}%"


def to_text(b: dict) -> str:
    out = [f"☀️ Pre-market brief — {b['date']}" + ("  ⚠ DEMO DATA" if b["demo"] else "")]
    for s in b["sections"]:
        out.append(f"\n{s['title']}")
        out += [f"  {line}" for line in s["lines"]]
    out.append("\nNot financial advice. Paper trade first.")
    return "\n".join(out)


def to_markdown(b: dict) -> str:
    out = [f"# ☀️ Pre-market brief — {b['date']}", ""]
    if b["demo"]:
        out += ["> ⚠ DEMO DATA (synthetic)", ""]
    for s in b["sections"]:
        out += [f"## {s['title']}", ""] + [f"- {line}" for line in s["lines"]] + [""]
    out.append("_Not financial advice._")
    return "\n".join(out) + "\n"


def to_html(b: dict) -> str:
    from .report import CSS

    e = html.escape
    cards = "".join(f'<div class="card"><b>{e(s["title"])}</b><ul>' + "".join(f"<li>{e(x)}</li>" for x in s["lines"]) + "</ul></div>"
                    for s in b["sections"])
    demo = '<div class="banner">⚠ DEMO data (synthetic)</div>' if b["demo"] else ""
    return f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>Pre-market brief {e(b['date'])}</title><style>{CSS}</style></head><body><div class="wrap">{demo}
<div class="card"><h1>☀️ Pre-market brief — {e(b['date'])}</h1><div class="muted">TradeBrain daily brief · <a style="color:var(--blue)" href="../index.html">IPO GMP</a> · <a style="color:var(--blue)" href="../market.html">Market</a> · <a style="color:var(--blue)" href="../agents.html">Agents</a></div></div>{cards}
<p class="foot">Not financial advice. Paper trade first.</p></div></body></html>"""
