---
name: trader-trends
description: Market trends dashboard. Reads the index trend (EMA 20/50/200, ADX, swing structure), market regime (risk-on, risk-off or choppy), breadth (% above EMA20/50, A/D, new highs and lows), sector rotation (RRG quadrants Leading/Weakening/Lagging/Improving with tails), relative strength and momentum ranking. Use for 'market trend kya hai', 'kaunsa sector chal raha hai', 'sector rotation', 'strong stocks', 'market risk-on hai?'.
---

# /trader-trends — Market Trends & Sector Rotation

Trade *with* the market, not against it. This skill gives the big picture before any single-stock plan.

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Steps
1. **Market dashboard**: `python -m tradebrain market --html reports/market.html`
   - Index trend + regime (trending or range, volatility rank), returns, distance from 52W high
   - Breadth on the watchlist's stocks (indices are excluded)
   - India VIX (live data only)
   - Sector rotation: RS-ratio vs Nifty plus RS-momentum gives the quadrant
   - **REGIME** verdict: RISK-ON / RISK-OFF / MIXED, with bias, size and preferred setups
2. **Stock trends + relative strength**: `python -m tradebrain trend [SYMBOLS…]` ranks by momentum (1M/3M/6M), with each stock's RS quadrant.
3. Explain the rotation cycle: **Improving → Leading → Weakening → Lagging → Improving** (clockwise).
   - Long ideas: stocks in **Leading** sectors, or **Improving** ones that are turning.
   - Avoid fresh longs in **Lagging** sectors; that's where short ideas come from.
4. Watch for divergences: index up with weak breadth means narrow leadership and fragile gains; index down with healthy breadth means narrow selling.
5. Hand-off: name the top 3 stocks from leading sectors, then offer `/trader` or `/trader-scanner` for them.
6. If the regime is RISK-OFF or VIX ≥ 20, remind the user of the size rule (half size) from the regime notes.

## Customise
- Sector list: add `"sectors": {"Name": "SYMBOL", …}` to `brain/config.json` (Yahoo symbols; verify they load).
- Benchmark: `python -m tradebrain brain set benchmark ^NSEBANK` (default ^NSEI, or ^GSPC for US).
- US market: `brain set market US` uses the SPDR sector ETFs (XLK, XLF, …).

## Output template
```
🌐 MARKET — NIFTY 24,xxx · UPTREND · trending · ADX 28
Breadth: 68% > EMA50 · A/D 7/3 → Healthy
Sectors: Leading Bank, Metal · Improving Auto · Lagging IT
REGIME: RISK-ON → long bias, normal size, setups: breakout / vwap_pullback
Top RS stocks: 1) … 2) … 3) …
```

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
