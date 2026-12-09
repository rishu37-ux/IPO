---
name: trader
description: Full day-trade plan pipeline: SETUP → NEWS → ENTRY → TARGET → STOP → SIZE → ODDS, ending in a GO / WAIT / NO-TRADE decision and an HTML report. Use when the user asks for a trade plan, 'should I buy X', 'trade setup for X' or 'X pe trade banao'.
---

# /trader — Full Trade Plan (master skill)

This skill runs all the others in order. Use it whenever the user names a stock or index and wants a trade.

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Steps
0. **MARKET** (once per session): `python -m tradebrain market --no-sectors` (or `/trader-trends` for the full view). If the regime is RISK-OFF, a long plan needs an extra reason; if it says size half, pass that on. Also check `python -m tradebrain trend SYMBOL`: a stock in a **Lagging** RS quadrant is a weak long candidate.
1. **SETUP**: `python -m tradebrain scan SYMBOL` (add `--interval 5m` for intraday or `--interval 1d` for swing). Note the bias and signals.
2. **NEWS**: follow `/trader-news` for SYMBOL. Look for results, block deals, SEBI or RBI actions, rating changes and sector news from the last 24–48 h. A big event within the holding period means size half or skip (rule 7).
3. **LEVELS**: `python -m tradebrain levels SYMBOL` for pivots, CPR and swing levels.
4. **PLAN + ODDS**: `python -m tradebrain plan SYMBOL --html reports/SYMBOL-plan.html` (add `--side long|short`, `--entry/--stop/--target` if the user gave them, and `--lot N` for F&O). This prints entry, stop, target, T1, qty, max loss, the 10,000-replay Time Machine odds and the checklist.
5. **Mark NEWS** in the checklist as ✓ or ✕ from step 2. Downgrade GO to WAIT if the news is risky.
6. **Lessons**: quote any lesson from `brain/lessons.md` that applies.
7. **Decision**: GO (paper) / WAIT / NO-TRADE with one line of reasoning. If GO, offer the exact paper order:
   `python -m tradebrain paper open SYMBOL --side long --qty Q --entry E --stop S --target T --setup <playbook-name>`
   If WAIT for a trigger (e.g. daily close above resistance), offer the pending order instead, checked each evening with `paper check --live`:
   `python -m tradebrain paper order SYMBOL --trigger X --entry E --qty Q --stop S --target T --setup <playbook-name>`
8. Send the user the HTML report (`reports/SYMBOL-plan.html`).

## Output template
```
📊 SYMBOL — LONG/SHORT (interval)          DECISION: GO (paper) / WAIT / NO-TRADE
Market: RISK-ON / OFF / MIXED · stock trend … · RS quadrant …
TRADE PLAN  ✓SETUP  ✓NEWS  ✓ENTRY  ✓TARGET  ✓STOP  ✓SIZE  ✓ODDS
Entry ₹… | Stop ₹… | Target ₹… (T1 ₹…) | R:R … | Qty … | Max loss ₹…
Time Machine: target …% · stop …% · expected …R (10,000 replays)
News: …
Lesson: …
```

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
