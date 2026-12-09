---
name: trader-alerts
description: Alerts on price, % change, RSI, 20-bar breakout or breakdown, unusual volume (RVOL) and IPO GMP or listing gain, delivered to Telegram and/or email, with a loop mode for market hours. Use for 'alert lagao', 'jab X 1500 cross kare batana', 'Telegram pe alert', 'notify me', 'GMP 50 ke upar jaye to batao'.
---

# /trader-alerts — Alerts (Telegram / Email)

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Add / list / remove
```bash
python -m tradebrain alert add RELIANCE --above 1500 --note "breakout level"
python -m tradebrain alert add SBIN --below 780 --rsi-below 30
python -m tradebrain alert add TMPV --breakout --interval 15m --repeat   # repeat = at most once a day
python -m tradebrain alert add INFY --rvol 2.5 --change-above 3
python -m tradebrain alert add "Green Energy" --gmp-above 50                  # IPO (name from docs/data/ipos.json)
python -m tradebrain alert list
python -m tradebrain alert remove 3
```

## Check
- Once: `python -m tradebrain alert check --notify`
- During market hours: `python -m tradebrain alert check --notify --loop 300` (every 5 min; Ctrl+C to stop; stops by itself when every alert has fired)

## Telegram setup (one-time, guide the user)
1. In Telegram, message **@BotFather**, send `/newbot` and copy the bot token.
2. Send your new bot any message, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `chat.id`.
3. Set environment variables **on your own machine** (never commit them; the repo is public):
   `export TELEGRAM_BOT_TOKEN=…  TELEGRAM_CHAT_ID=…`
   For the GitHub daily brief, add them as **repo Secrets** (Settings → Secrets and variables → Actions).
4. Test: `python -m tradebrain alert test`

Email instead: `SMTP_HOST SMTP_PORT SMTP_USER SMTP_PASSWORD ALERT_EMAIL_TO` (Gmail needs an *App Password*).

## Steps
1. Turn the user's words into alert flags, and confirm the list back to them.
2. Suggest alerts from the current plan: the entry trigger (`--above` the breakout level), and the stop level as a "check your position" alert.
3. An alert is a reminder to *look*, not an order. The plan and the rules still apply when it fires.
4. Alerts live in `journal/alerts.json` (private). Set `TRADEBRAIN_ALERTS=path` to use another file.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
