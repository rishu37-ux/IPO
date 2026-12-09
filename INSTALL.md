# 📦 TradeBrain: Installation Guide

Short guide: basic install se le kar cloud autopilot tak. Sab steps optional hain, sirf step 1 zaroori hai.

---

## 1️⃣ Basic install (2 minute)

**Kya chahiye:**
- **Python 3.10 ya usse naya**: engine sirf Python ki built-in libraries use karta hai, extra package install nahi karna padta
- **Git**
- **Claude Code** (skills ke liye; engine iske bina bhi chalta hai)

**Repo download karo:**
```bash
git clone https://github.com/rishu37-ux/IPO.git
```
```bash
cd IPO
```

**Python version check karo:**
```bash
python3 --version
```

**Engine test karo (demo data pe, internet nahi chahiye):**
```bash
python3 -m tradebrain brain check
```
```bash
python3 -m tradebrain scan --demo
```
Output mein `✓ Brain config ठीक है` aur `⚠ DEMO data (synthetic)` dikhe to install sahi hua hai.

### 🪟 Windows (PowerShell) users

Windows pe commands thodi alag hain. Upar ke steps ke saath ye dhyan rakho:

**1. Python install karo** (agar `python3 --version` pe *"Python was not found … Microsoft Store"* aaye, to Python install nahi hai):
```powershell
winget install -e --id Python.Python.3.12
```
Ya https://www.python.org/downloads/ se installer lo. Installer ki **pehli screen pe "Add python.exe to PATH" ka checkbox zaroor tick karna**.

**2. PowerShell band karke naya kholo**, phir repo folder mein jao:
```powershell
cd $HOME\IPO
```

**3. `python3` ki jagah `py` likho.** Is guide mein jahan bhi `python3 -m tradebrain …` likha hai, Windows pe `py -m tradebrain …` chalao:
```powershell
py --version
```
```powershell
py -m tradebrain brain check
```
```powershell
py -m tradebrain scan --demo
```

**4. Environment variables** ke liye `export` nahi chalta, PowerShell mein aise likho:
```powershell
$env:TELEGRAM_BOT_TOKEN = "..."
```
Ye sirf us PowerShell window tak rehta hai. Hamesha ke liye: Start → *"Edit environment variables for your account"*.

**Windows problems:**
| Problem | Fix |
|---|---|
| `py --version` ke baad bhi *"Python was not found"* | Settings → Apps → Advanced app settings → **App execution aliases** → `python.exe` aur `python3.exe` **Off** karo, phir PowerShell naya kholo |
| `ValueError: badly formed help string` (Python 3.15) | Purana code hai. `git pull` karke latest code lo |
| Hindi text ki jagah □□ boxes | Sirf font ki dikkat hai. **Windows Terminal** use karo, ya `chcp 65001` chalao |
| `git` command nahi mila | `winget install -e --id Git.Git`, phir PowerShell naya kholo |

---

## 2️⃣ Claude Code ke saath use karo

```bash
claude
```
Skills `.claude/skills/` folder se apne aap load ho jaati hain. **Pehli baar** ye chalao:
```
/trader-brain
```
Ye aapse profile, capital, risk aur watchlist ke sawaal poochega. Aapki personal settings `brain/config.local.json` mein aur aapka profile (style, galtiyan, goals) `brain/profile.local.md` mein save hoga. Dono files git-ignored hain, isliye GitHub pe nahi jaayengi.

Uske baad seedha bolo: *"RELIANCE pe trade plan banao"*, *"aaj ke IPO mein apply karun?"*, *"agents se pucho"*.

---

## 3️⃣ Live data check

Live data Yahoo Finance se aata hai. Iske liye login ki zaroorat nahi:
```bash
python3 -m tradebrain market --no-sectors
```
Yahoo fail ho jaye to `--demo` ya `--csv file.csv` use karo (CSV ke columns: Date, Open, High, Low, Close, Volume).

---

## 4️⃣ Optional: alerts aur broker keys

Keys **sirf environment variables** mein daalo. Kabhi bhi file mein commit mat karna.

| Kaam | Variables |
|---|---|
| Telegram | `TELEGRAM_BOT_TOKEN` (@BotFather se), `TELEGRAM_CHAT_ID` |
| Email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` (Gmail app password), `ALERT_EMAIL_TO`, optional `ALERT_EMAIL_FROM` |
| Zerodha Kite | `KITE_API_KEY`, `KITE_API_SECRET`, `KITE_ACCESS_TOKEN` |
| Upstox | `UPSTOX_API_KEY`, `UPSTOX_API_SECRET`, `UPSTOX_REDIRECT_URI`, `UPSTOX_ACCESS_TOKEN` |

Example:
```bash
export TELEGRAM_BOT_TOKEN="..."
```
```bash
export TELEGRAM_CHAT_ID="..."
```
Test message bhejo:
```bash
python3 -m tradebrain alert test
```
Broker connect karne ke baad data source badlo (`kite` ya `upstox`):
```bash
python3 -m tradebrain brain set data_source kite
```
```bash
python3 -m tradebrain broker status
```
Zerodha ka token roz expire hota hai, isliye har subah ye karna hoga: `broker login-url` → login → `broker token --code …`.

---

## 5️⃣ Website (IPO GMP tracker, market dashboard, agents council)

**Apne computer pe:**
```bash
cd docs && python3 -m http.server 8000
```
Phir browser mein http://localhost:8000 kholo.

**Online (GitHub Pages):** repo → Settings → Pages → *Deploy from branch* → `main` / `docs`.

⚠️ Abhi `docs/data/*.json` mein demo data hai, isliye page pe DEMO label dikhta hai. Asli data ke liye `/trader-ipo`, `python3 -m tradebrain publish` ya `python3 -m tradebrain agents publish` chalao.

---

## 6️⃣ Optional: daily auto-brief (GitHub Actions)

Repo → **Actions** → workflows enable karo → Settings → Secrets and variables → Actions mein Telegram/SMTP secrets daalo → "Run workflow" se test karo. Ye har weekday 08:45 IST pe chalta hai (`.github/workflows/daily-brief.yml`).

Note: GitHub ke servers se Yahoo/NSE kabhi-kabhi block ho jaate hain. Tab brief us section ko "not available" dikhata hai, fake data nahi.

---

## 7️⃣ Optional: cloud server pe autopilot

Iska poora guide [`deploy/README.md`](deploy/README.md) mein hai. Short mein:
1. Mumbai region ka VPS lo, **static IP** ke saath (SEBI rule, 1 April 2026 se lagu)
2. Domain ko us IP pe point karo, aur broker app mein redirect URL + static IP register karo
3. Server pe ye chalao:
   ```bash
   cp deploy/tradebrain.env.example deploy/tradebrain.env && chmod 600 deploy/tradebrain.env
   ```
   ```bash
   python3 -m tradebrain autopilot mode paper --broker kite
   ```
   ```bash
   docker compose -f deploy/docker-compose.yml up -d --build
   ```
4. Pehle `suggest`, phir `paper` mode mein chalao. **Live** tabhi chalega jab ye sab poore hon: 30+ paper trades, positive expectancy, `TRADEBRAIN_LIVE_CONFIRM=YES` aur aaj ka valid token. Live order wala code kisi asli broker account pe test nahi hua hai.

---

## ✅ Tests (developers ke liye)
```bash
pip install pytest
```
```bash
python3 -m pytest -q
```

---

## 🛠 Common problems
| Problem | Fix |
|---|---|
| `python3` command nahi mila | Windows pe `py` likho (upar Windows section dekho) |
| `No module named tradebrain` | command repo ke root folder (`IPO/`) se chalao |
| Yahoo data nahi aa raha | `--demo` use karo, ya thodi der baad try karo |
| Telegram message nahi aaya | `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` check karo, aur bot ko pehle ek message bhejo |

> ⚠️ Ye tool investment advice nahi hai. Demo numbers ko kabhi asli mat samjho.
