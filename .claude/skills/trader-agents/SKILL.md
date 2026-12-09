---
name: trader-agents
description: Agents council — 15 specialist agents (market mood, sector rotation, smart money, chart, momentum, buzz, backtester, time machine, IPO analyst, listing strategist, news & research, coach, devil's advocate, risk officer, chief advisor) connected peer-to-peer, that debate and say which IPOs to apply for and which shares to buy, for how long (listing-day / swing / positional / long-term), how many lots/shares, with exit plan, review calendar and alerts. Use for 'kisme invest karun', 'kaunsa IPO lun', 'kitne time ke liye hold karun', 'agents se pucho', 'portfolio suggestion', 'best picks', 'brief summary do'.
---

# /trader-agents — Agents Council (IPO + shares, kitne time ke liye)

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Commands
- Full council: `python -m tradebrain agents run [--symbols A B …] [--verbose]` (live; `--demo` for practice)
- One target ki poori bahas: `python -m tradebrain agents explain HDFCBANK` or `agents explain "green energy"`
- Network / relations: `python -m tradebrain agents graph`
- Research note (aapki web search ka nateeja): `python -m tradebrain agents note TARGET --sentiment bullish|bearish|neutral --text "…" --url URL --tag news|results|fundamentals|governance|gmp`
- Website update: `python -m tradebrain agents publish` → `docs/agents.html` (no qty/₹ risk is published)
- Learning: `python -m tradebrain agents scorecard` (agents ki hit-rate → vote weight)

## Steps
1. Run `agents run`. If live data fails, say so; offer `--demo` and label it.
2. **Research the gaps** (the "not checked" line). For the top 3–5 candidates (BUY/WATCH shares and APPLY/WATCH IPOs), web-search recent news, results, block deals, SEBI/RBI events; for IPOs also RHP basics (fresh issue vs OFS, debt, profit trend, valuation vs peers, anchor investors) and latest GMP/subscription. You can delegate to the `research-scout` and `ipo-gmp-updater` subagents when the user wants it done in parallel. Write one `agents note` per finding with the source URL. Never invent news; if search is not available say "news not checked".
3. Re-run `agents run`, then present:
   - Chief Advisor summary (market stance, cash %).
   - IPO table: action, lots, **kitne time ke liye** (exit plan), est. gain, key dates.
   - Shares table: action, **holding period**, entry/stop/target, R:R, odds, qty (from Risk Officer).
   - Top dissent from Devil's Advocate and any 🛡️ Risk vetoes — show them, don't hide them.
   - Review calendar + suggested alerts (offer to add them with `alert add`).
4. Holding period meaning: listing-day (sell on listing), swing 3–10 days, positional 3–8 weeks, long-term 3–12 months (monthly review). Long-term needs uptrend above EMA200, leading RS **and** fundamentals you checked; otherwise do not call anything long-term.
5. Ask before opening paper trades (`paper open …`) or adding alerts. Real-money execution is the user's decision.
6. After outcomes are known, save a lesson (`journal lesson --tag agents`).

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
