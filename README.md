# 📈 TradeBrain: Claude Day-Trader Skills + IPO GMP Tracker

**17 Claude skills + a Python engine + a 🧠 brain (memory)** for day trading and IPOs in the Indian market (NSE/BSE), with US stocks supported too.
Paper trading by default. Free, no signup, no API key.

> ⚠️ **Not financial advice.** यह tool सिर्फ सीखने और analysis के लिए है। Trading में पैसा डूब सकता है।

```
TRADE PLAN   ✓ SETUP   ✓ NEWS   ✓ ENTRY   ✓ TARGET   ✓ STOP   ✓ SIZE   ✓ ODDS   →  GO (paper) / WAIT / NO-TRADE
```

## Kya milta hai?

| # | Skill | काम |
|---|-------|-----|
| 1 | `/trader` | **Full trade plan**: सारे steps एक साथ, HTML report के साथ |
| 2 | `/trader-scanner` | Chart scanner: breakout, EMA cross, Supertrend, RSI, VWAP, volume spike, NR7 |
| 3 | `/trader-news` | News monitor: results, block deals, RBI/SEBI/Fed; bullish/bearish tagging |
| 4 | `/trader-entry` | Entry · Exit · Stop: structure-based stop, R:R target, T1 partial |
| 5 | `/trader-timemachine` | **10,000 replays** Monte Carlo: target vs stop odds, expected R, fan chart |
| 6 | `/trader-levels` | Pivots, **CPR** (narrow/wide day), swing support/resistance |
| 7 | `/trader-risk` | Position size, max loss, **Indian charges** (STT, GST, stamp…), daily loss limit |
| 8 | `/trader-paper` | Paper trading ledger: rules enforced, auto stop/target exits |
| 9 | `/trader-journal` | Journal, stats (win rate, PF, R, drawdown, best/worst setup), lessons |
| 10 | `/trader-backtest` | 4 strategies backtest: expectancy, profit factor, drawdown |
| 11 | `/trader-options` | Black-Scholes Greeks, IV, spread/straddle payoff |
| 12 | `/trader-ipo` | **IPO GMP analyst**: score, allotment chance, listing-gain estimate |
| 13 | `/trader-premarket` | Morning brief: global cues, Nifty/BankNifty CPR, VIX, game plan |
| 14 | `/trader-review` | EOD/weekly review, which updates the brain |
| 15 | `/trader-brain` | Onboarding, profile, capital/risk settings, health check |
| 16 | `/trader-trends` | **Market trends**: index trend + regime (risk-on/off), breadth, **sector rotation (RRG)**, relative strength, momentum ranking |
| 17 | `/trader-buzz` | **Search trends**: Google Trends spikes & hype phase, rising/breakout queries, unusual-volume attention, buzz-vs-price read |

### 🧠 Brain kya hai?
`brain/` folder Claude की memory है: आपके **hard rules**, **profile**, **playbook (setups)**, **market knowledge** और **lessons**।
हर skill काम से पहले brain पढ़ती है और काम के बाद सीखी बात `brain/lessons.md` में लिखती है। इससे हर बार Claude बेहतर होता जाता है। Details: [`brain/README.md`](brain/README.md)।

## Setup (2 मिनट)

1. **Claude Code** में यह repo खोलें:
   ```bash
   git clone https://github.com/rishu37-ux/IPO.git && cd IPO
   claude
   ```
   Skills `.claude/skills/` से अपने आप load हो जाती हैं। पहली बार `/trader-brain` चलाएँ, जो आपका profile और risk settings set करेगा।
2. बस बोलिए: _"RELIANCE pe intraday trade plan banao"_, _"aaj ke IPO mein apply karun?"_, _"meri watchlist scan karo"_.

Python 3.10+ चाहिए। Engine में कोई extra package नहीं लगता (tests के लिए `pytest`)।

## Engine directly (बिना Claude के)

```bash
python -m tradebrain scan --demo                      # watchlist scan (demo data)
python -m tradebrain plan TATAMOTORS --html reports/tm.html
python -m tradebrain levels NIFTY
python -m tradebrain odds SBIN --entry 800 --stop 792 --target 816
python -m tradebrain size --entry 1500 --stop 1485
python -m tradebrain charges --buy 1500 --sell 1530 --qty 60
python -m tradebrain paper open INFY --qty 50 --entry 1500 --stop 1480 --target 1540 --setup breakout
python -m tradebrain backtest HDFCBANK --interval 1d --range 2y
python -m tradebrain options payoff --spot 24000 --legs "+1 call 24000 @120, -1 call 24200 @50" --lot 75
python -m tradebrain ipo --active
python -m tradebrain brain check
python -m tradebrain market --html reports/market.html   # market regime + sector rotation chart
python -m tradebrain trend RELIANCE TCS INFY             # trend, RS quadrant, momentum rank
python -m tradebrain buzz                                # unusual volume leaders
python -m tradebrain search --csv multiTimeline.csv --related relatedQueries.csv --symbol IRFC
```

### 🔎 Search trends कैसे लाएँ
[trends.google.com](https://trends.google.com) → Explore → terms डालें (जैसे `ipo gmp`, stock या IPO का नाम, `solar stocks`) → Region: India → हर chart के ऊपर **⬇ download**।
`multiTimeline.csv` (interest over time) और `relatedQueries.csv` (rising/breakout searches) को `search` command में दें। Format के examples `tests/fixtures/` में हैं (synthetic)।

- **Live data:** Yahoo Finance (`RELIANCE` → `RELIANCE.NS`, `NIFTY` → `^NSEI`, `BANKNIFTY` → `^NSEBANK`). US stocks के लिए `python -m tradebrain brain set market US`।
- **Offline:** `--demo` (synthetic data, हमेशा "DEMO" label के साथ) या `--csv yourfile.csv` (Date, Open, High, Low, Close, Volume)।

## 🌐 IPO GMP Tracker website (`docs/`)
Open, upcoming, closed और listed IPOs की list: GMP, est. listing gain, subscription, GMP trend chart, profit calculator, dark mode, और browser में ही IPO data add/edit/export करने की सुविधा।

- Local: `cd docs && python -m http.server 8000` → http://localhost:8000
- GitHub Pages: Settings → Pages → *Deploy from branch* → `main` / `docs`
- Data: `docs/data/ipos.json`। **अभी इसमें demo (काल्पनिक) IPOs हैं।** असली data डालें, या `/trader-ipo` से update करवाएँ।

## Privacy
Repo public है। Personal settings `brain/config.local.json` में और trades `journal/` में रहते हैं। ये दोनों `.gitignore` में हैं, इसलिए commit नहीं होंगे।

## Project layout
```
.claude/skills/     15 trader skills (SKILL.md)
brain/              rules, profile, playbook, market knowledge, lessons, config
tradebrain/         Python engine (stdlib only): data, indicators, levels, scanner, plan,
                    timemachine, risk, paper, journal, backtest, options, ipo, report, cli
docs/               IPO GMP tracker website (GitHub Pages)
tests/              pytest suite
CLAUDE.md           Claude के लिए routing + brain protocol
```

## Tests
```bash
python -m pytest -q
```
