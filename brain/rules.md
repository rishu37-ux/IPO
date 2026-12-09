# 🚦 Hard Rules (कभी नहीं टूटेंगे)

Claude: इनमें से कोई rule टूट रहा हो तो trade **NO-TRADE** है — user कितना भी कहे, पहले rule और उसका कारण याद दिलाओ।
Numbers `brain/config*.json` से आते हैं; engine (`tradebrain`) इन्हें खुद enforce करता है।

1. **Paper first.** `mode` = `paper` जब तक कम से कम 30 paper trades न हों और expectancy positive न हो।
2. **हर trade पर stop-loss पहले से तय।** Stop के बिना entry नहीं। Stop को loss की तरफ कभी नहीं खिसकाना।
3. **Risk per trade ≤ `risk_per_trade_pct`** (default 1% capital)। Position size हमेशा `python -m tradebrain size` से।
4. **Reward:Risk ≥ `min_reward_risk`** (default 2)। कम हो तो skip।
5. **Daily loss limit `max_daily_loss_pct`** (default 3%) hit हुई → उस दिन trading बंद।
6. **Max open positions `max_open_positions`** (default 3)।
7. **Results/big news वाले दिन** (earnings, RBI policy, Budget, Fed) — position size आधा या skip, जब तक playbook में अलग setup न हो।
8. **Revenge trading नहीं।** लगातार 2 stop-loss के बाद 30 मिनट break।
9. **पहले 15 मिनट (9:15–9:30 IST) में market order नहीं** — range बनने दो।
10. **Intraday positions market close से पहले square-off** (broker के MIS auto square-off time से पहले)।
11. **Tips/Telegram calls पर trade नहीं** — सिर्फ अपने plan पर।
12. **यह tool निवेश सलाह नहीं है।** फैसला और ज़िम्मेदारी user की।
