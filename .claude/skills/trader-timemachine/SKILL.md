---
name: trader-timemachine
description: Time Machine: Monte Carlo that replays the stock's own past returns 10,000 times to estimate the odds of target-before-stop, expected R and the spread of possible futures, with a visual fan chart. Use for 'odds kya hai', 'probability', 'kitne chance', 'simulate this trade'.
---

# /trader-timemachine — 10,000 Replays

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Steps
1. You need entry, stop and target. Get them from the user or from `/trader-entry`.
2. `python -m tradebrain odds SYMBOL --entry E --stop S --target T [--horizon 75] [--runs 10000] [--drift none|hist]`
   - `--drift none` (default) is neutral: it removes the past trend so the odds are not just "the stock went up last month".
   - `--drift hist` keeps the historical drift. Show both if the user wants.
3. For the visual fan chart: `python -m tradebrain plan SYMBOL --entry E --stop S --target T --html reports/SYMBOL-timemachine.html`
4. Explain in plain words:
   - "In 10,000 possible futures, the target came first X% of the time and the stop Y%."
   - Break-even win rate = 1/(1+R:R). If the target odds are above it, the edge is positive.
   - Expected R is the average result per trade in R units.
5. Verdict: FAVOURABLE / MARGINAL / UNFAVOURABLE.

## Honest caveats (always say)
- It uses only this stock's past returns. It knows nothing about news, gaps or regime change.
- Close-to-close path: intrabar wicks can hit a stop earlier than the simulation shows.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
