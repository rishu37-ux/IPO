# ☁️ TradeBrain ko cloud server pe chalana (autopilot)

> ⚠️ Ye investment advice nahi hai. Live order wala code **kisi asli broker account pe test nahi hua hai**.
> Pehle `suggest`, phir `paper`. Live tabhi chalega jab engine khud rule 1 pass mane.

## 1. Kaun se platform ke saath kaam karta hai?

| Platform | Kya milta hai | Login |
|---|---|---|
| **Zerodha (Kite Connect)** | live data + order placement | roz ek baar aapka login (2FA). Token subah 6 baje expire hota hai |
| **Upstox (Upstox API)** | live data + order placement | roz ek baar aapka login (OAuth) |
| Yahoo Finance | sirf data (free, delay ho sakta hai) | koi login nahi |
| Telegram | plan, fills, exits aur `/kill` `/status` commands | BotFather token |

* Install karne se kuch bhi **apne aap enable nahi hota**. Aapko broker ki developer site pe "app" banana hai, API key/secret leni hai aur server ki `tradebrain.env` mein daalni hai.
* **Password/TOTP automate nahi kiya gaya.** SEBI ke 2FA rules aur broker ki terms dono iske khilaaf hain. Roz subah Telegram pe login link aata hai. Phone pe login karo, broker redirect karega, aur server token khud pakad lega (`/kite/callback`).
* **IPO apply API se nahi hota**, kyunki UPI mandate aapke phone pe approve hota hai. IPO calls hamesha suggestion rahengi.
* Angel One, Dhan, Fyers abhi nahi hain. Inke adapters `tradebrain/execution.py` mein isi interface pe add ho sakte hain.

## 2. SEBI rules (1 April 2026 se lagu)

* API se order sirf us **static IP** se jaayega jo broker ke paas register ho. Ghar ka badalta IP nahi chalega, isliye cloud VPS + static IP lo.
* Broker har API order pe exchange ka **Algo-ID** khud lagata hai. Aapko alag se SEBI ke paas kuch file nahi karna hai, jab tak orders 10/second se kam hain. Ye tool din mein ~25 orders max karta hai.
* Holdings bechne ke liye (stop-loss, target) broker pe **DDPI** activate hona chahiye. Warna har sell pe TPIN maangega aur API se sell fail ho jayega.
* Ye blog/secondary sources se liya hai. Apne broker ke current API docs ek baar zaroor padho.

## 3. Modes

| Mode | Kya hota hai | Paisa |
|---|---|---|
| `suggest` (default) | 09:20 pe agents ka plan Telegram pe: kya kharidna, kitne ₹, kitne shares, entry/stop/target, kitne din hold. Entry zone aane pe alert | aap khud lagate ho |
| `paper` | Wahi plan, **live prices** pe simulated orders. Bilkul wahi code path jo live use karega | nakli |
| `live` | Asli LIMIT order. Fill hote hi **broker pe stop-loss order**, T1 pe breakeven, target/time/AVOID pe exit, MIS 15:10 pe square-off | asli |

`live` ke gates (sab pass hone chahiye, warna engine khud paper pe chalta hai aur Telegram pe batata hai kyun):
1. brain `mode` = `live` (rule 1)
2. ≥30 closed paper trades **aur** positive expectancy
3. server pe `TRADEBRAIN_LIVE_CONFIRM=YES`
4. aaj ka broker token valid ho
5. kill switch off ho

Har din engine ye limits lagata hai:
* risk/trade 1%
* R:R ≥ 2
* daily loss 3% hone pe us din band
* max 3 positions
* 9:15–9:30 koi entry nahi
* 2 stop-loss lagaatar hone pe 30 min break
* per-stock max 25%
* quantity = min(risk budget, per-stock cap, broker ke available funds)

## 4. Server setup (≈30 min)

1. **VPS lo, Mumbai region mein**, static IP ke saath: AWS Lightsail/EC2 + Elastic IP, GCP static IP, DigitalOcean Reserved IP, etc. Chhota (1 vCPU, 1 GB) kaafi hai.
2. **Domain** (ya subdomain) ka A record us IP pe point karo. Broker redirect ke liye HTTPS chahiye.
3. Broker developer console mein:
   * Kite: developers.kite.trade → Create app → Redirect URL `https://YOUR-DOMAIN/kite/callback` → **static IP add karo**.
   * Upstox: Apps → Redirect `https://YOUR-DOMAIN/upstox/callback` → static IP add karo.
4. Server pe:
   ```bash
   git clone <your repo> /opt/tradebrain && cd /opt/tradebrain
   cp deploy/tradebrain.env.example deploy/tradebrain.env && chmod 600 deploy/tradebrain.env   # values bharo
   echo '{}' > brain/config.local.json
   sudo chown -R 10001:10001 journal brain/config.local.json      # container non-root user (uid 10001) likhta hai
   python3 -m tradebrain brain set capital 200000          # apna capital
   python3 -m tradebrain autopilot mode paper --broker kite
   sed -i 's/trade.example.com/YOUR-DOMAIN/' deploy/Caddyfile
   docker compose -f deploy/docker-compose.yml up -d --build
   ```
   Docker nahi chahiye to `deploy/*.service` files systemd mein daalo aur Caddy/nginx alag se lagao.
5. Roz subah ~08:30: Telegram pe login link aayega → login karo → "✓ login ho gaya".
6. Check: `python3 -m tradebrain autopilot status`, `autopilot gates`. Live se pehle ek baar
   `autopilot test-order RELIANCE --yes` chalao. Ye 1 share ka order LTP se 5% neeche lagata hai aur turant cancel kar deta hai, sirf ye dekhne ke liye ki API/static IP sahi hai.

## 5. Control

* Telegram: `/status` `/plan` `/kill` (nayi entries band) `/flatten` (sab bech do) `/resume` `/login`. Sirf aapke `TELEGRAM_CHAT_ID` se aaye commands maane jaate hain.
* Web: `curl -X POST -H "Authorization: Bearer $TRADEBRAIN_WEB_KEY" https://YOUR-DOMAIN/kill` (ya `/status`, `/flatten`, `/resume`).
  Key URL mein (`?key=`) bhi chalti hai, par header better hai: URL browser history aur logs mein reh jata hai. 10 galat key = 1 minute lock.
* Uptime: `https://YOUR-DOMAIN/health` → `autopilot_last_tick_age_s`. Market hours mein ye 300 se upar jaye to loop ruka hai. UptimeRobot jaisi kisi service pe 1-minute check lagao.
* `docker stop` / `systemctl stop` pe autopilot current tick poora karke state save karta hai, phir band hota hai. Do autopilot ek saath nahi chal sakte (lock file).
* Server band ho jaye to bhi open positions ka stop-loss broker pe laga rehta hai. Wo DAY order hota hai, isliye agle din engine use dobara lagata hai. **Overnight gap mein stop se neeche fill ho sakta hai.**

## 6. Privacy

`deploy/tradebrain.env`, `journal/` (tokens, trades, state) aur `brain/config.local.json` git-ignored hain. Repo public hai, isliye inhe kabhi commit mat karna.
