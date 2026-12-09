# 📘 Playbook — Setups

## 0. Regime filter (हर setup से पहले)
`python -m tradebrain market` का verdict:
- **RISK-ON** → longs preferred (breakout, vwap_pullback, cpr_breakout); stocks **Leading/Improving** sectors से
- **RISK-OFF** → shorts या cash; longs सिर्फ़ A+ setup पर, half size
- **MIXED / CHOPPY** → ORB/levels पर quick trades, half size, कम trades
- Stock का RS quadrant **Lagging** हो तो long मत लो (चाहे chart अच्छा दिखे)
- Buzz **PEAK HYPE** + RSI > 70 → नया long नहीं (`/trader-buzz`)

हर setup का नाम journal के `setup` field में use करें, ताकि `journal stats` बता सके कौन सा setup पैसा बनाता है।
Scanner signals (`python -m tradebrain scan`) इन setups से map होते हैं।

## 1. `breakout` — 20-bar high/low breakout
- **Signal:** `breakout_20` + `volume_spike` (volume > 1.8× avg)
- **Entry:** breakout candle close के ऊपर, या retest पर
- **Stop:** breakout candle का low / last swing low
- **Skip:** बहुत बड़ी candle (> 2 ATR) — chase मत करो; resistance ठीक ऊपर हो

## 2. `vwap_pullback` — trend में VWAP तक pullback
- **Signal:** `uptrend` + `above_vwap`, price VWAP को छूकर वापस
- **Entry:** VWAP के पास bullish candle
- **Stop:** VWAP के नीचे 0.3–0.5 ATR

## 3. `orb` — Opening Range Breakout (15 min)
- **Range:** 9:15–9:30 IST का high/low
- **Entry:** range break पर (5m close)
- **Stop:** range का दूसरा सिरा या mid
- **Best when:** CPR narrow (`levels` में "narrow")

## 4. `cpr_breakout`
- **Signal:** narrow CPR + price TC के ऊपर (long) / BC के नीचे (short)
- **Target:** R1/R2 (या S1/S2)

## 5. `ema_cross` — EMA 9/21 crossover
- **Signal:** `ema_bull_cross` / `ema_bear_cross`, higher-timeframe trend के साथ ही

## 6. `supertrend_flip`
- **Signal:** `supertrend_buy` / `supertrend_sell` — sideways market में whipsaw ज़्यादा; ADX/CPR से filter

## 7. `rsi_reversal`
- **Signal:** `rsi_oversold_bounce` + `near_support` (या उल्टा)
- **Note:** trend के ख़िलाफ़ है — size आधा

## 8. `ipo_listing`
- **Use:** `/trader-ipo` — GMP + QIB subscription + GMP trend
- **Listing day:** पहले 15 मिनट देखो; listing price के नीचे जाए तो exit plan पहले से

---
_`/trader-review` नए patterns यहाँ जोड़ सकता है — "Added by review (date)" लिखकर।_
