---
name: trader-brain
description: Set up and maintain the trading brain: onboarding questions to fill the trader profile, capital and risk settings, watchlist and market (India/US), plus a health check of the config. Use for 'setup', 'brain', 'mera profile', 'capital change karo', 'watchlist update', or the first time someone uses the toolkit.
---

# /trader-brain — Brain Setup & Memory

## Onboarding (first run)
Ask briefly, one group at a time:
1. Market (India NSE/BSE or US), style (intraday, swing, options, IPO), experience.
2. Paper capital (default ₹1,00,000), risk per trade (suggest 0.5–1%), daily loss limit (suggest 2–3%).
3. Screen time, favourite setups, known weaknesses, 3-month goal.
4. Watchlist (5–15 liquid names).

Then save:
- Numbers (private, git-ignored): `python -m tradebrain brain set capital 100000`, `… brain set risk_per_trade_pct 1`, `… brain set watchlist '["RELIANCE","SBIN"]'`, `… brain set market IN`
- For US: `brain set market US` and `brain set currency USD` and `brain set charges none`
- Style and weaknesses: edit `brain/profile.md` (no money amounts; the repo is public).

## Health check
`python -m tradebrain brain check` warns on risk > 2%, R:R < 1.5, live mode before 30 paper trades, or an empty watchlist.

## Memory rules
- Lessons are append-only in `brain/lessons.md` (via `journal lesson`).
- Never store broker passwords, API keys, PAN or account numbers anywhere in this repo.
