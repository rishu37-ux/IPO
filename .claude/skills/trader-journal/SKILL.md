---
name: trader-journal
description: Trade journal and learning loop: log trades with setup, emotion and mistakes, show stats (win rate, profit factor, avg R, drawdown, best and worst setups, top mistakes) and save lessons into the brain. Use for 'journal', 'meri stats', 'kya galti ho rahi hai', 'lesson save karo'.
---

# /trader-journal — Journal + Lessons

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Commands
- Log a trade (live or manual): `python -m tradebrain journal add --symbol X --side long --setup breakout --pnl 850 --r 1.7 --emotion calm --mistakes "late entry" --note "…"`
- Stats (includes closed paper trades): `python -m tradebrain journal stats`
- Save a lesson to the brain: `python -m tradebrain journal lesson --text "…" --tag breakout`

## Steps
1. After every closed trade, ask 3 quick questions: setup name? did you follow the plan? any emotion or mistake?
2. Stats: point out the best setup (keep), the worst setup (pause it), and the top repeated mistake.
3. Turn insights into **one short lesson** and save it with `journal lesson`. Lessons are read by every future plan.
4. Never write money amounts or personal info into `brain/lessons.md` (the repo is public).

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
