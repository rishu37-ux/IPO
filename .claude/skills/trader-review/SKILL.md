---
name: trader-review
description: End-of-day and weekly review: P&L against plan, rules followed or broken, setup performance and mistakes, then writes lessons and playbook updates into the brain. Use for 'review karo', 'aaj kaisa gaya', 'weekly review', 'kya seekha'.
---

# /trader-review — Review & Brain Update

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Steps
1. `python -m tradebrain paper status` and `python -m tradebrain journal stats`.
2. Today/week: trades taken, P&L in R and ₹, rule breaks (check each against `brain/rules.md`), best and worst trade.
3. Find **one** thing to keep and **one** thing to fix. Be specific ("entries after 2:45 PM lost 3/3").
4. Brain updates (ask before editing curated files):
   - Always: `python -m tradebrain journal lesson --text "…" --tag review`
   - If a setup keeps failing over 10+ trades: suggest pausing it in `brain/playbook.md`.
   - If a new pattern keeps working: add it to the playbook as "Added by review (date)".
5. Readiness check for real money: ≥ 30 paper trades, positive expectancy, no daily-loss-limit breaches in the last 2 weeks. Report it honestly.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
