# CLAUDE.md: TradeBrain + IPO GMP Tracker

This repo is a **day-trading copilot**. Claude runs the `/trader-*` skills, the Python engine `tradebrain/` does the maths, and `brain/` is the long-term memory.
Talk to the user in **Hinglish** (Hindi + English) unless they write in another language.

## 🧠 Brain protocol (every trading task)
0. **Big picture first:** for any trade idea, know the market regime (`python -m tradebrain market --no-sectors`) and the stock's RS quadrant (`trend SYMBOL`).
1. **Read first:** `brain/rules.md` (hard rules), `brain/profile.local.md` (who the trader is; falls back to the `brain/profile.md` template), `brain/lessons.md` (past learnings), and `python -m tradebrain brain show` (numbers).
2. **Do the work** with the matching skill below. Always run engine commands from the repo root.
3. **Learn after:** closed trades go to the journal. A clear insight becomes one line via `python -m tradebrain journal lesson --text "…" --tag …`.
4. **Never** break a hard rule because the user insists. Explain the rule and offer the safe alternative.

## Which skill for what
| User says (examples) | Skill |
|---|---|
| "kisme invest karun", "kaunsa IPO lun", "kitne time ke liye", "agents se pucho", "best picks" | `/trader-agents` (15-agent council) |
| "RELIANCE pe trade plan", "should I buy X" | `/trader` (full pipeline) |
| "aaj kya trade karein", "scan watchlist" | `/trader-scanner` |
| "X ki news", "market news" | `/trader-news` |
| "entry/stop/target kahan" | `/trader-entry` |
| "odds kya hai", "probability" | `/trader-timemachine` |
| "levels", "CPR", "support resistance" | `/trader-levels` |
| "quantity kitni", "risk", "charges" | `/trader-risk` |
| "paper trade lo", "positions", "P&L" | `/trader-paper` |
| "journal", "meri stats", "galtiyan" | `/trader-journal` |
| "backtest", "strategy kaam karti hai?", "best settings", "optimize" | `/trader-backtest` |
| "option greeks", "spread payoff", "IV", "option chain", "PCR", "max pain", "OI" | `/trader-options` |
| "IPO", "GMP", "apply karein?" | `/trader-ipo` |
| "pre-market", "aaj market kaisa", "morning brief" | `/trader-premarket` |
| "market trend", "kaunsa sector chal raha", "sector rotation", "strong stocks" | `/trader-trends` |
| "search trends", "trending stocks", "hype", "Google Trends", "buzz" | `/trader-buzz` |
| "alert lagao", "jab X cross kare batana", "Telegram pe bhejo" | `/trader-alerts` |
| "Zerodha/Kite connect", "Upstox", "live data", "access token" | `/trader-broker` |
| "auto trade", "server pe chalao", "khud buy/sell kare", "autopilot", "cloud", "kill switch" | `/trader-autopilot` |
| "FII DII", "institutional flows", "delivery %", "smart money" | `/trader-flows` |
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
python -m tradebrain paper status|open|order|cancel|close|check|reset … [--live]   # order = trigger + next-day limit; check --live replays daily high/low
python -m tradebrain journal stats|add|lesson …
python -m tradebrain backtest SYMBOL [--strategy all|ema_cross|breakout|rsi_reversion|supertrend]
python -m tradebrain options price|iv|payoff …
python -m tradebrain ipo [--active]
python -m tradebrain market [--no-sectors] [--html reports/market.html]   # regime, breadth, sector rotation
python -m tradebrain trend [SYMBOLS]                                     # trend + RS quadrant + momentum rank
python -m tradebrain buzz [SYMBOLS]                                      # unusual volume (RVOL) attention
python -m tradebrain search --csv multiTimeline.csv [--related relatedQueries.csv] [--symbol X --term "x"]
python -m tradebrain optimize SYMBOL [--strategy all|…] [--folds 3] [--min-trades 10] [--long-only]   # walk-forward tuning
python -m tradebrain alert add|list|remove|check|test … [--notify] [--loop SECONDS]
python -m tradebrain brief [--html F] [--md F] [--send] [--dry-run]     # daily pre-market brief
python -m tradebrain broker status|ltp|login-url|token [--broker kite|upstox]
python -m tradebrain chain [NIFTY] [--source nse|upstox] [--csv F] [--demo]  # PCR, max pain, OI walls, build-up
python -m tradebrain flows show|fetch|add|demo [--fii X --dii Y]         # FII/DII cash flows
python -m tradebrain delivery show|top|fetch|import [SYMBOLS]            # delivery % from NSE bhavcopy
python -m tradebrain publish [--demo]                                    # docs/data/market.json for the website
python -m tradebrain agents run|publish|graph|explain T|note T|scorecard [--demo] [--verbose]   # 15-agent council
python -m tradebrain autopilot run|once|status|gates|mode M|kill|flatten|resume|test-order SYM   # suggest/paper/live loop
python -m tradebrain serve [--host --port]                               # broker login callback + /status + /kill
python -m tradebrain brain show|check|set KEY VALUE
```
Claude subagents in `.claude/agents/` (`research-scout`, `ipo-gmp-updater`) feed web research into the council via `agents note` / `docs/data/ipos.json`.
Data source per command: `--source yahoo|kite|upstox` (default `data_source` in brain config). Broker/Telegram/SMTP credentials come **only** from environment variables (see README).
Add `--json` to any command for machine-readable output.

## Data honesty
- Live data comes from Yahoo Finance (`RELIANCE` becomes `RELIANCE.NS`, `NIFTY` becomes `^NSEI`). If it fails, **say so**. Offer `--demo` (synthetic, always labelled) or `--csv`. Never present demo numbers as real.
- News, GMP and global cues need web search. If it isn't available, mark them as "not checked". Never make them up.

## Privacy (public repo)
Personal numbers live in `brain/config.local.json`, the personal profile in `brain/profile.local.md`, and trades in `journal/`: all git-ignored. Don't commit capital, P&L, broker details, PAN, keys or the trader's profile (`brain/profile.md` is only the public template).

## Dev
- Tests: `python -m pytest -q` (pure stdlib engine; pytest only for tests).
- Website: `docs/` (GitHub Pages): IPO GMP tracker (`index.html`, data `docs/data/ipos.json`, also read by `tradebrain/ipo.py`), market dashboard (`market.html`, data `docs/data/market.json` from `publish`), agents council (`agents.html`, data `docs/data/agents.json` from `agents publish`, sanitized: no qty/₹ risk) and daily brief (`docs/brief/`).
- Agents: `tradebrain/agents/` — `core.py` (bus, base class, relations, full mesh), `roster.py` (15 agents), `council.py` (rounds, decisions, summary, scorecard → `journal/agents_history.json`, research notes → `docs/data/research.json`).
- Autopilot: `execution.py` (one order interface: PaperBroker/KiteBroker/UpstoxBroker, LIMIT/SL only), `autopilot.py` (`tick()` is pure; state `journal/autopilot.json`; live only when `live_gates()` is empty, otherwise paper), `server.py` (login callback checks `KITE_USER_ID`/`UPSTOX_USER_ID`). Deploy files and guide in `deploy/`. Never weaken the live gates or add MARKET orders/automated password-TOTP login.
- Automation: `.github/workflows/daily-brief.yml` (weekdays 08:45 IST: flows fetch → brief --send → publish → agents publish → commit) and `tests.yml`.
