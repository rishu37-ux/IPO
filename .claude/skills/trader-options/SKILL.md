---
name: trader-options
description: Options desk with option-chain analysis (PCR, max pain, OI support/resistance walls, OI build-up such as long buildup or short covering, ATM straddle expected move, IV skew from NSE, Upstox, CSV or demo), Black-Scholes price and Greeks, implied volatility, and strategy payoff at expiry. Use for 'option chain', 'PCR', 'max pain', 'OI data', 'option greeks', 'IV kya hai', 'bull call spread payoff', 'Nifty options strategy'.
---

# /trader-options — Options Calculator

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## Option chain (start here for index options)
```bash
python -m tradebrain chain NIFTY                       # NSE website (often blocks bots)
python -m tradebrain chain BANKNIFTY --source upstox    # needs UPSTOX_ACCESS_TOKEN (see /trader-broker)
python -m tradebrain chain NIFTY --csv chain.csv --spot 24010   # your own export
python -m tradebrain chain NIFTY --demo                 # practice
```
How to read it:
- **OI walls**: the biggest CE OI above spot is resistance; the biggest PE OI below spot is support.
- **PCR (OI)**: above 1 means puts are being written (support below, bullish tilt); below 0.7 means call writing (bearish tilt); above 1.5 means crowded bullish (contrarian).
- **Build-up** (price change + OI change): Long buildup, Short buildup (writing), Short covering, Long unwinding.
- **Max pain** pulls price on expiry week. It's a tendency, not a target.
- **ATM straddle** = the market's expected move to expiry. Selling outside that range or buying inside it is the core trade-off.
- **IV skew** > 2 points means puts are pricier (hedging demand).
Combine with `/trader-trends` (regime) and `/trader-levels` (CPR). OI is a positioning snapshot. It changes intraday, so re-check.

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
