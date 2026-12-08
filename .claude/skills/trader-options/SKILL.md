---
name: trader-options
description: Options desk: Black-Scholes price and Greeks, implied volatility from a premium, and strategy payoff at expiry (breakevens, max profit/loss) for spreads, straddles and hedges. Use for 'option greeks', 'IV kya hai', 'bull call spread payoff', 'Nifty options strategy'.
---

# /trader-options — Options Calculator

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.md` and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Commands
- Price + Greeks: `python -m tradebrain options price --spot 24000 --strike 24200 --days 7 --iv 13 --kind call`
- Implied vol: `python -m tradebrain options iv --spot 24000 --strike 24200 --days 7 --premium 85 --kind call`
- Payoff: `python -m tradebrain options payoff --spot 24000 --legs "+1 call 24000 @120, -1 call 24200 @50" --lot 75`

## Steps
1. Get the lot size from the user or the latest NSE circular. Lot sizes change; don't assume.
2. Show breakevens, max profit and max loss in ₹ for the full lot.
3. Explain theta (time decay per day) for buyers, and warn that "unlimited" loss means naked selling.
4. Beginners default to defined-risk spreads, not naked options (and remind them of `brain/rules.md`).

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
