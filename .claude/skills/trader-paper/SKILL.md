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
- Trigger order (for "wait for a close above X, then buy next day"): `python -m tradebrain paper order SYMBOL --trigger CLOSE --entry LIMIT --qty Q --stop S --target T --setup NAME [--valid 10]`. A daily close beyond `--trigger` arms it; the next day fills at the limit (or at the open if better) only if that day's range reaches it, otherwise it is **skipped** (no chasing). Not triggered within `--valid` trading days → expires. Cancel: `paper cancel SYMBOL`.
- Evening check (best for users without screen time): `python -m tradebrain paper check --live` replays completed daily candles: triggers/fills/skips pending orders, and exits positions whose stop or target the day's **low/high** touched (even if the close recovered; a gap through the stop exits at the open). Today's candle counts only after 15:30 IST.
- Status (with live marks): `python -m tradebrain paper status --live` or `--prices SYMBOL=price …`
- Auto exits at given prices: `python -m tradebrain paper check --prices SYMBOL=price …` closes anything that hit its stop or target.
- Close manually: `python -m tradebrain paper close SYMBOL --price P --reason "time stop"`
- Reset ledger: `python -m tradebrain paper reset` (ask first; this deletes history)

## Steps
1. When a plan's decision is WAIT with a trigger ("daily close > X"), place a `paper order`, not `paper open`: opening at once records a fill that may never have happened.
2. Every order needs a stop. The engine rejects orders that break risk, cash, max-position or daily-loss rules. Show the rejection reason as is.
3. Always pass `--setup` with a playbook name so the journal stats can learn which setups work.
4. After a close, suggest one line for the journal (`/trader-journal`).
5. Ledger lives in `journal/paper-ledger.json` (git-ignored, private).

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
