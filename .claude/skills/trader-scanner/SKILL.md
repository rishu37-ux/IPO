---
name: trader-scanner
description: Chart scanner. Scans the watchlist or given symbols for breakouts, EMA crosses, Supertrend flips, RSI reversals, VWAP position, volume spikes and NR7 squeezes, then ranks them. Use for 'aaj kya trade karein', 'scan my watchlist', 'best setups today'.
---

# /trader-scanner — Chart Scanner

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Steps
1. Symbols are what the user named, or else the `watchlist` from the brain config.
2. Intraday: `python -m tradebrain scan [SYMBOLS…] --interval 5m`. Swing: `--interval 1d --range 1y`.
3. Show the top 5 by |score| as a table: Symbol, Last, Chg%, RSI, Score, Bias, Signals.
4. Map each signal to a playbook setup (`brain/playbook.md`) and name it.
5. Point out risks: RSI > 75 or < 25 (stretched), `near_resistance` on a long, wide CPR (choppy day).
6. **Filter by trend**: run `python -m tradebrain trend <top names>`. Prefer longs in Leading or Improving RS quadrants and shorts in Lagging ones. Mention the market regime if known.
7. Offer `/trader` on the best 1–2 names. Don't give a plan for all of them; focus matters.

## Tips
- No live data (offline, blocked)? Say so and offer `--demo` for practice or `--csv file.csv`.
- To change the watchlist: `python -m tradebrain brain set watchlist '["RELIANCE","SBIN"]'`.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
