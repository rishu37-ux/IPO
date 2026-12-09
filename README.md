# 📈 TradeBrain: Claude Day-Trader Skills + IPO GMP Tracker

**21 Claude skills + 15-agent AI council + a Python engine + a 🧠 brain (memory) + website + daily auto-brief** for day trading and IPOs in the Indian market (NSE/BSE), with US stocks supported too.
Paper trading by default. Free, no signup; API keys (broker, Telegram) optional.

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
| 10 | `/trader-backtest` | 4 strategies backtest + **walk-forward optimizer** (best stop/target/holding, overfit verdict) |
| 11 | `/trader-options` | **Option chain** (PCR, max pain, OI walls, build-up, expected move) + Black-Scholes Greeks, IV, payoff |
| 12 | `/trader-ipo` | **IPO GMP analyst**: score, allotment chance, listing-gain estimate |
| 13 | `/trader-premarket` | Morning brief + **auto daily brief** (Telegram/email, GitHub Actions) |
| 14 | `/trader-review` | EOD/weekly review, which updates the brain |
| 15 | `/trader-brain` | Onboarding, profile, capital/risk settings, health check |
| 16 | `/trader-trends` | **Market trends**: index trend + regime (risk-on/off), breadth, **sector rotation (RRG)**, relative strength, momentum ranking |
| 17 | `/trader-buzz` | **Search trends**: Google Trends spikes & hype phase, rising/breakout queries, unusual-volume attention, buzz-vs-price read |
| 18 | `/trader-alerts` | **Alerts**: price, % move, RSI, breakout, RVOL, IPO GMP → **Telegram / email** |
| 19 | `/trader-broker` | **Zerodha Kite / Upstox** data: accurate NSE candles + live LTP |
| 20 | `/trader-flows` | **FII/DII flows** (streaks, mood) + **delivery %** from NSE bhavcopy (accumulation/distribution) |
| 21 | `/trader-agents` | **🤖 Agents council**: 15 agents peer-to-peer bahas karke batate hain kaunsa IPO / share, **kitne time ke liye** (listing-day / swing / positional / long-term), kitne lots/shares, exit plan, review calendar |
| 22 | `/trader-autopilot` | **☁️ Autopilot (cloud server)**: agents ka plan roz Telegram pe → `suggest` / `paper` (live prices) / `live` (Kite/Upstox orders, broker-side stop-loss, sirf rule-1 gates pass hone par). Guide: [`deploy/README.md`](deploy/README.md) |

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

📦 Step-by-step guide (keys, website, auto-brief, server): [`INSTALL.md`](INSTALL.md)

## Engine directly (बिना Claude के)

```bash
python -m tradebrain scan --demo                      # watchlist scan (demo data)
python -m tradebrain plan TMPV --html reports/tmpv.html
python -m tradebrain levels NIFTY
python -m tradebrain odds SBIN --entry 800 --stop 792 --target 816
python -m tradebrain size --entry 1500 --stop 1485
python -m tradebrain charges --buy 1500 --sell 1530 --qty 60
python -m tradebrain paper open INFY --qty 50 --entry 1500 --stop 1480 --target 1540 --setup breakout
python -m tradebrain paper order HDFCBANK --trigger 875 --entry 877 --qty 7 --stop 843 --target 945 --setup breakout  # close > 875 pe agle din limit
python -m tradebrain paper check --live                   # shaam ko: orders fill/skip + stop/target (din ka high/low)
python -m tradebrain backtest HDFCBANK --interval 1d --range 2y
python -m tradebrain options payoff --spot 24000 --legs "+1 call 24000 @120, -1 call 24200 @50" --lot 75
python -m tradebrain ipo --active
python -m tradebrain brain check
python -m tradebrain market --html reports/market.html   # market regime + sector rotation chart
python -m tradebrain trend RELIANCE TCS INFY             # trend, RS quadrant, momentum rank
python -m tradebrain buzz                                # unusual volume leaders
python -m tradebrain search --csv multiTimeline.csv --related relatedQueries.csv --symbol IRFC
python -m tradebrain optimize HDFCBANK                    # walk-forward strategy optimizer
python -m tradebrain alert add RELIANCE --above 3000 --note "breakout"
python -m tradebrain alert check --notify --loop 300     # market hours me har 5 min
python -m tradebrain brief --html reports/brief.html --send
python -m tradebrain chain NIFTY                         # option chain (NSE) · --demo offline
python -m tradebrain flows fetch && python -m tradebrain flows
python -m tradebrain delivery fetch --days 20 && python -m tradebrain delivery top
python -m tradebrain broker status                       # Kite/Upstox connection check
python -m tradebrain publish                             # website market dashboard data
```

### 🤖 Agents council
15 specialist agents, har agent baaki sab se **seedha (peer-to-peer) juda** hai. Kuch rishte typed hain: *feeds* (data deta hai), *confirms* (cross-check), *challenges* (counter-view), *vetoes* (rule toote to rok), *advises* (final faisle ko salah).

| Agent | Kaam |
|---|---|
| 🌡️ Market Mood | Nifty trend + breadth → RISK-ON / OFF / CHOPPY |
| 🧭 Sector Rotation | Sector RRG; stock/IPO ka sector hot hai ya thanda |
| 🏦 Smart Money | FII/DII flows, delivery % |
| 📈 Chart Reader | Trend + scanner signals |
| 🚀 Momentum / RS | Momentum rank, Nifty ke mukable strength |
| 🔊 Crowd Watcher | Unusual volume (RVOL) |
| 🧪 Backtester | Walk-forward: is stock pe kis strategy ka edge, trade kitne din chalta tha |
| 🎲 Time Machine | Entry/stop/target + odds |
| 🆕 IPO Analyst | GMP, GMP trend, subscription, SME risk, GMP accuracy |
| ⏳ Listing Strategist | IPO me kitne lots, listing-day exit ya partial hold |
| 📰 News & Research | Claude ki web research ke notes (`agents note`) |
| 🧠 Coach | Aapke journal se galtiyan → size |
| 😈 Devil's Advocate | Har pick pe counter-argument, seedha agent se sawal |
| 🛡️ Risk Officer | Brain ke hard rules, veto, position size |
| 👔 Chief Advisor | Votes × weight × trust → final call + brief summary + allocation |

Bahas 4 rounds me hoti hai (observe → react/ask peers → verify + challenge → risk + decide). Har message `docs/agents.html` pe dikhta hai. Live data pe roz chalne se **scorecard** banta hai: jo agent zyada sahi, uska vote weight badhta hai (learning).

```bash
python -m tradebrain agents run            # summary + IPO + shares calls
python -m tradebrain agents explain HDFCBANK  # ek stock/IPO ki poori bahas
python -m tradebrain agents graph          # agents + relations
python -m tradebrain agents publish        # website ke liye (qty/₹ risk publish nahi hota)
```

### 🔐 Keys & alerts setup (optional, sirf environment variables)
Keys kabhi bhi file me commit **na** karein. Terminal me `export` karein ya GitHub → Settings → Secrets and variables → Actions me daalein.

| Kaam | Variables |
|---|---|
| Telegram | `TELEGRAM_BOT_TOKEN` (@BotFather se), `TELEGRAM_CHAT_ID` |
| Email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` (Gmail app password), `ALERT_EMAIL_TO`, optional `ALERT_EMAIL_FROM` |
| Zerodha Kite | `KITE_API_KEY`, `KITE_API_SECRET`, `KITE_ACCESS_TOKEN` (roz subah: `broker login-url` → login → `broker token --code …`) |
| Upstox | `UPSTOX_API_KEY`, `UPSTOX_API_SECRET`, `UPSTOX_REDIRECT_URI`, `UPSTOX_ACCESS_TOKEN` |

Broker connect hone ke baad `python -m tradebrain brain set data_source kite` (ya `upstox`)।

### ☁️ Autopilot: server pe 24×7
```bash
python -m tradebrain autopilot mode suggest|paper|live [--broker kite|upstox]
python -m tradebrain autopilot run            # loop: 09:20 agents → entries → broker-side stop → exits → EOD
python -m tradebrain autopilot status|gates   # kya chal raha hai, live kyun band hai
python -m tradebrain autopilot kill|flatten|resume [--running]
python -m tradebrain serve                    # roz ka broker login callback + /status + /kill
```
Live orders sirf tab: brain `mode` live + 30 paper trades with positive expectancy (rule 1) + `TRADEBRAIN_LIVE_CONFIRM=YES` + aaj ka broker token. Static IP (SEBI, 1 Apr 2026 se), Docker/systemd/HTTPS setup: [`deploy/README.md`](deploy/README.md). Live order code asli account pe test nahi hua hai: pehle `autopilot test-order SYMBOL --yes`.

### ⏰ Daily auto-brief (GitHub Actions)
`.github/workflows/daily-brief.yml` har weekday 08:45 IST pe FII/DII fetch, brief bana ke Telegram/email pe bhejta hai, aur website ka data (`docs/brief/`, `docs/data/market.json`) update karke commit karta hai।
Enable: repo → Actions → workflows enable karein → upar wale Telegram/SMTP secrets daalein → "Run workflow" se test karein।
Note: GitHub ke servers se Yahoo/NSE kabhi-kabhi block ho sakte hain; tab brief us section ko "not available" dikhata hai, fake data nahi।

### 🔎 Search trends कैसे लाएँ
[trends.google.com](https://trends.google.com) → Explore → terms डालें (जैसे `ipo gmp`, stock या IPO का नाम, `solar stocks`) → Region: India → हर chart के ऊपर **⬇ download**।
`multiTimeline.csv` (interest over time) और `relatedQueries.csv` (rising/breakout searches) को `search` command में दें। Format के examples `tests/fixtures/` में हैं (synthetic)।

- **Live data:** Yahoo Finance (`RELIANCE` → `RELIANCE.NS`, `NIFTY` → `^NSEI`, `BANKNIFTY` → `^NSEBANK`). US stocks के लिए `python -m tradebrain brain set market US`।
- **Offline:** `--demo` (synthetic data, हमेशा "DEMO" label के साथ) या `--csv yourfile.csv` (Date, Open, High, Low, Close, Volume)।

## 🌐 Website (`docs/`)
- **IPO GMP Tracker** (`index.html`): open, upcoming, closed और listed IPOs: GMP, est. listing gain, subscription, GMP trend chart, profit calculator, dark mode, browser में IPO data add/edit/export।
- **Agents council** (`agents.html`): Chief Advisor summary, IPO/share calls with holding period, agent network graph, poori bahas ka log, review calendar, scorecard. Data: `python -m tradebrain agents publish`।
- **Market dashboard** (`market.html`): regime, index trends, breadth, sector rotation, momentum leaders, FII/DII. Data: `python -m tradebrain publish`।
- **Daily brief** (`brief/`): roz ka pre-market brief।

- Local: `cd docs && python -m http.server 8000` → http://localhost:8000
- GitHub Pages: Settings → Pages → *Deploy from branch* → `main` / `docs`
- Data: `docs/data/ipos.json`, `market.json`, `flows.json`। **अभी इनमें demo (काल्पनिक) data है, page पर DEMO label दिखता है।** असली data: `/trader-ipo`, `publish`, `flows fetch`, या daily-brief workflow।

## Privacy
Repo public है। Personal settings `brain/config.local.json` में, आपका profile `brain/profile.local.md` में और trades `journal/` में रहते हैं। ये तीनों `.gitignore` में हैं, इसलिए commit नहीं होंगे।

## Project layout
```
.claude/skills/     22 trader skills (SKILL.md)
.claude/agents/     Claude subagents: research-scout, ipo-gmp-updater
brain/              rules, profile, playbook, market knowledge, lessons, config
tradebrain/         Python engine (stdlib only): data, indicators, levels, scanner, plan,
                    timemachine, risk, paper, journal, backtest (+optimizer), options, ipo, report,
                    trends, searchtrends, alerts, notify, brief, broker, optionchain, flows, publish, cli,
                    agents/ (core, roster, council), execution (paper/Kite/Upstox orders),
                    autopilot (server loop), server (login callback + control)
deploy/             Dockerfile, compose, Caddy (HTTPS), systemd units, env example, cloud guide
.github/workflows/  tests + daily-brief automation
docs/               website: IPO GMP tracker, market dashboard, agents council, daily brief (GitHub Pages)
tests/              pytest suite
CLAUDE.md           Claude के लिए routing + brain protocol
```

## Tests
```bash
python -m pytest -q
```
