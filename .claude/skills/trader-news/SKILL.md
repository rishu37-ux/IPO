---
name: trader-news
description: News monitor for a stock, sector or the market. Uses web search for breaking news, results, corporate actions, SEBI/RBI/Fed events, and tags each item bullish, bearish or neutral with its impact on the trade. Use for 'X ki news', 'koi news hai?', and as the NEWS step of /trader.
---

# /trader-news — News Monitor

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Steps
1. Use web search (if available) for: `SYMBOL share news today`, `SYMBOL results`, `SYMBOL block deal`, and sector or market news (Nifty, RBI, FII/DII, US markets, crude, USD/INR).
2. Keep only the last 48 hours. Note the date and time of each item. Do not invent news. If search is unavailable, say so and mark NEWS as `?`.
3. Classify each item as 🟢 bullish, 🔴 bearish or ⚪ neutral, with impact High, Med or Low.
4. Check the calendar: earnings date, ex-dividend, F&O expiry, RBI policy, Budget, Fed or CPI data inside the holding window.
5. Verdict: **NEWS ✓** (clear or supportive), **NEWS ✕** (conflicting or high-risk event, so WAIT or half size), or **NEWS ?** (unknown).

## Output
```
📰 SYMBOL news (last 48h)
🟢 High — headline (source, time)
🔴 Med  — headline (source, time)
📅 Events: results on …, expiry on …
NEWS: ✓ / ✕ / ?  — one-line reason
```

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
