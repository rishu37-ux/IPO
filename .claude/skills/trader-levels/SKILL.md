---
name: trader-levels
description: Support and resistance levels: classic pivots (P, R1–R3, S1–S3), CPR with a narrow/wide day-type read, previous-day high/low/close and clustered swing levels. Use for 'levels batao', 'support resistance', 'CPR kya hai aaj'.
---

# /trader-levels — Pivots · CPR · S/R

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Steps
1. `python -m tradebrain levels SYMBOL` (intraday data gives today's levels from yesterday; with `--interval 1d` the levels are for the next session).
2. Present the levels sorted top to bottom, with the current price marked.
3. CPR read: **narrow** means a trending day is likely (breakout setups), **wide** means a range or sideways day (mean reversion, smaller size).
4. Price above TC is a bullish bias, below BC is bearish, inside CPR is no-trade or wait.
5. Swing levels with more touches are stronger. Flag levels close to each other as a zone.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
