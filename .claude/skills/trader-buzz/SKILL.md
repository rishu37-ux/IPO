---
name: trader-buzz
description: Search trends and buzz tracker. Analyses Google Trends exports (interest-over-time spikes, z-score, hype phase, rising and breakout related queries), finds unusual-volume (RVOL) attention leaders, web-searches what's trending, and combines buzz with price into reads like EARLY INTEREST, MOMENTUM CONFIRMED or CROWDED. Use for 'search trends', 'kya trend kar raha hai', 'trending stocks', 'hype', 'Google Trends', 'log kya search kar rahe hain'.
---

# /trader-buzz — Search Trends & Attention

Buzz tells you **what the crowd is looking at**. Early interest can be an edge; peak hype is usually where latecomers buy the top.

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Sources (use what's available, and say which you used)
1. **Volume attention (always available with price data)**: `python -m tradebrain buzz [SYMBOLS…]`
   RVOL = today's volume ÷ 20-day average. ≥ 1.8 is HIGH and ≥ 3 is EXTREME; RVOL5 = 5-day build-up.
2. **Google Trends (user's export)**: ask the user to open trends.google.com → Explore → add up to 5 terms (stock or IPO names, themes like "solar stocks", "ipo gmp") → region India → **⬇ download** each widget:
   - Interest over time: `python -m tradebrain search --csv multiTimeline.csv [--symbol RELIANCE --term "reliance"]`
   - Related queries: `python -m tradebrain search --related relatedQueries.csv` (RISING and **Breakout** queries are new themes)
3. **Web search (if available)**: "trending stocks today India", "most searched stocks", "top gainers volume NSE today", social or news buzz. Report what you found with source and time. **Never invent trending lists.** If search isn't available, say "not checked".

## How to read it
| Phase | Meaning | Action |
|---|---|---|
| 📈 RISING | interest accelerating, z ≥ 1 | early; wait for price confirmation (breakout/VWAP) |
| 🔥 PEAK HYPE | z ≥ 2 and near the all-time peak | crowded; don't chase, tighten stops, book partials |
| 📉 FADING | below 50% of peak and falling | story ending; avoid momentum longs |
| 🧊 BELOW NORMAL | interest unusually low | contrarian watchlist |

The combined reads come from `attention_vs_price`: **MOMENTUM CONFIRMED**, **EARLY INTEREST**, **LATE-STAGE MOMENTUM**, **CROWDED**, **PANIC / BAD-NEWS BUZZ**, **SMART-MONEY FOOTPRINT?**, **DISTRIBUTION?**

## Steps
1. Run `buzz` on the watchlist (or the user's symbols) for unusual-volume leaders.
2. If the user has Trends CSVs, run `search`, then compare the hottest term with its stock (`--symbol`).
3. Rising or breakout related queries can be **new themes**: map them to stocks or IPOs and offer `/trader-trends` (is the sector leading?) and `/trader` for a plan.
4. IPOs: a sharp rise in "<name> ipo gmp" searches often means heavy retail demand. Mention it in `/trader-ipo` (it raises oversubscription and lowers allotment odds).
5. Save a lesson when buzz clearly helped or hurt a trade (`journal lesson --tag buzz`).

## Caveats (always say)
- Google Trends values are relative (0–100 within the chosen window and region), not search counts.
- Buzz is a sentiment input, never a stand-alone buy signal.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
