---
name: trader-backtest
description: Backtester and walk-forward optimizer: tests built-in strategies (EMA cross, 20-bar breakout, RSI reversion, Supertrend) on a symbol with ATR stops and R targets, reports trades, win rate, expectancy, profit factor and max drawdown, and tunes stop/target/holding period with out-of-sample checks and an overfit verdict. Use for 'backtest', 'ye strategy kaam karti hai?', 'which strategy is best for X', 'best settings', 'optimize', 'parameters tune karo'.
---

# /trader-backtest — Strategy Backtest + Optimizer

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Commands
- Compare all: `python -m tradebrain backtest SYMBOL --interval 1d --range 2y`
- One strategy: `python -m tradebrain backtest SYMBOL --strategy breakout --stop-atr 1.5 --target-r 2 --max-bars 50`
- Optimize (walk-forward): `python -m tradebrain optimize SYMBOL [--strategy all|breakout…] [--folds 3] [--train 0.5] [--min-trades 10] [--long-only]`
  Defaults to daily bars over 5y. Grid: stop 1/1.5/2/2.5 ATR × target 1/1.5/2/3 R × max bars 10/20/50 (48 combos).

## Steps
1. Use enough history: at least ~100 trades or 1–2 years daily. Fewer than 20 trades is not significant; say so.
2. Rank by expectancy (R per trade), not by win rate.
3. Mention the assumptions: entry at the next bar's open; if stop and target fall in the same bar, the stop counts as hit; charges and slippage are not included.
4. A good result means paper trade it next. Never go straight to real money from a backtest.
5. Save a lesson if the result is clear (`journal lesson --tag backtest`).

## Optimizer: how to read it
- **Walk-forward:** the later half of history is cut into folds. For each fold the params are picked only on the bars before it (IS) and then traded on the fold (OOS). Quote **OOS** numbers; IS numbers are always flattering.
- **Verdicts:** ROBUST (IS and OOS profitable, OOS ≥ half of IS, ≥30% of the grid profitable) · FRAGILE (small or unstable edge) · UNPROVEN (OOS profit but no IS edge, likely luck) · OVERFIT (IS good, OOS failed) · NO EDGE · TOO FEW TRADES.
- **GRID+%** is the share of all 48 combos that were profitable. High means the edge does not depend on one lucky setting.
- **DEFAULT** is the OOS result of plain 1.5 ATR / 2R / 50 bars. If optimized barely beats default, keep the default (simpler).
- "(params changed across folds)" means the best setting keeps moving: prefer a middle value, not the extreme.
- Only ROBUST results go to paper trading. Write the chosen params into `brain/playbook.md` for that setup, and re-run the optimizer every few months.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
