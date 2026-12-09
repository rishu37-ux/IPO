---
name: trader-paper
description: Paper trading desk: open and close simulated trades, auto-exit on stop or target, track cash and P&L, with the brain's risk rules enforced on every order. Use for 'paper trade lo', 'buy X in paper', 'positions dikhao', 'P&L kya hai'.
---

# /trader-paper — Paper Trading (default mode)

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Commands
- Open: `python -m tradebrain paper open SYMBOL --side long|short --qty Q --entry E --stop S --target T --setup NAME --note "why"`
- Status (with live marks): `python -m tradebrain paper status --prices SYMBOL=price …`
- Auto exits: `python -m tradebrain paper check --prices SYMBOL=price …` closes anything that hit its stop or target.
- Close manually: `python -m tradebrain paper close SYMBOL --price P --reason "time stop"`
- Reset ledger: `python -m tradebrain paper reset` (ask first; this deletes history)

## Steps
1. Every order needs a stop. The engine rejects orders that break risk, cash, max-position or daily-loss rules. Show the rejection reason as is.
2. Always pass `--setup` with a playbook name so the journal stats can learn which setups work.
3. After a close, suggest one line for the journal (`/trader-journal`).
4. Ledger lives in `journal/paper-ledger.json` (git-ignored, private).

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
