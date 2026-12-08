---
name: trader-backtest
description: Backtester: tests built-in strategies (EMA cross, 20-bar breakout, RSI reversion, Supertrend) on a symbol with ATR stops and R targets, and reports trades, win rate, expectancy, profit factor and max drawdown. Use for 'backtest', 'ye strategy kaam karti hai?', 'which strategy is best for X'.
---

# /trader-backtest — Strategy Backtest

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.md` and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Commands
- Compare all: `python -m tradebrain backtest SYMBOL --interval 1d --range 2y`
- One strategy: `python -m tradebrain backtest SYMBOL --strategy breakout --stop-atr 1.5 --target-r 2 --max-bars 50`

## Steps
1. Use enough history: at least ~100 trades or 1–2 years daily. Fewer than 20 trades is not significant; say so.
2. Rank by expectancy (R per trade), not by win rate.
3. Mention the assumptions: entry at the next bar's open; if stop and target fall in the same bar, the stop counts as hit; charges and slippage are not included.
4. A good result means paper trade it next. Never go straight to real money from a backtest.
5. Save a lesson if the result is clear (`journal lesson --tag backtest`).

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
