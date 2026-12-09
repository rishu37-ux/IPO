---
name: trader-entry
description: Entry, exit and stop-loss planner. Places the stop behind structure (0.5–3 ATR), sets the target at the minimum R:R, adds a T1 partial at blocking levels, and sizes the position from the brain's risk rules. Use for 'entry kahan', 'stop-loss kahan', 'target kya rakhein'.
---

# /trader-entry — Entry · Exit · Stop

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Steps
1. `python -m tradebrain plan SYMBOL [--side long|short] [--entry E] [--stop S] [--target T] [--lot N]`
2. Explain **why** each level sits where it does:
   - **Stop**: behind the nearest swing support or resistance plus a 0.1 ATR buffer, else 1.5 ATR.
   - **Target**: at least `min_reward_risk` × risk. If a level sits in the way, it becomes T1 (book 50% there and trail the stop to breakeven).
   - **Qty**: from `risk_per_trade_pct` of capital, capped by capital (no leverage unless the brain allows it).
3. Give the exit rules too: trail the stop after T1, time stop (exit if nothing happens within N bars), and square-off before MIS cut-off.
4. If the user's own stop is too tight (< 0.5 ATR) or too wide (> 3 ATR), warn them.
5. `python -m tradebrain charges --buy E --sell T --qty Q` shows net profit after charges.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
