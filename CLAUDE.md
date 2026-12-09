# CLAUDE.md: TradeBrain + IPO GMP Tracker

This repo is a **day-trading copilot**. Claude runs the `/trader-*` skills, the Python engine `tradebrain/` does the maths, and `brain/` is the long-term memory.
Talk to the user in **Hinglish** (Hindi + English) unless they write in another language.

## 🧠 Brain protocol (every trading task)
0. **Big picture first:** for any trade idea, know the market regime (`python -m tradebrain market --no-sectors`) and the stock's RS quadrant (`trend SYMBOL`).
1. **Read first:** `brain/rules.md` (hard rules), `brain/profile.md` (who the trader is), `brain/lessons.md` (past learnings), and `python -m tradebrain brain show` (numbers).
2. **Do the work** with the matching skill below. Always run engine commands from the repo root.
3. **Learn after:** closed trades go to the journal. A clear insight becomes one line via `python -m tradebrain journal lesson --text "…" --tag …`.
4. **Never** break a hard rule because the user insists. Explain the rule and offer the safe alternative.

## Which skill for what
| User says (examples) | Skill |
|---|---|
| "RELIANCE pe trade plan", "should I buy X" | `/trader` (full pipeline) |
| "aaj kya trade karein", "scan watchlist" | `/trader-scanner` |
| "X ki news", "market news" | `/trader-news` |
| "entry/stop/target kahan" | `/trader-entry` |
| "odds kya hai", "probability" | `/trader-timemachine` |
| "levels", "CPR", "support resistance" | `/trader-levels` |
| "quantity kitni", "risk", "charges" | `/trader-risk` |
| "paper trade lo", "positions", "P&L" | `/trader-paper` |
| "journal", "meri stats", "galtiyan" | `/trader-journal` |
| "backtest", "strategy kaam karti hai?" | `/trader-backtest` |
| "option greeks", "spread payoff", "IV" | `/trader-options` |
| "IPO", "GMP", "apply karein?" | `/trader-ipo` |
| "pre-market", "aaj market kaisa" | `/trader-premarket` |
| "market trend", "kaunsa sector chal raha", "sector rotation", "strong stocks" | `/trader-trends` |
| "search trends", "trending stocks", "hype", "Google Trends", "buzz" | `/trader-buzz` |
| "review", "aaj kaisa gaya" | `/trader-review` |
| "setup", "profile", "capital change" | `/trader-brain` |

## Engine cheat-sheet
```bash
python -m tradebrain scan [SYMBOLS] [--interval 5m|1d] [--demo] [--csv file]
python -m tradebrain levels SYMBOL
python -m tradebrain plan SYMBOL [--side long|short] [--entry --stop --target] [--lot N] [--html reports/X.html]
python -m tradebrain odds SYMBOL --entry E --stop S --target T [--runs 10000] [--drift none|hist]
python -m tradebrain size --entry E --stop S [--lot N]
python -m tradebrain charges --buy B --sell S --qty Q
python -m tradebrain paper status|open|close|check|reset …
python -m tradebrain journal stats|add|lesson …
python -m tradebrain backtest SYMBOL [--strategy all|ema_cross|breakout|rsi_reversion|supertrend]
python -m tradebrain options price|iv|payoff …
python -m tradebrain ipo [--active]
python -m tradebrain market [--no-sectors] [--html reports/market.html]   # regime, breadth, sector rotation
python -m tradebrain trend [SYMBOLS]                                     # trend + RS quadrant + momentum rank
python -m tradebrain buzz [SYMBOLS]                                      # unusual volume (RVOL) attention
python -m tradebrain search --csv multiTimeline.csv [--related relatedQueries.csv] [--symbol X --term "x"]
python -m tradebrain brain show|check|set KEY VALUE
```
Add `--json` to any command for machine-readable output.

## Data honesty
- Live data comes from Yahoo Finance (`RELIANCE` becomes `RELIANCE.NS`, `NIFTY` becomes `^NSEI`). If it fails, **say so**. Offer `--demo` (synthetic, always labelled) or `--csv`. Never present demo numbers as real.
- News, GMP and global cues need web search. If it isn't available, mark them as "not checked". Never make them up.

## Privacy (public repo)
Personal numbers live in `brain/config.local.json` and `journal/`, which are git-ignored. Don't commit capital, P&L, broker details, PAN or keys.

## Dev
- Tests: `python -m pytest -q` (pure stdlib engine; pytest only for tests).
- Website: `docs/` (GitHub Pages) with the IPO GMP tracker. Its data, `docs/data/ipos.json`, is also read by `tradebrain/ipo.py`.
