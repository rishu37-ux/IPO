---
name: trader-broker
description: Connect Zerodha Kite Connect or Upstox for accurate NSE/BSE market data (historical candles and live LTP). Covers the daily login and access-token flow, choosing the data source, and marking paper positions at live prices. Data is read-only here; order placement lives in /trader-autopilot. Use for 'Zerodha connect', 'Kite API', 'Upstox', 'live data', 'broker se data', 'access token'.
---

# /trader-broker — Broker Data (Kite / Upstox)

Yahoo data can lag or have gaps. Broker APIs give exchange-accurate candles and live prices. **Read-only** for data. Real orders only through `/trader-autopilot` live mode, behind the rule-1 gates.

## 🧠 Brain first
1. Read `brain/rules.md`, `brain/profile.local.md` (else the `brain/profile.md` template) and `brain/lessons.md`. Run `python -m tradebrain brain show` for the numbers (capital, risk %, R:R, mode).
2. Respect every hard rule. If one is broken, the answer is **NO-TRADE**: say which rule and why.
3. Reply in the user's language (default Hinglish), short and scannable.

## One-time setup (guide the user)
**Zerodha Kite Connect**: create an app at developers.kite.trade (Kite Connect is a paid subscription; check current pricing there), note the *API key* and *API secret*, and set the redirect URL.
**Upstox**: create an app in the Upstox developer console, note the *API key*, *API secret* and *redirect URI*.

Set them as environment variables **on the user's machine** (never in the repo, which is public):
```bash
export KITE_API_KEY=…  KITE_API_SECRET=…
export UPSTOX_API_KEY=…  UPSTOX_API_SECRET=…  UPSTOX_REDIRECT_URI=…
```

## Every morning (tokens expire daily)
```bash
python -m tradebrain broker login-url --broker kite      # open the link and log in
python -m tradebrain broker token --broker kite --code <request_token from the redirect URL>
export KITE_ACCESS_TOKEN=…                             # paste what it prints
python -m tradebrain broker status                      # ✓ checks
```
(Upstox: the same with `--broker upstox` and the `code` from the redirect URL, then `export UPSTOX_ACCESS_TOKEN=…`.)

## Use it
- Per command: `python -m tradebrain plan INFY --source kite --interval 5m`
- Default for everything: `python -m tradebrain brain set data_source kite` (or `upstox`, back to `yahoo`)
- Live LTP: `python -m tradebrain broker ltp RELIANCE INFY NIFTY --broker kite`
- Paper positions at live prices: `python -m tradebrain paper status --live` and `paper check --live` (auto stop/target exits)

## Notes
- Symbols: plain NSE symbols (`INFY`), `.BO` for BSE, and indices NIFTY / BANKNIFTY / FINNIFTY / SENSEX / INDIAVIX. Instrument lists are cached in `.cache/` (git-ignored) for 12 h.
- Long ranges are fetched in chunks within each broker's per-request limits.
- On a 403 or "token expired" error, regenerate the token. Never ask the user to paste secrets into chat. They set them in their own terminal.

## Safety
- Paper trading is the default. Never call a plan a sure thing; odds are history-based estimates.
- Data labelled **DEMO** is synthetic. Say so every time you show it.
- End with: _Not financial advice._
