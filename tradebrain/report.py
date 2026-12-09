"""Self-contained HTML trade-plan report: candles + levels + Time Machine fan + checklist."""

from __future__ import annotations

import html

CSS = """
:root{--bg:#0f1218;--card:#171b24;--muted:#9aa3b5;--text:#e8ebf2;--line:#2a3040;--up:#3ecf8e;--down:#ff6b6b;--acc:#ff7a59;--blue:#7c95ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans Devanagari",sans-serif}
.wrap{max-width:1000px;margin:0 auto;padding:20px}.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin-bottom:14px}
h1{font-size:20px;margin:0}.muted{color:var(--muted)}.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;justify-content:space-between}
.pills{display:flex;gap:6px;flex-wrap:wrap}.pill{border-radius:999px;padding:3px 10px;font-size:12px;font-weight:600;border:1px solid var(--line)}
.ok{background:#15302a;color:var(--up);border-color:#1f4a3d}.bad{background:#3a1d22;color:var(--down);border-color:#5a2a31}.unk{color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}.kv{background:#1f2430;border-radius:10px;padding:10px}
.kv .k{color:var(--muted);font-size:12px}.kv .v{font-size:18px;font-weight:700;font-variant-numeric:tabular-nums}
.decision{font-size:22px;font-weight:800}.go{color:var(--up)}.wait{color:#ffb547}.no{color:var(--down)}
svg{width:100%;height:auto;display:block}.banner{background:#3a2c14;color:#ffb547;padding:8px 12px;border-radius:10px;margin-bottom:12px}
ul{margin:6px 0;padding-left:18px}table{width:100%;border-collapse:collapse}td{padding:4px 6px;border-bottom:1px solid var(--line)}
.foot{color:var(--muted);font-size:12px;text-align:center;margin-top:10px}
"""


def _fmt(x, d=2):
    return "—" if x is None else f"{x:,.{d}f}"


def _chart(series, plan, bars: int = 60, W: int = 960, H: int = 380) -> str:
    cs = series.candles[-bars:]
    sim = plan["_sim"]
    fan = sim["fan"]
    paths = sim["paths"]
    horizon = len(fan)
    total = len(cs) + horizon
    lo = min(min(c.l for c in cs), plan["stop"], min(f[0.05] for f in fan))
    hi = max(max(c.h for c in cs), plan["target"], max(f[0.95] for f in fan))
    pad = (hi - lo) * 0.05
    lo, hi = lo - pad, hi + pad
    L, R, T, B = 8, 70, 10, 24
    cw = (W - L - R) / total

    def x(i):
        return L + (i + 0.5) * cw

    def y(p):
        return T + (hi - p) / (hi - lo) * (H - T - B)

    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Price chart with plan and simulated paths">',
           f'<defs><clipPath id="plot"><rect x="{L}" y="{T}" width="{W - L - R}" height="{H - T - B}"/></clipPath></defs>']
    for k in range(5):
        p = lo + (hi - lo) * k / 4
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y(p):.1f}" y2="{y(p):.1f}" stroke="#222836"/>')
        out.append(f'<text x="{W - R + 6}" y="{y(p) + 4:.1f}" fill="#6b7385" font-size="11">{p:,.2f}</text>')
    x0 = x(len(cs) - 1)
    out.append(f'<rect x="{x0:.1f}" y="{T}" width="{W - R - x0:.1f}" height="{H - T - B}" fill="#141a26"/>')
    out.append('<g clip-path="url(#plot)">')
    # fan bands
    for qa, qb, op in ((0.05, 0.95, 0.14), (0.25, 0.75, 0.22)):
        up = " ".join(f"{x(len(cs) + i):.1f},{y(f[qb]):.1f}" for i, f in enumerate(fan))
        dn = " ".join(f"{x(len(cs) + i):.1f},{y(f[qa]):.1f}" for i, f in reversed(list(enumerate(fan))))
        out.append(f'<polygon points="{x0:.1f},{y(plan["entry"]):.1f} {up} {dn}" fill="#7c95ff" opacity="{op}"/>')
    for pth in paths:
        prices = pth["prices"]
        col = {"T": "#3ecf8e", "S": "#ff6b6b"}.get(pth["outcome"], "#9aa3b5")
        pts = " ".join(f"{x(len(cs) - 1 + i):.1f},{y(p):.1f}" for i, p in enumerate(prices))
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="0.8" opacity="0.4"/>')
        if pth["bars"]:
            hx, hy = x(len(cs) - 1 + pth["bars"]), y(prices[pth["bars"]])
            out.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="2" fill="{col}"/>')
    med = " ".join(f"{x(len(cs) + i):.1f},{y(f[0.5]):.1f}" for i, f in enumerate(fan))
    out.append(f'<polyline points="{x0:.1f},{y(plan["entry"]):.1f} {med}" fill="none" stroke="#e8ebf2" stroke-width="1.5" stroke-dasharray="4 3"/>')
    out.append("</g>")
    # candles
    for i, c in enumerate(cs):
        col = "#3ecf8e" if c.c >= c.o else "#ff6b6b"
        out.append(f'<line x1="{x(i):.1f}" x2="{x(i):.1f}" y1="{y(c.h):.1f}" y2="{y(c.l):.1f}" stroke="{col}"/>')
        top, bot = y(max(c.o, c.c)), y(min(c.o, c.c))
        out.append(f'<rect x="{x(i) - cw * 0.35:.1f}" y="{top:.1f}" width="{cw * 0.7:.1f}" height="{max(1, bot - top):.1f}" fill="{col}"/>')
    # plan lines, with labels pushed apart so they never overlap
    marks = [("TARGET", plan["target"], "#3ecf8e"), ("ENTRY", plan["entry"], "#e8ebf2"), ("STOP", plan["stop"], "#ff6b6b")]
    if plan.get("t1"):
        marks.append(("T1", plan["t1"], "#9be7c4"))
    placed = []
    for label, price, col in sorted(marks, key=lambda m: -m[1]):
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y(price):.1f}" y2="{y(price):.1f}" stroke="{col}" stroke-dasharray="6 4" stroke-width="1.2"/>')
        ly = y(price) - 4
        if placed and ly < placed[-1] + 14:
            ly = placed[-1] + 14
        placed.append(ly)
        out.append(f'<rect x="{L + 2}" y="{ly - 11:.1f}" width="{len(label) * 7 + 70}" height="14" rx="3" fill="#0f1218" opacity="0.85"/>')
        out.append(f'<text x="{L + 6}" y="{ly:.1f}" fill="{col}" font-size="11" font-weight="700">{label} {price:,.2f}</text>')
    out.append(f'<circle cx="{x0:.1f}" cy="{y(plan["entry"]):.1f}" r="5" fill="#ff7a59" stroke="#fff" stroke-width="1.5"/>')
    out.append(f'<text x="{x0 + 8:.1f}" y="{H - 8}" fill="#6b7385" font-size="11">← history · future: {sim["runs"]:,} replays, {horizon} bars →</text>')
    out.append("</svg>")
    return "".join(out)


def plan_html(series, plan: dict, currency: str = "₹") -> str:
    e = html.escape
    o = plan["odds"]
    s = plan["size"]
    dec = plan["decision"]
    dcls = "go" if dec.startswith("GO") else "wait" if dec == "WAIT" else "no"
    pills = "".join(
        f'<span class="pill {"ok" if c["ok"] else "unk" if c["ok"] is None else "bad"}" title="{e(c["msg"])}">'
        f'{"✓" if c["ok"] else "?" if c["ok"] is None else "✕"} {c["step"]}</span>'
        for c in plan["checks"]
    )
    checks = "".join(f'<tr><td><b>{c["step"]}</b></td><td>{"✓" if c["ok"] else "?" if c["ok"] is None else "✕"}</td><td>{e(c["msg"])}</td></tr>' for c in plan["checks"])
    notes = "".join(f"<li>{e(n)}</li>" for n in plan["notes"]) or "<li>—</li>"
    demo = '<div class="banner">⚠ DEMO data (synthetic) — असली chart नहीं। Live data के लिए --demo हटाएँ।</div>' if plan["demo"] else ""
    kv = lambda k, v: f'<div class="kv"><div class="k">{k}</div><div class="v">{v}</div></div>'
    return f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(plan['symbol'])} — Trade Plan</title><style>{CSS}</style></head><body><div class="wrap">
{demo}
<div class="card"><div class="row"><div><h1>{e(plan['symbol'])} · {plan['side'].upper()} · {e(plan['interval'])}</h1>
<div class="muted">as of {e(plan['as_of'])} · source: {e(plan['source'])}</div></div>
<div class="decision {dcls}">{e(dec)}</div></div>
<div class="pills" style="margin-top:10px"><span class="muted" style="font-size:12px;margin-right:4px">TRADE PLAN</span>{pills}</div></div>
<div class="card">{_chart(series, plan)}</div>
<div class="card"><div class="grid">
{kv("Entry", currency + _fmt(plan['entry']))}{kv("Stop", currency + _fmt(plan['stop']))}{kv("Target", currency + _fmt(plan['target']))}
{kv("Reward : Risk", _fmt(plan['reward_risk']) + " R")}{kv("Qty", f"{s['qty']:,}")}{kv("Max loss", currency + _fmt(s['max_loss']))}
{kv("Target hit odds", f"{o['p_target'] * 100:.1f}%")}{kv("Stop hit odds", f"{o['p_stop'] * 100:.1f}%")}{kv("Expected", f"{o['expected_r']:+.2f} R")}
{kv("Break-even win rate", f"{o['breakeven_win_rate'] * 100:.1f}%")}{kv("Odds verdict", e(plan['odds_verdict']))}{kv("ATR", _fmt(plan['atr']))}
</div></div>
<div class="card"><b>Checklist</b><table>{checks}</table></div>
<div class="card"><b>Notes</b><ul>{notes}</ul></div>
<p class="foot">Time Machine = इस stock के अपने पुराने returns से {o['runs']:,} random future replays (drift: {e(o['drift'])}). यह forecast नहीं है।
Paper trading पहले। यह निवेश सलाह नहीं है।</p>
</div></body></html>"""


QUAD_COLORS = {"Leading": "#3ecf8e", "Weakening": "#ffb547", "Lagging": "#ff6b6b", "Improving": "#7c95ff"}


def _rrg(sectors: list[dict], W: int = 900, H: int = 500) -> str:
    """Relative Rotation Graph: x = RS-ratio, y = RS-momentum, 100/100 is the benchmark."""
    if not sectors:
        return '<p class="muted">Sector data नहीं मिला।</p>'
    xs = [s["rs_ratio"] for s in sectors]
    ys = [s["rs_momentum"] for s in sectors]
    span = max(2.0, max(abs(v - 100) for v in xs + ys) * 1.35)  # scale on today's dots; tails get clipped
    lo, hi = 100 - span, 100 + span
    P = 36

    def X(v):
        return P + (v - lo) / (hi - lo) * (W - 2 * P)

    def Y(v):
        return H - P - (v - lo) / (hi - lo) * (H - 2 * P)

    cx, cy = X(100), Y(100)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Sector rotation graph">',
           f'<defs><clipPath id="rrgclip"><rect x="{P}" y="{P}" width="{W - 2 * P}" height="{H - 2 * P}"/></clipPath></defs>']
    quads = [("Improving", P, P, cx - P, cy - P), ("Leading", cx, P, W - P - cx, cy - P),
             ("Lagging", P, cy, cx - P, H - P - cy), ("Weakening", cx, cy, W - P - cx, H - P - cy)]
    for name, x, y, w, h in quads:
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{QUAD_COLORS[name]}" opacity="0.07"/>')
        tx = x + 8 if name in ("Improving", "Lagging") else x + w - 8
        anchor = "start" if name in ("Improving", "Lagging") else "end"
        ty = y + 18 if name in ("Improving", "Leading") else y + h - 8
        out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}" fill="{QUAD_COLORS[name]}" font-size="13" font-weight="700">{name}</text>')
    out.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{P}" y2="{H - P}" stroke="#3a4152"/>')
    out.append(f'<line x1="{P}" x2="{W - P}" y1="{cy:.1f}" y2="{cy:.1f}" stroke="#3a4152"/>')
    out.append(f'<text x="{W / 2:.0f}" y="{H - 8}" text-anchor="middle" fill="#6b7385" font-size="11">RS-Ratio (strength vs benchmark) →</text>')
    out.append(f'<text x="12" y="{H / 2:.0f}" fill="#6b7385" font-size="11" transform="rotate(-90 12 {H / 2:.0f})" text-anchor="middle">RS-Momentum →</text>')
    out.append('<g clip-path="url(#rrgclip)">')
    for s in sectors:  # tails first so dots sit on top
        pts = s.get("tail", [])[-3:] + [[s["rs_ratio"], s["rs_momentum"]]]
        if len(pts) > 1:
            col = QUAD_COLORS[s["quadrant"]]
            line = " ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in pts)
            out.append(f'<polyline points="{line}" fill="none" stroke="{col}" stroke-width="1.2" opacity="0.35"/>')
            out += [f'<circle cx="{X(a):.1f}" cy="{Y(b):.1f}" r="1.8" fill="{col}" opacity="0.45"/>' for a, b in pts[:-1]]
    out.append("</g>")
    dots = [(X(s["rs_ratio"]), Y(s["rs_momentum"])) for s in sectors]
    boxes: list[tuple[float, float, float, float]] = []

    def free(x0, y0, w, h):
        if x0 < P or x0 + w > W - P or y0 < P or y0 + h > H - P:
            return False
        if any(not (x0 + w < bx or bx + bw < x0 or y0 + h < by or by + bh < y0) for bx, by, bw, bh in boxes):
            return False
        return not any(x0 - 6 < dx < x0 + w + 6 and y0 - 6 < dy < y0 + h + 6 for dx, dy in dots)

    for s, (x, y) in zip(sectors, dots):
        col = QUAD_COLORS[s["quadrant"]]
        name = html.escape(s["sector"])
        w, h = len(s["sector"]) * 7 + 4, 14
        spot = None
        for dx, dy in ((11, -7), (-11 - w, -7), (-w / 2, -24), (-w / 2, 10), (11, -20), (11, 6), (-11 - w, -20), (-11 - w, 6)):
            if free(x + dx, y + dy, w, h):
                spot = (x + dx, y + dy)
                break
        if spot is None:
            spot = (x + 11, y - 7)
        boxes.append((spot[0], spot[1], w, h))
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{col}" stroke="#0f1218" stroke-width="2">'
                   f'<title>{name}: RS {s["rs_ratio"]} · Mom {s["rs_momentum"]} · {s["quadrant"]}</title></circle>')
        out.append(f'<text x="{spot[0] + 2:.1f}" y="{spot[1] + 11:.1f}" fill="#e8ebf2" font-size="12">{name}</text>')
    out.append("</svg>")
    return "".join(out)


def _bar(label: str, pct: float | None) -> str:
    if pct is None:
        return ""
    col = "#3ecf8e" if pct >= 60 else "#ffb547" if pct >= 40 else "#ff6b6b"
    return (f'<div style="display:grid;grid-template-columns:150px 1fr 56px;gap:10px;align-items:center;margin:6px 0">'
            f'<span class="muted">{label}</span><div style="height:10px;background:#1f2430;border-radius:5px;overflow:hidden">'
            f'<div style="width:{max(0, min(100, pct)):.0f}%;height:100%;background:{col}"></div></div><b>{pct:.0f}%</b></div>')


def market_html(res: dict) -> str:
    e = html.escape
    b, br, rg = res["benchmark"], res["breadth"], res["regime"]
    vcls = "go" if rg["verdict"] == "RISK-ON" else "no" if rg["verdict"] == "RISK-OFF" else "wait"
    demo = '<div class="banner">⚠ DEMO data (synthetic) — असली market नहीं।</div>' if res.get("demo") else ""
    pct = lambda x: "—" if x is None else f"{x:+.1f}%"
    kv = lambda k, v: f'<div class="kv"><div class="k">{k}</div><div class="v">{v}</div></div>'
    rows = "".join(
        f'<tr><td><b>{e(s["sector"])}</b></td><td style="color:{QUAD_COLORS[s["quadrant"]]}">{s["quadrant"]}</td>'
        f'<td>{s["rs_ratio"]:.1f}</td><td>{s["rs_momentum"]:.1f}</td><td>{pct(s["ret_1m"])}</td><td>{e(s["trend"])}</td></tr>'
        for s in res["sectors"])
    breadth_html = ""
    if br.get("count"):
        breadth_html = (f'<div class="card"><b>Breadth</b> <span class="muted">({br["count"]} watchlist stocks)</span>'
                        + _bar("Advancers today", br["advancers"] / br["count"] * 100)
                        + _bar("Above EMA20", br["pct_above_ema20"]) + _bar("Above EMA50", br["pct_above_ema50"])
                        + f'<div class="muted">20-day highs {br["new_highs_20"]} · lows {br["new_lows_20"]} → <b style="color:var(--text)">{e(br["mood"])}</b></div></div>')
    notes = "".join(f"<li>{e(n)}</li>" for n in rg["notes"]) or "<li>—</li>"
    return f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Market Trends — {e(b['symbol'])}</title><style>{CSS}</style></head><body><div class="wrap">
{demo}
<div class="card"><div class="row"><div><h1>🌐 Market Trends · {e(b['symbol'])}</h1>
<div class="muted">{e(b['trend'])} · {e(b['regime'])}</div></div><div class="decision {vcls}">{e(rg['verdict'])}</div></div></div>
<div class="card"><div class="grid">
{kv("Last", f"{b['last']:,.2f}")}{kv("1 Week", pct(b['ret_1w']))}{kv("1 Month", pct(b['ret_1m']))}{kv("3 Months", pct(b['ret_3m']))}
{kv("From 52W high", pct(b['from_52w_high_pct']))}{kv("ADX", "—" if b['adx'] is None else f"{b['adx']:.0f}")}
{kv("India VIX", "—" if res.get('vix') is None else f"{res['vix']:.2f}")}{kv("Bias", e(rg['bias']))}{kv("Position size", e(rg['position_size']))}
</div></div>
{breadth_html}
<div class="card"><b>Sector rotation</b> <span class="muted">— Leading → Weakening → Lagging → Improving (clockwise) · tail = पिछले 4 हफ़्ते</span>{_rrg(res['sectors'])}
<table><tr class="muted"><td>Sector</td><td>Quadrant</td><td>RS</td><td>Mom</td><td>1M</td><td>Trend</td></tr>{rows}</table></div>
<div class="card"><b>Game plan</b><ul><li>Preferred setups: {e(', '.join(rg['preferred_setups']))}</li>{notes}</ul></div>
<p class="foot">Trend = EMA 20/50/200, ADX, swing structure. Sector rotation = relative strength vs benchmark (RRG style). यह निवेश सलाह नहीं है।</p>
</div></body></html>"""
