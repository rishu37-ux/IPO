---
name: trader-flows
description: Smart-money tracker. FII/DII cash-market flows (daily net, 5D/20D totals, buying/selling streaks, mood) and delivery % from NSE bhavcopy (accumulation, distribution or speculative moves, plus top delivery spikes). Use for 'FII DII data', 'FII bech rahe hain?', 'institutional flows', 'delivery percentage', 'accumulation', 'smart money'.
---

# /trader-flows — FII/DII & Delivery %

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## FII / DII (₹ crore, cash market)
```bash
python -m tradebrain flows fetch          # from NSE (published after market close, ~6–7 PM IST)
python -m tradebrain flows add --date 2026-12-09 --fii -1234.5 --dii 987.6   # manual entry (from NSE / moneycontrol)
python -m tradebrain flows --days 10      # history + analysis
```
Read it:
- **5D totals and streak**: "FII selling 7 days in a row" is a headwind for large caps, especially banks and IT.
- **DII absorbing** (DII buy > FII sell) means dips get bought and the market holds up.
- **Both selling** means risk-off. Reduce size and favour cash (link to `/trader-trends` regime).
- Flows explain the *background*. They are not an entry signal.

History lives in `docs/data/flows.json` (public data; the website and daily brief read it). The repo starts with **demo** flows. The first real `fetch` or `add` replaces them.

## Delivery % (bhavcopy)
```bash
python -m tradebrain delivery fetch --days 20     # downloads NSE sec_bhavdata_full CSVs into .cache/bhav
python -m tradebrain delivery show RELIANCE INFY  # vs each stock's own 20-day average
python -m tradebrain delivery top --n 15          # biggest delivery-quantity spikes (liquid stocks)
python -m tradebrain delivery import sec_bhavdata_full_09122026.csv   # if download is blocked
```
Read it:
- **ACCUMULATION**: delivery qty ≥ 1.5× average, delivery % up, and price up. Strong hands are buying, so add to the watchlist.
- **DISTRIBUTION**: the same with price down. Avoid longs.
- **SPECULATIVE**: a big move on low delivery is intraday froth and is less likely to sustain.

## Steps
1. Show today's flows and mood, then the delivery reads for the user's stocks.
2. Connect them: accumulation in a **Leading** sector (`/trader-trends`) plus a scanner setup makes the best candidate for `/trader`.
3. If data couldn't be fetched, say so and offer manual entry or import. Never make up flow numbers.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
