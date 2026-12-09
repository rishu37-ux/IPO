"""The 15 agents of the council. Each one owns one kind of evidence and talks to its peers directly."""
from __future__ import annotations

from statistics import mean

from .. import backtest, flows, ipo as ipo_mod, plan, scanner, searchtrends, trends
from .core import HORIZON_TEXT, Agent, stance_word

# NSE stock → sector index name (trends.SECTORS_IN keys). Extend via brain config "stock_sectors".
STOCK_SECTOR = {
    "HDFCBANK": "Bank", "ICICIBANK": "Bank", "KOTAKBANK": "Bank", "AXISBANK": "Bank", "INDUSINDBK": "Bank",
    "SBIN": "PSU Bank", "BANKBARODA": "PSU Bank", "PNB": "PSU Bank", "CANBK": "PSU Bank",
    "TCS": "IT", "INFY": "IT", "WIPRO": "IT", "HCLTECH": "IT", "TECHM": "IT", "LTIM": "IT",
    "TMPV": "Auto", "TMCV": "Auto", "TATAMOTORS": "Auto", "MARUTI": "Auto", "M&M": "Auto", "BAJAJ-AUTO": "Auto", "EICHERMOT": "Auto", "HEROMOTOCO": "Auto",
    "SUNPHARMA": "Pharma", "DRREDDY": "Pharma", "CIPLA": "Pharma", "DIVISLAB": "Pharma",
    "HINDUNILVR": "FMCG", "ITC": "FMCG", "NESTLEIND": "FMCG", "BRITANNIA": "FMCG", "TATACONSUM": "FMCG",
    "TATASTEEL": "Metal", "JSWSTEEL": "Metal", "HINDALCO": "Metal", "VEDL": "Metal", "COALINDIA": "Metal",
    "DLF": "Realty", "GODREJPROP": "Realty", "OBEROIRLTY": "Realty",
    "RELIANCE": "Energy", "ONGC": "Energy", "NTPC": "Energy", "POWERGRID": "Energy", "BPCL": "Energy", "ADANIGREEN": "Energy",
    "BHARTIARTL": "Infra", "LT": "Infra", "ULTRACEMCO": "Infra", "ADANIPORTS": "Infra",
    "BAJFINANCE": "Fin Service", "BAJAJFINSV": "Fin Service", "HDFCLIFE": "Fin Service", "SBILIFE": "Fin Service",
    "ZEEL": "Media", "SUNTV": "Media", "PVRINOX": "Media",
}
# IPO name keyword → sector (used when the IPO record has no "sector" field).
IPO_KEYWORDS = [
    (("bank", "finance", "fintech", "capital", "insurance", "credit", "lending"), "Fin Service"),
    (("energy", "power", "solar", "green", "renewable", "oil", "gas"), "Energy"),
    (("pharma", "health", "hospital", "life science", "diagnostic", "medical"), "Pharma"),
    (("software", "tech", "digital", "infotech", "systems", "data"), "IT"),
    (("auto", "motor", "ev ", "vehicle", "tyre"), "Auto"),
    (("food", "beverage", "consumer", "fmcg", "dairy"), "FMCG"),
    (("steel", "metal", "alloy", "mining", "aluminium"), "Metal"),
    (("realty", "estate", "housing", "construction", "developers"), "Realty"),
    (("logistics", "infra", "cement", "port", "telecom", "engineering", "rail"), "Infra"),
    (("media", "entertainment", "film"), "Media"),
]


def _clip(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))


# ===================================================================== market context

class RegimeAgent(Agent):
    name, title, emoji = "regime", "Market Mood", "🌡️"
    role = "Nifty trend + breadth se market regime (RISK-ON / OFF / CHOPPY) batata hai."
    inputs = ("Nifty daily", "watchlist breadth")
    covers = ("stock", "ipo")
    base_weight = 1.0

    def observe(self, ctx):
        bench = ctx.get(ctx.bench_sym)
        st = trends.trend_state(bench)
        series = [s for s in (ctx.series(sym) for sym in ctx.stocks) if s is not None]
        br = trends.breadth(series)
        rg = trends.market_regime(st, br if br.get("count") else None)
        ctx.market = {"benchmark": ctx.bench_sym, "trend": st.get("trend"), "last": st.get("last"), "adx": st.get("adx"),
                      "ret_1m": st.get("ret_1m"), "breadth": br, **rg}
        txt = f"{rg['verdict']} · {ctx.bench_sym} {st.get('trend')} · bias {rg['bias']} · size {rg['position_size']}"
        self.answers["regime"] = {"text": txt, **rg}
        self.say(txt)
        for n in rg["notes"]:
            self.say(n)

    def react(self, ctx):
        v = ctx.market["verdict"]
        fl = self.ask("flows", "flows") or {}
        if fl.get("fii_5d") is not None and (fl["fii_5d"] < 0) == (v == "RISK-ON"):
            self.say(f"Flows aur trend alag disha me ({fl['text']}) — regime pe kam bharosa", to="chief")
        s_stock = {"RISK-ON": 0.3, "RISK-OFF": -0.45}.get(v, 0.0)
        s_ipo = {"RISK-ON": 0.2, "RISK-OFF": -0.35}.get(v, 0.0)
        for sym in ctx.stocks:
            self.vote(sym, s_stock, f"market {v} — {'trend ke saath long' if s_stock > 0 else 'naye long me savdhaan' if s_stock < 0 else 'selective raho'}")
        for i in ctx.active_ipos:
            self.vote(i["id"], s_ipo, f"market {v} — listing ka mood {'accha' if s_ipo > 0 else 'kamzor' if s_ipo < 0 else 'mixed'}")


class SectorAgent(Agent):
    name, title, emoji = "sector", "Sector Rotation", "🧭"
    role = "Sector indices ka RRG (Leading/Improving/Weakening/Lagging) — paisa kis sector me ghoom raha hai."
    inputs = ("sector indices", "Nifty")
    covers = ("stock", "ipo")
    base_weight = 0.9
    SCORE = {"Leading": 0.4, "Improving": 0.2, "Weakening": -0.1, "Lagging": -0.35}

    def observe(self, ctx):
        self.rows = {}
        if not ctx.use_sectors:
            self.say("Sector check band hai (--no-sectors)")
            return
        bench = ctx.get(ctx.bench_sym)
        for name, sym in ctx.sector_map.items():
            s = ctx.series(sym)
            if s is None:
                continue
            rs = trends.relative_strength(s, bench)
            if "error" not in rs:
                self.rows[name] = rs["quadrant"]
        lead = [k for k, q in self.rows.items() if q == "Leading"]
        lag = [k for k, q in self.rows.items() if q == "Lagging"]
        self.say(f"Leading: {', '.join(lead) or '—'} · Lagging: {', '.join(lag) or '—'}")

    def sector_of(self, ctx, target: str) -> str | None:
        rec = ctx.ipo_by_id.get(target)
        if rec:
            if rec.get("sector"):
                return rec["sector"]
            nm = " " + rec["name"].lower() + " "
            return next((sec for keys, sec in IPO_KEYWORDS if any(k in nm for k in keys)), None)
        return ctx.cfg.get("stock_sectors", {}).get(target) or STOCK_SECTOR.get(target.upper())

    def answer(self, topic, target=None):
        if topic == "sector" and target:
            sec = self.sector_of(self.council.ctx, target)
            q = self.rows.get(sec) if sec else None
            return {"text": f"{target} → {sec or 'sector pata nahi'}" + (f": {q}" if q else ""), "sector": sec, "quadrant": q}
        return super().answer(topic, target)

    def react(self, ctx):
        for t in ctx.stocks + [i["id"] for i in ctx.active_ipos]:
            sec = self.sector_of(ctx, t)
            q = self.rows.get(sec)
            if q:
                self.vote(t, self.SCORE[q], f"sector {sec} {q} quadrant me")


class FlowsAgent(Agent):
    name, title, emoji = "flows", "Smart Money", "🏦"
    role = "FII/DII cash flows aur delivery % — bada paisa kharid raha hai ya bech raha."
    inputs = ("docs/data/flows.json", "NSE bhavcopy delivery (optional)")
    covers = ("stock", "ipo")
    base_weight = 0.7

    def observe(self, ctx):
        rows = flows.load_flows()
        self.an = flows.analyze_flows(rows) if rows else None
        self.demo = bool(flows._file_meta().get("demo")) if rows else False
        if not self.an or "fii_5d" not in self.an:
            self.say("FII/DII data nahi (flows fetch chalayein) — not checked")
            self.stance = None
        else:
            a = self.an
            f5, d5 = a["fii_5d"], a["dii_5d"]
            self.stance = 0.25 if f5 > 0 and d5 > 0 else 0.1 if f5 > 0 else -0.25 if f5 < 0 and d5 < abs(f5) else 0.0
            self.say(f"FII 5D {f5:+,.0f} cr · DII 5D {d5:+,.0f} cr → {a['mood']}" + (" (demo data)" if self.demo else ""))
            self.answers["flows"] = {"text": a["mood"], "fii_5d": f5, "dii_5d": d5}
        hist = flows.load_history(20)
        self.delivery = {}
        if hist:
            for sym in ctx.stocks:
                d = flows.analyze_delivery(hist, sym)
                if "error" not in d:
                    self.delivery[sym] = d

    def react(self, ctx):
        for sym in ctx.stocks:
            d = self.delivery.get(sym)
            s, why = (self.stance or 0.0), []
            if self.stance is not None:
                why.append(self.an["mood"])
            if d:
                read = d["read"].split(" ")[0]
                s += {"ACCUMULATION": 0.35, "DISTRIBUTION": -0.35, "SPECULATIVE": -0.1}.get(read, 0)
                why.append(f"delivery {d['deliv_pct']}% ({read})")
            if why:
                self.vote(sym, s, " · ".join(why))
        if self.stance is not None:
            for i in ctx.active_ipos:
                self.vote(i["id"], self.stance * 0.8, f"secondary market flows: {self.an['mood']}", weight=self.weight * 0.6)


# ===================================================================== stock evidence

class TechnicalAgent(Agent):
    name, title, emoji = "technical", "Chart Reader", "📈"
    role = "Daily chart: trend (EMA 20/50/200, ADX, structure) + scanner signals (breakout, EMA cross, Supertrend, RSI, volume)."
    inputs = ("daily OHLCV",)
    base_weight = 1.2

    def observe(self, ctx):
        self.rows = {}
        for sym in ctx.stocks:
            s = ctx.series(sym)
            if s is None:
                continue
            a, t = scanner.analyze(s), trends.trend_state(s)
            if "error" in a or "error" in t:
                continue
            self.rows[sym] = {"scan": a, "trend": t}
        ctx.tech = self.rows
        up = [s for s, r in self.rows.items() if "UP" in r["trend"]["trend"]]
        self.say(f"{len(self.rows)} charts padhe · uptrend: {', '.join(up) or '—'}")

    def react(self, ctx):
        reg = self.ask("regime", "regime")
        for sym, r in self.rows.items():
            a, t = r["scan"], r["trend"]
            stance = 0.55 * _clip(a["score"] / 4) + 0.45 * _clip(t["score"] / 4)
            if reg and reg.get("bias") == "long" and stance > 0:
                stance += 0.05
            sig = set(a["signals"])
            horizon = "swing" if sig & {"breakout_20", "ema_bull_cross", "supertrend_buy", "volume_spike", "nr7_squeeze", "gap_up"} else \
                "positional" if "STRONG" in t["trend"] else "swing"
            top = ", ".join(a["signals"][:3]) or "koi signal nahi"
            self.vote(sym, stance, f"{t['trend']} · scanner {a['score']:+} ({top})", horizon=horizon)


class MomentumAgent(Agent):
    name, title, emoji = "momentum", "Momentum / RS", "🚀"
    role = "1M/3M/6M momentum rank aur Nifty ke mukable relative strength (RS quadrant)."
    inputs = ("daily OHLCV", "Nifty")
    base_weight = 1.0

    def observe(self, ctx):
        bench = ctx.get(ctx.bench_sym)
        states = []
        self.rs = {}
        for sym in ctx.stocks:
            s = ctx.series(sym)
            if s is None:
                continue
            t = trends.trend_state(s)
            if "error" in t:
                continue
            rs = trends.relative_strength(s, bench)
            self.rs[sym] = rs.get("quadrant")
            t["symbol"] = sym
            states.append(t)
        self.ranked = trends.rank_momentum(states)
        self.rank = {t["symbol"]: i for i, t in enumerate(self.ranked)}
        self.state = {t["symbol"]: t for t in self.ranked}
        top = [t["symbol"] for t in self.ranked[:3]]
        self.say(f"Momentum top 3: {', '.join(top) or '—'}")

    def react(self, ctx):
        n = max(1, len(self.ranked))
        for sym, i in self.rank.items():
            pct = 1 - i / max(1, n - 1) if n > 1 else 0.5
            stance = (pct - 0.5) * 1.0
            q = self.rs.get(sym)
            stance += {"Leading": 0.2, "Improving": 0.1, "Weakening": -0.05, "Lagging": -0.2}.get(q, 0)
            sec = self.ask("sector", "sector", sym) if q in ("Leading", "Improving") else None
            note = ""
            if sec and sec.get("quadrant") in ("Leading", "Improving"):
                stance += 0.1
                note = f" · sector {sec['sector']} bhi {sec['quadrant']} (double confirm)"
            t = self.state[sym]
            long_ok = "UP" in t["trend"] and t.get("ema200") and t["last"] > t["ema200"] and (t.get("ret_6m") or 0) > 0
            horizon = "long-term" if long_ok and pct >= 0.66 and q in ("Leading", "Improving") else "positional"
            self.vote(sym, stance, f"momentum rank {i + 1}/{n} · RS {q or '—'}{note}", horizon=horizon)


class BuzzAgent(Agent):
    name, title, emoji = "buzz", "Crowd Watcher", "🔊"
    role = "Unusual volume (RVOL) — log kis stock pe toot pade hain; volume price ko confirm karta hai ya nahi."
    inputs = ("daily volume",)
    base_weight = 0.6

    def observe(self, ctx):
        self.rows = {}
        for sym in ctx.stocks:
            s = ctx.series(sym)
            if s is None:
                continue
            va = searchtrends.volume_attention(s)
            if "error" not in va:
                self.rows[sym] = va
        ctx.buzz = self.rows
        hot = [f"{k} {v['rvol']:.1f}×" for k, v in sorted(self.rows.items(), key=lambda kv: -kv[1]["rvol"]) if v["attention"] in ("EXTREME", "HIGH")]
        self.say(f"Unusual volume: {', '.join(hot) or 'koi nahi'}")

    def react(self, ctx):
        for sym, v in self.rows.items():
            att, chg = v["attention"], v["change_pct"]
            if att in ("EXTREME", "HIGH"):
                s = 0.25 if chg > 0 else -0.3
                self.vote(sym, s, f"RVOL {v['rvol']:.1f}× ({att}) {'kharidari' if chg > 0 else 'bikwali'} ke saath {chg:+.1f}%", horizon="swing")
                if att == "EXTREME":
                    self.say(f"{sym} pe crowd bahut zyada — late entry ka khatra", to="skeptic", target=sym)


class QuantAgent(Agent):
    name, title, emoji = "quant", "Backtester", "🧪"
    role = "Walk-forward optimizer: is stock pe kaunsi strategy ka asli (out-of-sample) edge tha, aur trade kitne din chalta tha."
    inputs = ("daily OHLCV (2y)",)
    base_weight = 0.8

    def observe(self, ctx):
        self.best = {}
        if not ctx.use_quant:
            self.say("Backtest band hai (--no-quant)")
            return
        for sym in ctx.stocks:
            s = ctx.series(sym)
            if s is None or len(s.candles) < 150:
                continue
            try:
                rows = backtest.optimize(s, min_trades=6)
            except ValueError:
                continue
            self.best[sym] = rows[0]
        robust = [f"{k}:{v['strategy']}" for k, v in self.best.items() if v["verdict"] == "ROBUST"]
        self.say(f"{len(self.best)} stocks test kiye · ROBUST edge: {', '.join(robust) or 'kisi me nahi'}")

    def answer(self, topic, target=None):
        if topic == "holding" and target in self.best:
            b = self.best[target]
            return {"text": f"{b['strategy']} ({b['verdict']}): max {b['recommended']['max_bars']} bars hold", "bars": b["recommended"]["max_bars"]}
        return super().answer(topic, target)

    def react(self, ctx):
        for sym, b in self.best.items():
            bars = b["recommended"]["max_bars"]
            horizon = "swing" if bars <= 10 else "positional"
            oos = b["oos"]["expectancy_r"]
            s = {"ROBUST": 0.3, "FRAGILE": 0.08, "UNPROVEN": 0.0, "TOO FEW TRADES": 0.0}.get(b["verdict"], -0.15)
            if b["oos"]["trades"] < 10:
                s *= 0.6  # thin out-of-sample sample: trust it less
            self.vote(sym, s, f"best: {b['strategy']} {b['verdict']} · OOS {oos:+.2f}R/trade · {b['oos']['trades']} trades · hold ≤{bars} din",
                      horizon=horizon)


class OddsAgent(Agent):
    name, title, emoji = "odds", "Time Machine", "🎲"
    role = "Candidate trade ka entry/stop/target banata hai aur 2,000 replays se target-pehle-ya-stop-pehle ki odds nikalta hai."
    inputs = ("daily OHLCV", "Chart Reader levels")
    base_weight = 0.9

    def observe(self, ctx):
        self.plans = {}
        self.say("Ready — Chief jin stocks ke liye poochega unka plan + odds banaunga")

    def answer(self, topic, target=None):
        ctx = self.council.ctx
        if topic != "plan" or not target:
            return super().answer(topic, target)
        if target in self.plans:
            return self.plans[target]
        s = ctx.series(target)
        if s is None:
            return {"text": "data nahi"}
        try:
            p = plan.build(s, ctx.cfg, side="long", runs=2000)
        except ValueError as exc:
            return {"text": f"plan nahi bana: {exc}"}
        o = p["odds"]
        res = {"text": f"entry {p['entry']} · stop {p['stop']} · target {p['target']} · R:R {p['reward_risk']} · "
                       f"target-pehle {o['p_target'] * 100:.0f}% · {p['odds_verdict']}",
               "entry": p["entry"], "stop": p["stop"], "target": p["target"], "t1": p["t1"], "rr": p["reward_risk"],
               "p_target": round(o["p_target"], 3), "p_stop": round(o["p_stop"], 3), "expected_r": round(o["expected_r"], 3),
               "verdict": p["odds_verdict"], "decision": p["decision"], "qty": p["size"]["qty"],
               "capital_used_pct": p["size"]["capital_used_pct"], "max_loss": p["size"]["max_loss"],
               "days_to_target": o.get("median_bars_to_target")}
        self.plans[target] = res
        st = 0.3 if p["odds_verdict"] == "FAVOURABLE" else 0.0 if p["odds_verdict"] == "MARGINAL" else -0.35
        self.vote(target, st, f"{p['odds_verdict']}: target-pehle {o['p_target'] * 100:.0f}% vs stop {o['p_stop'] * 100:.0f}% "
                              f"(R:R {p['reward_risk']} pe breakeven {o['breakeven_win_rate'] * 100:.0f}%) · exp {o['expected_r']:+.2f}R")
        return res


# ===================================================================== IPO evidence

class IPOAgent(Agent):
    name, title, emoji = "ipo", "IPO Analyst", "🆕"
    role = "Har IPO ka score: GMP, GMP trend, QIB/NII/retail subscription, SME risk; listed IPOs se GMP ki accuracy check."
    inputs = ("docs/data/ipos.json",)
    covers = ("ipo",)
    base_weight = 1.3

    def observe(self, ctx):
        self.scores = {i["id"]: ipo_mod.score(i, ctx.today) for i in ctx.ipos}
        listed = [(i, self.scores[i["id"]]) for i in ctx.ipos if self.scores[i["id"]]["status"] == "listed"]
        errs = [sc["actual_gain_pct"] - sc["est_gain_pct"] for _, sc in listed
                if sc["actual_gain_pct"] is not None and sc["est_gain_pct"] is not None]
        self.calib = round(mean(errs), 1) if errs else None
        act = len(ctx.active_ipos)
        msg = f"{act} active IPO (open/upcoming/closed)"
        if self.calib is not None:
            msg += f" · GMP calibration: listed IPOs me actual − estimate = {self.calib:+.1f}% avg ({len(errs)} IPO)"
        self.say(msg + (" · ⚠ demo IPO data" if ctx.ipo_demo else ""))
        for i in ctx.active_ipos:
            self.answers[("score", i["id"])] = {"text": f"score {self.scores[i['id']]['score']} · {self.scores[i['id']]['call']}",
                                                 **self.scores[i["id"]]}

    def react(self, ctx):
        for i in ctx.active_ipos:
            sc = self.scores[i["id"]]
            self.vote(i["id"], (sc["score"] - 55) / 30, f"score {sc['score']}/100 · " + "; ".join(sc["reasons"][:3]))


class ListingAgent(Agent):
    name, title, emoji = "listing", "Listing Strategist", "⏳"
    role = "IPO me kitne lots aur kitne time ke liye: listing-day exit, partial hold ya skip — market, sector aur flows se poochkar."
    inputs = ("IPO Analyst", "Market Mood", "Sector Rotation", "Smart Money")
    covers = ("ipo",)
    base_weight = 1.0

    def observe(self, ctx):
        self.plans = {}

    def react(self, ctx):
        reg = self.ask("regime", "regime") or {}
        fl = self.ask("flows", "flows") or {}
        for i in ctx.active_ipos:
            sc = self.council.agents["ipo"].scores[i["id"]]
            sec = self.ask("sector", "sector", i["id"]) or {}
            gain, sub = sc["est_gain_pct"], i.get("subscription") or {}
            qib, retail = sub.get("qib") or 0, sub.get("retail")
            hist = i.get("gmpHistory") or []
            falling = len(hist) >= 2 and hist[-1]["gmp"] < hist[0]["gmp"]
            sme = i.get("type") == "SME"
            price = i["priceHigh"]
            hot_sector = sec.get("quadrant") in ("Leading", "Improving")
            risk_off = reg.get("verdict") == "RISK-OFF"
            if gain is None:
                horizon, plan_txt, s = "listing-day", "GMP data nahi — pehle GMP/subscription aane do", 0.0
            elif gain <= 0:
                horizon, plan_txt, s = "listing-day", "GMP zero/negative — skip. Allot ho jaye to listing pe exit, average mat karo", -0.35
            elif sc["status"] == "upcoming" and not sub:
                horizon, s = "listing-day", 0.05 if gain >= 10 else -0.05
                plan_txt = "WATCH — subscription ke Day 2 tak ruko (QIB demand dekho), phir faisla"
            elif not sme and gain >= 25 and qib >= 50 and hot_sector and not risk_off and not falling:
                horizon = "positional"
                plan_txt = (f"Listing pe 50% book karo; baaki 50% 1–3 mahine hold, stop = issue price ₹{price:g}. "
                            "Sector strong + QIB demand bhari, isliye partial hold")
                s = 0.3
            elif gain >= 10 and not falling:
                horizon = "listing-day"
                plan_txt = "Listing day pe poora exit. Agar open estimate se upar ho to 2–3% trailing stop lagao, warna opening pe becho"
                s = 0.15
            else:
                horizon = "listing-day"
                plan_txt = "Gain chhota" + (" aur GMP gir raha" if falling else "") + " — apply karna ho to sirf 1 lot, listing pe turant exit"
                s = -0.1
            if sme:
                plan_txt += " · SME: liquidity kam, listing day hi nikal jao"
            if sc["status"] == "closed":
                plan_txt = "Bidding band. " + plan_txt
            lots = (f"{i.get('minLots', 1)} lots (SME minimum)" if sme else
                    "1 lot — retail oversubscribed hai, allotment lottery se hoti hai; zyada lots se chance nahi badhta (family ke alag PAN se apply karo)"
                    if (retail or 0) > 1 else "1–2 lot (retail me demand kam, allotment aasaan par risk bhi)")
            self.plans[i["id"]] = {"horizon": horizon, "exit_plan": plan_txt, "lots": lots,
                                   "listing_date": i.get("listingDate"), "close_date": i.get("closeDate")}
            why = [f"est. gain {gain:+.1f}%" if gain is not None else "GMP nahi", f"QIB {qib}x" if sub else "subscription nahi",
                   f"sector {sec.get('sector') or '?'} {sec.get('quadrant') or ''}".strip(), f"market {reg.get('verdict', '?')}"]
            if fl.get("text"):
                why.append(f"flows: {fl['text']}")
            self.vote(i["id"], s, " · ".join(why), horizon=horizon)


# ===================================================================== qualitative + personal

class ResearchAgent(Agent):
    name, title, emoji = "research", "News & Research", "📰"
    role = "News, results, RHP/fundamentals ke notes (Claude web search karke `agents note` se daalta hai). Na ho to 'not checked'."
    inputs = ("docs/data/research.json",)
    covers = ("stock", "ipo")
    base_weight = 1.0
    SENT = {"bullish": 0.5, "positive": 0.5, "bearish": -0.5, "negative": -0.5, "neutral": 0.0}

    def observe(self, ctx):
        self.notes = {}
        for n in ctx.notes:
            self.notes.setdefault(n["target"], []).append(n)
        targets = ctx.stocks + [i["id"] for i in ctx.active_ipos]
        self.unchecked = [t for t in targets if t not in self.notes]
        self.say(f"{sum(len(v) for v in self.notes.values())} research notes · not checked: {len(self.unchecked)} targets")

    def react(self, ctx):
        for t, notes in self.notes.items():
            if t not in ctx.stocks and t not in ctx.ipo_by_id:
                continue
            s = mean(self.SENT.get(n["sentiment"], 0) for n in notes)
            heavy = any(n.get("tag") in ("fundamentals", "results", "governance") for n in notes)
            self.vote(t, s * (1.3 if heavy else 1), "; ".join(f"[{n['sentiment']}] {n['text']}" for n in notes[-2:]))


class CoachAgent(Agent):
    name, title, emoji = "coach", "Coach (Journal)", "🧠"
    role = "Aapke journal aur lessons se seekhta hai — galtiyan, best/worst setups — aur risk ko salah deta hai."
    inputs = ("journal/trades.jsonl", "brain/lessons.md")
    covers = ()
    base_weight = 0.5

    def observe(self, ctx):
        st = ctx.journal
        self.size_mult = 1.0
        if not st or not st.get("trades"):
            self.say("Journal khaali — pehle paper trades karo, phir main aapke pattern bata paunga")
        else:
            msg = f"{st['trades']} trades · win {st['win_rate']}% · avg R {st.get('avg_r')}"
            if (st.get("net_pnl") or 0) < 0 or (st.get("worst_losing_streak") or 0) >= 4:
                self.size_mult = 0.5
                msg += " → abhi size aadha rakho"
            worst = list((st.get("by_setup") or {}).items())[-1:] if st.get("by_setup") else []
            if worst and worst[0][1]["net"] < 0:
                msg += f" · sabse kharab setup: {worst[0][0]}"
            if st.get("top_mistakes"):
                msg += f" · top galti: {next(iter(st['top_mistakes']))}"
            self.say(msg)
        if ctx.lessons:
            self.say(f"Yaad rakho: {ctx.lessons[-1]}")
        self.answers["size"] = {"text": f"size multiplier {self.size_mult}", "mult": self.size_mult}

    def react(self, ctx):
        self.say(f"Size multiplier {self.size_mult} rakho", to="risk", kind="finding")


# ===================================================================== debate + control

class SkepticAgent(Agent):
    name, title, emoji = "skeptic", "Devil's Advocate", "😈"
    role = "Har positive pick pe counter-argument dhoondhta hai aur jis agent ne vote diya usse seedha sawal karta hai."
    inputs = ("sab agents ke votes", "Crowd Watcher", "Smart Money", "News")
    covers = ("stock", "ipo")
    base_weight = 1.0

    def challenge(self, ctx):
        prelim = self.council.prelim
        hit = 0
        for t, conv in prelim.items():
            if conv <= 0.05:
                continue
            issues = self._issues_stock(ctx, t) if t in ctx.stocks else self._issues_ipo(ctx, t)
            for who, txt, severe in issues:
                self.bus.send(self.name, who, "challenge", txt, t, severe=severe)
                reply = ("Sahi — abhi research nahi hui, note aane tak isse plus mat gino" if who == "research" else
                         "Sahi baat — meri conviction kam karo" if severe else "Noted, par setup ab bhi valid hai")
                self.bus.send(who, self.name, "concede" if severe else "reply", reply, t)
            if issues:
                hit += 1
                sev = sum(0.2 if s else 0.08 for _, _, s in issues)
                self.vote(t, -min(0.7, sev), " | ".join(txt for _, txt, _ in issues))
        self.say(f"{hit} positive picks pe sawal uthaye" if hit else "Koi positive pick nahi jis pe sawal uthana pade")

    def _issues_stock(self, ctx, sym):
        out = []
        r = (ctx.tech or {}).get(sym)
        if r:
            a, t = r["scan"], r["trend"]
            if a.get("rsi") and a["rsi"] >= 72:
                out.append(("technical", f"RSI {a['rsi']:.0f} — overbought, pullback ka wait?", True))
            if t.get("ema20") and t["last"] > t["ema20"] * 1.08:
                out.append(("momentum", f"Price EMA20 se {(t['last'] / t['ema20'] - 1) * 100:.0f}% upar — late entry", True))
            if "near_resistance" in a["signals"]:
                out.append(("technical", "Resistance ke bilkul neeche — breakout confirm hone do", False))
            if not t.get("ema200") or t["last"] < t["ema200"]:
                out.append(("momentum", "EMA200 ke neeche — long-term hold mat bolo", False))
        b = (ctx.buzz or {}).get(sym)
        if b and b["attention"] == "EXTREME":
            out.append(("buzz", f"RVOL {b['rvol']:.1f}× — crowded trade, volatility zyada", False))
        q = self.council.agents["quant"].best.get(sym) if "quant" in self.council.agents else None
        if q and q["verdict"] in ("OVERFIT", "NO EDGE"):
            out.append(("quant", f"Backtest: {q['verdict']} — is stock pe setup ka history me edge nahi", True))
        fl = self.council.agents["flows"]
        if getattr(fl, "stance", None) is not None and fl.stance < 0:
            out.append(("flows", "FII lagatar bech rahe — rally pe supply aayegi", False))
        return out

    def _issues_ipo(self, ctx, iid):
        i = ctx.ipo_by_id[iid]
        sc = self.council.agents["ipo"].scores[iid]
        out, sub = [], i.get("subscription") or {}
        if i.get("type") == "SME":
            out.append(("ipo", "SME IPO — liquidity kam, GMP aasani se manipulate hota hai", True))
        hist = i.get("gmpHistory") or []
        if len(hist) >= 2 and hist[-1]["gmp"] < max(h["gmp"] for h in hist):
            out.append(("listing", f"GMP peak {max(h['gmp'] for h in hist)} se gir kar {hist[-1]['gmp']} — demand thandi ho rahi", True))
        if not sub:
            out.append(("ipo", "Subscription data nahi — sirf GMP pe bharosa risky", False))
        elif (sub.get("qib") or 0) < 5:
            out.append(("ipo", f"QIB sirf {sub.get('qib')}x — institutions convinced nahi", True))
        if sc["est_gain_pct"] and sc["est_gain_pct"] > 60:
            out.append(("listing", "60%+ GMP — hype zone, listing ke baad tezi se girne ka khatra", False))
        if iid in self.council.agents["research"].unchecked:
            out.append(("research", "RHP/fundamentals check nahi hue — sirf listing gain ke liye socho", False))
        return out


class RiskAgent(Agent):
    name, title, emoji = "risk", "Risk Officer", "🛡️"
    role = "Brain ke hard rules lagata hai: paper mode, risk/trade, R:R, max positions, RISK-OFF me naye long, IPO capital limit. Veto power."
    inputs = ("brain/config", "brain/rules.md", "Market Mood", "Coach", "Time Machine")
    covers = ()
    base_weight = 0

    def observe(self, ctx):
        c = ctx.cfg
        self.say(f"Mode {c.get('mode', 'paper')} · risk/trade {c['risk_per_trade_pct']}% · min R:R {c['min_reward_risk']} · "
                 f"max positions {c['max_open_positions']}")

    def review(self, ctx, decisions):
        c = ctx.cfg
        reg = self.ask("regime", "regime") or {}
        coach = self.ask("coach", "size") or {}
        mult = (0.5 if reg.get("position_size") == "half" else 1.0) * (coach.get("mult") or 1.0)
        slots = max(0, int(c["max_open_positions"]) - ctx.open_positions)
        cap = float(c["capital"])
        buys = 0
        for d in sorted(decisions, key=lambda d: -d["conviction"]):
            if d["kind"] == "stock" and d["action"] == "BUY":
                p = d.get("plan") or {}
                why = None
                if reg.get("verdict") == "RISK-OFF" and d["conviction"] < 0.6:
                    why = "RISK-OFF market — naya long sirf bahut strong conviction pe"
                elif p.get("rr") is not None and p["rr"] < float(c["min_reward_risk"]):
                    why = f"R:R {p['rr']} < {c['min_reward_risk']} (rule 4)"
                elif p.get("decision") == "NO-TRADE":
                    why = "plan NO-TRADE (target/size check fail)"
                elif buys >= slots:
                    why = f"max {c['max_open_positions']} open positions (rule 6) — slot khali nahi"
                if why:
                    d["action"], d["vetoed"] = "WATCH", why
                    self.say(f"VETO {d['target']}: {why} → WATCH", to="chief", kind="veto", target=d["target"])
                else:
                    buys += 1
                    if p.get("qty"):
                        qty = int(p["qty"] * mult)
                        cap_pct = float(c.get("max_position_pct", 25))
                        if p["entry"] and qty * p["entry"] > cap * cap_pct / 100:
                            qty = int(cap * cap_pct / 100 / p["entry"])
                            d.setdefault("notes", []).append(f"ek stock me max {cap_pct:g}% capital (concentration limit)")
                        d["qty"] = max(0, qty)
                        d["alloc_pct"] = round(qty * p["entry"] / cap * 100, 1) if cap else None
                        d["max_loss"] = round(qty * abs(p["entry"] - p["stop"]), 2)
                    if mult < 1:
                        d.setdefault("notes", []).append(f"size ×{mult} (regime/coach)")
            if d["kind"] == "ipo" and d["action"] in ("APPLY", "APPLY (small)"):
                inv = d.get("min_investment") or 0
                if inv > cap * 0.3:
                    d["action"], d["vetoed"] = "SKIP", f"1 application ₹{inv:,.0f} = capital ka {inv / cap * 100:.0f}% (limit 30%)"
                    self.say(f"VETO {d['name']}: {d['vetoed']}", to="chief", kind="veto", target=d["target"])
                else:
                    d["alloc_pct"] = round(inv / cap * 100, 1) if cap else None
        if c.get("mode", "paper") == "paper":
            for d in decisions:
                if d["action"] in ("BUY", "APPLY", "APPLY (small)"):
                    d.setdefault("notes", []).append("paper mode: pehle paper me test karo (rule 1)")
        return decisions


class ChiefAgent(Agent):
    name, title, emoji = "chief", "Chief Advisor", "👔"
    role = "Sab agents ke votes ko unke weight aur trust se jodta hai, Odds aur Risk se confirm karta hai, aur final summary likhta hai."
    inputs = ("sab agents",)
    covers = ()
    base_weight = 0

    def tally(self, target):
        vs = [v for v in self.council.votes if v.target == target and v.weight > 0]
        if not vs:
            return 0.0, 0.0, []
        tw = sum(v.weight for v in vs)
        conv = sum(v.weight * v.stance for v in vs) / tw
        same = sum(v.weight for v in vs if (v.stance > 0) == (conv > 0) and abs(v.stance) >= 0.05) / tw
        return round(conv, 3), round(same, 2), vs

    def horizon(self, vs, default):
        score = {}
        for v in vs:
            if v.horizon and v.stance > 0:
                score[v.horizon] = score.get(v.horizon, 0) + v.weight * v.stance
        return max(score, key=score.get) if score else default


__all__ = [n for n in dir() if n.endswith("Agent")] + ["STOCK_SECTOR", "HORIZON_TEXT", "stance_word"]
