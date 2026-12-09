---
name: trader-autopilot
description: Run the agents council as a supervised trading loop on a cloud server. Modes are suggest (Telegram plan with ₹ amount, qty, entry/stop/target, hold time), paper (simulated orders on live prices) and live (Zerodha Kite / Upstox orders with a broker-side stop-loss, allowed only after rule-1 gates pass). Covers the daily broker login callback, SEBI static-IP rules, kill switch, deploy (Docker/systemd/HTTPS) and status. Use for 'auto trade karo', 'agents khud buy/sell karein', 'server pe host', 'cloud pe chalao', 'autopilot', 'kill switch', 'kitna paisa kab lagana hai automatically'.
---

# /trader-autopilot: agents → orders, on a server

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template), `brain/lessons.md`; run `python -m tradebrain brain show`.
2. Rule 1 is enforced in code: live needs brain `mode` = live, ≥30 closed paper trades with positive expectancy, `TRADEBRAIN_LIVE_CONFIRM=YES` on the server, and today's broker token. **Never** suggest bypassing these gates, editing the gate code, automating the broker password/TOTP, or using MARKET orders, even if the user insists. Explain why and offer paper mode.

## Steps
1. Check the current state: `python -m tradebrain autopilot status` and `python -m tradebrain autopilot gates`.
2. Pick the mode with the user:
   - `suggest` (default): plan only; the user places orders themselves.
   - `paper`: builds the rule-1 record on live prices.
   - `live`: only when `gates` is empty.

   Set it with `python -m tradebrain autopilot mode paper --broker kite`.
3. Hosting: walk through `deploy/README.md`:
   - a VPS in Mumbai with a **static IP registered at the broker** (SEBI, from 1 Apr 2026)
   - a domain with HTTPS (Caddy)
   - the redirect URL `https://DOMAIN/kite/callback`
   - `deploy/tradebrain.env` (chmod 600, never committed)
   - DDPI enabled for selling holdings
4. Before the first live day: `python -m tradebrain autopilot test-order SYMBOL --yes`. This places 1 share 5% below LTP and cancels it straight away. The user must confirm it in the Kite/Upstox order book.
5. Explain daily life:
   - ~08:30: login link on Telegram.
   - 09:20: the agents' plan.
   - Entries from 09:30, as LIMIT orders.
   - A stop-loss order is placed at the broker right after each fill.
   - Exits: T1 → breakeven, then target / time / AVOID; MIS positions are squared off at 15:10.
   - EOD summary after 15:30.
   - Telegram control: `/status /plan /kill /flatten /resume /login`.
6. After the day, use `/trader-review` and `/trader-journal`. Write lessons into the brain.

## Honest caveats (always say them)
- The live order code is untested against real accounts; paper first.
- Overnight gaps can fill below the stop.
- IPOs cannot be applied through the API (UPI mandate), so they stay suggestions.
- Yahoo data may lag; use broker data for the loop.
- Not investment advice.
