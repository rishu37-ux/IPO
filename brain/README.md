# 🧠 Brain — Claude की trading memory

यह folder इस toolkit का "दिमाग" है। हर `/trader-*` skill **काम शुरू करने से पहले** यहाँ की files पढ़ती है और **काम के बाद** जो सीखा वो यहाँ लिखती है। इससे Claude हर बार आपके rules, style और पुरानी गलतियाँ याद रखता है।

| File | क्या है | कौन लिखता है |
|------|---------|--------------|
| `config.json` | Shared defaults: market, risk %, R:R, watchlist | आप (commit होता है) |
| `config.local.json` | **आपकी personal settings** (capital वगैरह) — git-ignored, public नहीं होगी | `/trader-brain` या `python -m tradebrain brain set` |
| `profile.md` | आपका trading style, समय, goals, कमज़ोरियाँ | `/trader-brain` onboarding |
| `rules.md` | Hard risk rules — कभी नहीं टूटते | आप |
| `playbook.md` | Setups की definitions: कब entry, कब skip | आप + `/trader-review` |
| `market-knowledge.md` | NSE/BSE/US market facts, timings, charges, IPO rules | reference |
| `glossary.md` | Hindi ↔ English trading शब्द | reference |
| `lessons.md` | हर trade/review से सीखी बातें (append-only) | `/trader-journal`, `/trader-review` |

## Brain loop

```
 पढ़ो (rules + profile + lessons)  →  काम करो (scan/plan/trade)  →  सीखो (journal/review)  →  brain update
        ▲                                                                                         │
        └─────────────────────────────────────────────────────────────────────────────────────────┘
```

## Privacy
Repo public है। इसलिए capital, broker, असली P&L जैसी चीज़ें सिर्फ `config.local.json` और `journal/` में रखें — दोनों `.gitignore` में हैं।
`lessons.md` और `profile.md` commit होती हैं; इनमें personal पैसे की details न लिखें।
