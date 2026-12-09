---
name: trader-premarket
description: Pre-market briefing before 9:15 IST: global cues, Nifty and Bank Nifty levels and CPR, India VIX, FII/DII flows, events today, and the top watchlist setups, ending in a game plan for the day. Use for 'aaj market kaisa rahega', 'pre-market', 'morning brief'.
---

# /trader-premarket — Morning Brief

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Fast path
`python -m tradebrain brief --html reports/brief.html` builds the whole brief in one go: market regime, sectors, Nifty/BankNifty levels, top setups, unusual volume, FII/DII, IPOs and the lesson of the day. Add `--send` to push it to Telegram or email. Then add the web-search parts below (global cues, news) on top.

**Automatic every weekday:** the GitHub workflow `.github/workflows/daily-brief.yml` runs at 08:45 IST, sends the brief (if `TELEGRAM_*` or `SMTP_*` repo secrets are set) and updates `docs/brief/` and the website data. Turn it on with Actions → daily-brief → Enable, and use *Run workflow* to test.

## Steps
1. **Global cues** (web search if available): US close, Asian markets, GIFT Nifty, crude, USD/INR, US 10Y. Don't invent numbers; if not found, say "not checked".
2. **Market trend + sectors**: `python -m tradebrain market --html reports/market.html` (regime, breadth, sector rotation). Name today's leading and lagging sectors.
3. **Buzz**: `python -m tradebrain buzz --interval 1d` for unusual-volume names from yesterday; web-search "stocks in news today" if available.
4. **Index levels**: `python -m tradebrain levels NIFTY` and `python -m tradebrain levels BANKNIFTY` (pivots, CPR type).
5. **Volatility**: India VIX (`python -m tradebrain scan INDIAVIX --interval 1d`). VIX up means smaller size.
6. **Events today**: results, RBI, expiry, data releases (via `/trader-news`).
7. **Watchlist**: `python -m tradebrain scan --interval 1d`, top 3 candidates.
8. **Game plan**: day type (trend or range from CPR), bias, max trades today, the rule to focus on today (pick from lessons).

## Output
```
☀️ Pre-market — DATE
Global: …   VIX: …   Events: …
Regime: RISK-ON/OFF/MIXED · Leading sectors … · Lagging …
NIFTY CPR narrow/wide · bias … · key levels …
Buzz: unusual volume in …
Top setups: 1) … 2) … 3) …
Today's rule: …
```

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
