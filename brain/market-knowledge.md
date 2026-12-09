# 🏛️ Market Knowledge (reference)

> Rules और rates बदलते रहते हैं। जो चीज़ पैसे पर असर डाले (charges, lot size, SEBI rules), उसे trade से पहले broker/NSE की official site पर verify करें। Claude: अगर web search उपलब्ध है तो latest check करो, और बताओ कि check किया या नहीं।

## India (NSE / BSE)
- **Timings (IST):** pre-open 9:00–9:15 · normal 9:15–15:30 · closing session 15:40–16:00
- **Intraday (MIS):** broker लगभग 15:15–15:25 के बीच auto square-off करता है (broker पर निर्भर)
- **Settlement:** equity T+1
- **Circuit limits:** stocks पर 2% / 5% / 10% / 20% price bands; index-wide circuit breakers 10% / 15% / 20%
- **Symbols (Yahoo):** NSE → `RELIANCE.NS`, BSE → `RELIANCE.BO`, Nifty → `^NSEI`, Bank Nifty → `^NSEBANK`, Sensex → `^BSESN`, India VIX → `^INDIAVIX`
- **Charges (approx, intraday equity):** brokerage ₹20 या 0.03% (जो कम हो) per order, STT 0.025% sell side, exchange txn ~0.003%, SEBI ₹10/crore, stamp 0.003% buy, GST 18% (brokerage + exchange + SEBI पर)। `python -m tradebrain charges` देखें
- **F&O:** lot sizes और expiry days SEBI/NSE समय-समय पर बदलते हैं — हमेशा latest NSE circular देखें
- **Big-event days:** RBI policy, Union Budget, quarterly results, US Fed, CPI data, expiry day

## Sector indices (Yahoo symbols, verify they load)
Bank `^NSEBANK` · IT `^CNXIT` · Auto `^CNXAUTO` · Pharma `^CNXPHARMA` · FMCG `^CNXFMCG` · Metal `^CNXMETAL` · Realty `^CNXREALTY` · Energy `^CNXENERGY` · PSU Bank `^CNXPSUBANK` · Media `^CNXMEDIA` · Infra `^CNXINFRA` · Fin Service `NIFTY_FIN_SERVICE.NS`.
`brain/config.json` में `"sectors": {"Name": "SYMBOL"}` से बदल सकते हैं।

## Market trends: पढ़ने का तरीका
- **RRG quadrants** (relative strength vs Nifty): Improving → Leading → Weakening → Lagging (clockwise). Leading/Improving में longs, Lagging में shorts।
- **Breadth**: watchlist का % EMA50 के ऊपर — 70%+ broad strength, 30%− broad weakness; index ऊपर और breadth नीचे = कमज़ोर rally।
- **ADX** ≥ 25 trending, < 20 range-bound।

## Search trends (Google Trends)
- Values 0–100 relative हैं (उस window/region में peak = 100), absolute searches नहीं।
- Granularity window पर निर्भर है: छोटी window (कुछ महीने) में daily, लंबी (5 साल तक) में weekly, उससे लंबी में monthly।
- "Breakout" related query = search 5000%+ बढ़ी — नया theme।
- Retail hype अक्सर late stage में आता है — price confirmation के बिना trade नहीं।

## IPO basics
- **GMP (Grey Market Premium):** unofficial, unregulated indicator — listing price की guarantee नहीं
- **Subscription:** QIB (institutions), NII/HNI, Retail; QIB demand को सबसे मज़बूत signal माना जाता है
- **Retail allotment (mainboard):** oversubscribed होने पर lottery से min 1 lot — chance लगभग `1 / retail subscription (x)`
- **Timeline:** open → close (~3 working days) → allotment (~T+1) → listing (~T+3)
- **SME IPOs:** बड़ा minimum application, कम liquidity, ज़्यादा volatility; rules SEBI ने हाल में सख़्त किए हैं — latest verify करें

## US (optional)
- **Timings (ET):** 9:30–16:00 regular; pre-market 4:00–9:30; after-hours 16:00–20:00
- **Pattern Day Trader rule:** margin account में $25,000 से कम equity पर 5 business days में 4+ day trades पर restriction (rule changes के लिए FINRA देखें)
