"""Run the agent council: build context, run the debate rounds, decide, summarise, learn.

Rounds
  1 observe   every agent reads its own data and posts findings
  2 react     agents ask peers directly (p2p) and vote on stocks / IPOs
  3 verify    Chief asks Time Machine for plans on the best stock candidates; Devil's Advocate challenges
  4 control   Risk Officer applies hard rules (vetoes, sizing); Chief writes the final calls and summary
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .. import config, ipo as ipo_mod, journal, paper, trends
from ..config import BRAIN, JOURNAL, ROOT
from . import roster
from .core import HORIZON_TEXT, RELATION_TYPES, Bus, mesh, stance_word

RESEARCH = Path(os.environ.get("TRADEBRAIN_RESEARCH", ROOT / "docs" / "data" / "research.json"))
OUT = ROOT / "docs" / "data" / "agents.json"
INDEX_NAMES = {"NIFTY", "NIFTY50", "BANKNIFTY", "SENSEX", "FINNIFTY", "INDIAVIX"}
ORDER = ["regime", "sector", "flows", "research", "coach", "technical", "momentum", "buzz", "quant", "ipo", "listing", "odds",
         "skeptic", "risk", "chief"]
CLASSES = {c.name: c for c in (roster.RegimeAgent, roster.SectorAgent, roster.FlowsAgent, roster.ResearchAgent, roster.CoachAgent,
                               roster.TechnicalAgent, roster.MomentumAgent, roster.BuzzAgent, roster.QuantAgent, roster.IPOAgent,
                               roster.ListingAgent, roster.OddsAgent, roster.SkepticAgent, roster.RiskAgent, roster.ChiefAgent)}
STOCK_ACTIONS = ("BUY", "WATCH", "WAIT", "AVOID")
IPO_ACTIONS = ("APPLY", "APPLY (small)", "WATCH", "SKIP", "LISTING PLAN")


def history_path() -> Path:
    return JOURNAL / "agents_history.json"


# --------------------------------------------------------------------------- research notes

def load_notes(path: Path | None = None, today: str | None = None, max_age_days: int = 30) -> list[dict]:
    p = Path(path or RESEARCH)
    if not p.exists():
        return []
    rows = json.loads(p.read_text(encoding="utf-8")).get("notes", [])
    if today:
        cut = (date.fromisoformat(today) - timedelta(days=max_age_days)).isoformat()
        rows = [n for n in rows if n.get("date", today) >= cut]
    return rows


NOTE_TAGS = {"news", "results", "fundamentals", "governance", "gmp"}


def add_note(target: str, sentiment: str, text: str, source: str | None = None, tag: str | None = None,
             path: Path | None = None, today: str | None = None) -> dict:
    if sentiment not in roster.ResearchAgent.SENT:
        raise ValueError(f"sentiment: {', '.join(roster.ResearchAgent.SENT)}")
    # notes come from web research and end up on the public site: keep them short, plain and with a real link
    target, text = str(target).strip()[:80], " ".join(str(text).split())[:400]
    if not target or not text:
        raise ValueError("target aur text dono chahiye")
    if source and not str(source).lower().startswith(("https://", "http://")):
        raise ValueError("--url http(s):// se shuru hona chahiye")
    if tag and tag not in NOTE_TAGS:
        raise ValueError(f"tag: {', '.join(sorted(NOTE_TAGS))}")
    p = Path(path or RESEARCH)
    doc = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"notes": []}
    note = {"target": target, "sentiment": sentiment, "text": text, "source": source, "tag": tag,
            "date": today or date.today().isoformat()}
    doc["notes"].append(note)
    doc["updatedAt"] = note["date"]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return note


# --------------------------------------------------------------------------- context

class Context:
    def __init__(self, cfg, get_series, today, symbols=None, ipo_path=None, notes_path=None, use_sectors=True, use_quant=True):
        self.cfg, self._get, self.today = cfg, get_series, today
        mkt = cfg["market"].upper()
        self.bench_sym = cfg.get("benchmark") or trends.BENCHMARK.get(mkt, "^NSEI")
        self.sector_map = cfg.get("sectors") or (trends.SECTORS_IN if mkt == "IN" else trends.SECTORS_US)
        self.stocks = [s.upper() for s in (symbols or cfg.get("watchlist") or []) if s.upper() not in INDEX_NAMES]
        self.use_sectors, self.use_quant = use_sectors, use_quant
        self.cache, self.errors, self.demo = {}, [], False
        try:
            doc = ipo_mod.load(ipo_path)
        except FileNotFoundError:
            doc = {"ipos": []}
        self.ipo_demo = bool(doc.get("demo"))
        self.ipos = doc.get("ipos", [])
        for i in self.ipos:
            i.setdefault("id", i["name"].lower().replace(" ", "-"))
        self.ipo_by_id = {i["id"]: i for i in self.ipos}
        self.active_ipos = [i for i in self.ipos if ipo_mod.status(i, today) in ("open", "upcoming", "closed")]
        self.notes = load_notes(notes_path, today)
        rows = journal.read_all()
        self.journal = journal.stats(rows) if rows else None
        les = BRAIN / "lessons.md"
        self.lessons = [ln[2:].strip() for ln in les.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")] if les.exists() else []
        try:
            self.open_positions = len(paper.load(cfg)["positions"])
        except Exception:
            self.open_positions = 0
        self.market, self.tech, self.buzz = {}, {}, {}

    def get(self, sym):
        if sym not in self.cache:
            s = self._get(sym, "1d")
            self.cache[sym] = s
            self.demo = self.demo or s.is_demo
        return self.cache[sym]

    def series(self, sym):
        try:
            return self.get(sym)
        except Exception as exc:
            msg = f"{sym}: {exc}"
            if msg not in self.errors:
                self.errors.append(msg)
            return None


# --------------------------------------------------------------------------- scorecard (learning)

def scorecard(history: list[dict], prices: dict, today: str, min_days: int = 7, min_samples: int = 8) -> dict:
    """For past calls old enough, was each agent's stance on the right side of the move? → trust multiplier."""
    cut = (date.fromisoformat(today) - timedelta(days=min_days)).isoformat()
    per: dict[str, list[int]] = {}
    checked = 0
    for h in history:
        px = prices.get(h["target"])
        if h.get("kind") != "stock" or h["date"] > cut or not px or not h.get("price"):
            continue
        ret = px / h["price"] - 1
        if abs(ret) < 0.005:
            continue
        checked += 1
        for agent, st in (h.get("stances") or {}).items():
            if abs(st) >= 0.15:
                per.setdefault(agent, []).append(1 if (st > 0) == (ret > 0) else 0)
    out = {}
    for a, hits in per.items():
        rate = sum(hits) / len(hits)
        trust = round(0.8 + 0.4 * rate, 3) if len(hits) >= min_samples else 1.0
        out[a] = {"samples": len(hits), "hit_rate": round(rate * 100, 1), "trust": trust}
    return {"checked_calls": checked, "agents": out}


def _load_history() -> list[dict]:
    p = history_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def _save_history(rows: list[dict]):
    p = history_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rows[-2000:], ensure_ascii=False) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- the council

class Council:
    def __init__(self, ctx: Context, trust: dict | None = None):
        self.ctx, self.bus = ctx, Bus()
        self.votes, self.prelim = [], {}
        self.agents = {n: CLASSES[n]() for n in ORDER}
        for a in self.agents.values():
            a.bind(self)
            if trust and a.name in trust:
                a.trust = trust[a.name]

    def _round(self, n, method):
        self.bus.round = n
        for name in ORDER:
            a = self.agents[name]
            try:
                getattr(a, method)(self.ctx)
            except Exception as exc:  # one broken agent must not stop the council
                self.ctx.errors.append(f"{name}.{method}: {exc.__class__.__name__}: {exc}")
                a.say(f"⚠ {method} me error: {exc.__class__.__name__}")

    def run(self) -> dict:
        ctx, chief = self.ctx, self.agents["chief"]
        self._round(1, "observe")
        if not ctx.market:
            raise RuntimeError("Market data nahi mila — " + "; ".join(ctx.errors[:3]))
        self._round(2, "react")

        # round 3: verify — Chief asks Time Machine (p2p) about the best stock candidates, Skeptic challenges.
        self.bus.round = 3
        targets = ctx.stocks + [i["id"] for i in ctx.active_ipos]
        self.prelim = {t: chief.tally(t)[0] for t in targets}
        cands = sorted((t for t in ctx.stocks if self.prelim.get(t, 0) >= 0.1), key=lambda t: -self.prelim[t])[:5]
        plans = {t: chief.ask("odds", "plan", t) for t in cands}
        self.prelim = {t: chief.tally(t)[0] for t in targets}
        self._round(3, "challenge")

        # round 4: decide + control
        self.bus.round = 4
        decisions = [self._decide_stock(t, plans.get(t)) for t in ctx.stocks if chief.tally(t)[2]]
        decisions += [self._decide_ipo(i) for i in ctx.active_ipos]
        decisions = self.agents["risk"].review(ctx, decisions)
        for d in decisions:
            chief.say(f"{d['action']} — {d['headline']}", kind="decision", target=d["target"], action=d["action"],
                      conviction=d["conviction"])
        summary = self._summary(decisions)
        for line in summary["lines"][:3]:
            chief.say(line)
        return self._result(decisions, summary)

    # ------------------------------------------------------------------ decisions
    def _votes_out(self, vs):
        return [{"agent": v.agent, "stance": v.stance, "word": stance_word(v.stance), "weight": v.weight, "reason": v.reason,
                 "horizon": v.horizon} for v in sorted(vs, key=lambda v: -abs(v.stance) * v.weight)]

    def _decide_stock(self, sym, plan_):
        chief = self.agents["chief"]
        conv, agree, vs = chief.tally(sym)
        horizon = chief.horizon(vs, "swing")
        if conv >= 0.3:
            action = "BUY"
        elif conv >= 0.12:
            action = "WATCH"
        elif conv <= -0.3:
            action = "AVOID"
        else:
            action = "WAIT"
        if action in ("BUY", "WATCH") and not plan_:
            plan_ = chief.ask("odds", "plan", sym)
        if action == "BUY" and plan_ and plan_.get("verdict") == "UNFAVOURABLE":
            action = "WATCH"
        q = self.agents["quant"].best.get(sym)
        hold = q["recommended"]["max_bars"] if q else None
        pros = [v.reason for v in sorted(vs, key=lambda v: -v.stance * v.weight) if v.stance > 0.1][:3]
        cons = [v.reason for v in sorted(vs, key=lambda v: v.stance * v.weight) if v.stance < -0.1][:3]
        price = self.ctx.cache[sym].closes[-1] if sym in self.ctx.cache else None
        d = {"kind": "stock", "target": sym, "name": sym, "action": action, "conviction": conv, "agreement": agree,
             "confidence": round(min(1.0, abs(conv) * 1.4) * (0.5 + agree / 2) * 100), "horizon": horizon,
             "horizon_text": HORIZON_TEXT[horizon], "hold_bars_hint": hold, "price": round(price, 2) if price else None,
             "plan": plan_ if plan_ and "entry" in plan_ else None, "pros": pros, "cons": cons, "votes": self._votes_out(vs),
             "notes": []}
        if action in ("BUY", "WATCH") and d["plan"]:
            p = d["plan"]
            d["review_on"] = self._review_date(horizon)
            d["alert"] = f"python -m tradebrain alert add {sym} --above {p['entry']}" if action == "WATCH" else \
                f"python -m tradebrain alert add {sym} --below {p['stop']} --note stop"
        d["headline"] = self._headline(d)
        return d

    def _decide_ipo(self, i):
        chief = self.agents["chief"]
        conv, agree, vs = chief.tally(i["id"])
        sc = self.agents["ipo"].scores[i["id"]]
        lp = self.agents["listing"].plans.get(i["id"], {})
        if sc["status"] == "closed":
            action = "LISTING PLAN"
        elif sc["status"] == "upcoming" and not i.get("subscription"):
            action = "WATCH" if conv > 0 else "SKIP"
        elif conv >= 0.3:
            action = "APPLY"
        elif conv >= 0.1:
            action = "APPLY (small)"
        else:
            action = "SKIP"
        horizon = lp.get("horizon") or chief.horizon(vs, "listing-day")
        pros = [v.reason for v in sorted(vs, key=lambda v: -v.stance * v.weight) if v.stance > 0.1][:3]
        cons = [v.reason for v in sorted(vs, key=lambda v: v.stance * v.weight) if v.stance < -0.1][:3]
        d = {"kind": "ipo", "target": i["id"], "name": i["name"], "type": i.get("type"), "status": sc["status"], "action": action,
             "conviction": conv, "agreement": agree, "confidence": round(min(1.0, abs(conv) * 1.4) * (0.5 + agree / 2) * 100),
             "horizon": horizon, "horizon_text": HORIZON_TEXT[horizon], "exit_plan": lp.get("exit_plan"), "lots": lp.get("lots"),
             "score": sc["score"], "est_gain_pct": sc["est_gain_pct"], "est_listing": sc["est_listing"], "gmp": i.get("gmp"),
             "price_band": [i.get("priceLow"), i.get("priceHigh")], "min_investment": sc["min_investment"],
             "est_profit_per_lot": sc["est_profit_per_min_application"], "allotment_chance_pct": sc["allotment_chance_pct"],
             "dates": {"open": i.get("openDate"), "close": i.get("closeDate"), "allotment": i.get("allotmentDate"),
                       "listing": i.get("listingDate")},
             "pros": pros, "cons": cons, "votes": self._votes_out(vs), "notes": []}
        d["headline"] = self._headline(d)
        return d

    def _review_date(self, horizon):
        days = {"intraday": 0, "swing": 7, "positional": 21, "long-term": 30, "listing-day": 0}[horizon]
        return (date.fromisoformat(self.ctx.today) + timedelta(days=days)).isoformat()

    def _headline(self, d):
        if d["kind"] == "ipo":
            g = f"est. {d['est_gain_pct']:+.1f}%" if d["est_gain_pct"] is not None else "GMP nahi"
            return f"{d['name']}: {g} · {d['horizon_text']}"
        p = d.get("plan")
        tail = f" · entry {p['entry']} / stop {p['stop']} / target {p['target']}" if p and d["action"] in ("BUY", "WATCH") else ""
        return f"{d['target']}: {d['horizon_text']}{tail}"

    # ------------------------------------------------------------------ summary
    def _summary(self, decisions):
        ctx, m = self.ctx, self.ctx.market
        stocks = [d for d in decisions if d["kind"] == "stock"]
        ipos = [d for d in decisions if d["kind"] == "ipo"]
        buys = sorted([d for d in stocks if d["action"] == "BUY"], key=lambda d: -d["conviction"])
        watch = sorted([d for d in stocks if d["action"] == "WATCH"], key=lambda d: -d["conviction"])
        avoid = [d for d in stocks if d["action"] == "AVOID"]
        apply_ = sorted([d for d in ipos if d["action"].startswith("APPLY")], key=lambda d: -d["conviction"])
        stance = {"RISK-ON": "Aggressive-ish: trend ke saath long, normal size",
                  "RISK-OFF": "Defensive: zyada cash, naye long kam, IPO sirf strong",
                  }.get(m.get("verdict"), "Selective: sirf best setups, aadha-normal size")
        stock_alloc = sum(d.get("alloc_pct") or 0 for d in buys)
        ipo_alloc = sum(d.get("alloc_pct") or 0 for d in apply_)
        cash_floor = {"RISK-ON": 20, "RISK-OFF": 60}.get(m.get("verdict"), 40)
        total = stock_alloc + ipo_alloc
        if total > 100 - cash_floor and total > 0:
            f = (100 - cash_floor) / total
            stock_alloc, ipo_alloc = stock_alloc * f, ipo_alloc * f
        alloc = {"stocks_pct": round(stock_alloc, 1), "ipo_pct": round(ipo_alloc, 1), "cash_pct": round(100 - stock_alloc - ipo_alloc, 1),
                 "cash_floor_pct": cash_floor}

        lines = [f"Market {m.get('verdict')} ({ctx.bench_sym} {m.get('trend')}) → {stance}."]
        if apply_:
            lines.append("IPO: " + "; ".join(f"{d['action']} {d['name']} ({d['horizon_text'].split(':')[0]})" for d in apply_[:3]) + ".")
        else:
            lines.append("IPO: abhi koi strong APPLY nahi.")
        if buys:
            lines.append("Shares (paper): " + "; ".join(f"BUY {d['target']} – {d['horizon_text']}" for d in buys[:3]) + ".")
        if watch:
            lines.append("Watchlist (trigger ka wait): " + ", ".join(f"{d['target']}" + (f" > {d['plan']['entry']}" if d.get('plan') else "")
                                                                  for d in watch[:4]) + ".")
        if avoid:
            lines.append("Door raho: " + ", ".join(d["target"] for d in avoid[:4]) + ".")
        lines.append(f"Paisa: stocks ~{alloc['stocks_pct']}% · IPO ~{alloc['ipo_pct']}% · cash ~{alloc['cash_pct']}% (cash kam se kam {cash_floor}%).")
        unchecked = self.agents["research"].unchecked
        if unchecked:
            lines.append(f"News/fundamentals {len(unchecked)} targets pe check nahi hue — /trader-agents se research karwa ke dobara chalao.")
        if ctx.demo or ctx.ipo_demo:
            lines.append("⚠ DEMO data — ye calls sirf practice ke liye hain.")

        reviews = []
        for d in decisions:
            if d["kind"] == "ipo" and d["action"] != "SKIP":
                for k, lab in (("close", "IPO close (last din apply)"), ("allotment", "allotment check"), ("listing", "listing — exit plan lagao")):
                    if d["dates"].get(k) and d["dates"][k] >= ctx.today:
                        reviews.append({"date": d["dates"][k], "target": d["name"], "what": lab})
            elif d.get("review_on"):
                reviews.append({"date": d["review_on"], "target": d["target"], "what": f"{d['action']} review ({d['horizon_text'].split(':')[0]})"})
        reviews.sort(key=lambda r: r["date"])
        alerts = [d["alert"] for d in decisions if d.get("alert")]
        return {"stance": stance, "lines": lines, "allocation": alloc, "reviews": reviews[:12], "alerts": alerts[:8],
                "counts": {"buy": len(buys), "watch": len(watch), "avoid": len(avoid), "ipo_apply": len(apply_)}}

    def _result(self, decisions, summary):
        names = list(self.agents)
        talk = {n: {"sent": 0, "received": 0} for n in names}
        for msg in self.bus.log:
            talk[msg.sender]["sent"] += 1
            if msg.to in talk:
                talk[msg.to]["received"] += 1
        pairs = {}
        for msg in self.bus.log:
            if msg.to in talk and msg.to != msg.sender:
                k = "|".join(sorted((msg.sender, msg.to)))
                pairs[k] = pairs.get(k, 0) + 1
        edges = mesh(names)
        for e in edges:
            e["messages"] = pairs.get("|".join(sorted((e["from"], e["to"]))), 0)
        order = {"stock": {a: i for i, a in enumerate(STOCK_ACTIONS)}, "ipo": {a: i for i, a in enumerate(IPO_ACTIONS)}}
        decisions.sort(key=lambda d: (d["kind"] != "ipo", order[d["kind"]].get(d["action"], 9), -d["conviction"]))
        return {
            "generatedAt": datetime.now(timezone(timedelta(hours=5, minutes=30))).isoformat(timespec="minutes"),
            "today": self.ctx.today,
            "demo": self.ctx.demo,
            "ipo_demo": self.ctx.ipo_demo,
            "market": {k: v for k, v in self.ctx.market.items() if k != "breadth"},
            "summary": summary,
            "decisions": decisions,
            "agents": [dict(self.agents[n].info(), **talk[n]) for n in names],
            "relations": edges,
            "relation_types": RELATION_TYPES,
            "messages": self.bus.dump(),
            "errors": self.ctx.errors,
        }


# --------------------------------------------------------------------------- entry points

def run(cfg: dict, get_series, symbols=None, today: str | None = None, ipo_path=None, notes_path=None, use_sectors=True,
        use_quant=True, learn: bool = True, record: bool = True) -> dict:
    today = today or date.today().isoformat()
    ctx = Context(cfg, get_series, today, symbols, ipo_path, notes_path, use_sectors, use_quant)
    hist = _load_history() if learn else []
    trust, card = None, None
    if hist:
        prices = {}
        for t in {h["target"] for h in hist if h.get("kind") == "stock"}:
            s = ctx.series(t)
            if s is not None:
                prices[t] = s.closes[-1]
        card = scorecard(hist, prices, today)
        trust = {a: v["trust"] for a, v in card["agents"].items()}
    council = Council(ctx, trust)
    res = council.run()
    res["scorecard"] = card
    if record and learn and not ctx.demo:
        stamp = [{"date": today, "kind": d["kind"], "target": d["target"], "action": d["action"], "price": d.get("price"),
                  "conviction": d["conviction"], "stances": {v["agent"]: v["stance"] for v in d["votes"]}}
                 for d in res["decisions"] if d["kind"] == "stock"]
        hist = [h for h in hist if h["date"] != today] + stamp
        _save_history(hist)
    return res


PRIVATE_KEYS = {"qty", "max_loss", "capital_used_pct"}


def _strip_private(o):
    """Drop private keys at any depth (decisions, plans and message payloads alike)."""
    if isinstance(o, dict):
        return {k: _strip_private(v) for k, v in o.items() if k not in PRIVATE_KEYS}
    if isinstance(o, list):
        return [_strip_private(v) for v in o]
    return o


def sanitize(res: dict) -> dict:
    """Public copy for the website: no quantities or rupee risk derived from the private capital."""
    out = _strip_private(json.loads(json.dumps(res, ensure_ascii=False, default=str)))
    for d in out["decisions"]:
        d["notes"] = [n for n in d.get("notes", []) if "×" not in n]
    return out


def write(res: dict, path: Path | None = None) -> Path:
    p = Path(path or OUT)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(sanitize(res), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return p


def to_text(res: dict, cfg: dict | None = None, verbose: bool = False) -> str:
    cur = config.currency_symbol(cfg) if cfg else "₹"
    L = ["👔 CHIEF ADVISOR — agents ki baithak " + res["today"] + ("   ⚠ DEMO" if res["demo"] or res["ipo_demo"] else ""), ""]
    L += ["  " + ln for ln in res["summary"]["lines"]]
    ipos = [d for d in res["decisions"] if d["kind"] == "ipo"]
    stocks = [d for d in res["decisions"] if d["kind"] == "stock"]
    if ipos:
        L += ["", "🆕 IPOs"]
        for d in ipos:
            g = "—" if d["est_gain_pct"] is None else f"{d['est_gain_pct']:+.1f}%"
            L.append(f"  {d['action']:<14} {d['name'][:34]:<34} est {g:>7} · conv {d['conviction']:+.2f} · {d['horizon_text']}")
            if d.get("exit_plan"):
                L.append(f"  {'':<14} ↳ {d['exit_plan']}")
            if d.get("lots") and d["action"].startswith("APPLY"):
                L.append(f"  {'':<14} ↳ Lots: {d['lots']}")
            if d.get("vetoed"):
                L.append(f"  {'':<14} ↳ 🛡 {d['vetoed']}")
    if stocks:
        L += ["", "📈 Shares"]
        for d in stocks:
            p = d.get("plan")
            lvl = f" · {p['entry']}/{p['stop']}/{p['target']} (R:R {p['rr']}, odds {p['p_target'] * 100:.0f}%)" if p and d["action"] in ("BUY", "WATCH") else ""
            qty = f" · qty {d['qty']}" if d.get("qty") else ""
            L.append(f"  {d['action']:<6} {d['target']:<11} conv {d['conviction']:+.2f} · {d['horizon_text']}{lvl}{qty}")
            if d.get("vetoed"):
                L.append(f"  {'':<6} ↳ 🛡 {d['vetoed']}")
            if verbose:
                for v in d["votes"]:
                    L.append(f"  {'':<6}   {v['agent']:<10} {v['stance']:+.2f} {v['reason']}")
    if res["summary"]["reviews"]:
        L += ["", "📅 Review calendar"] + [f"  {r['date']}  {r['target']}: {r['what']}" for r in res["summary"]["reviews"]]
    if res["summary"]["alerts"]:
        L += ["", "🔔 Suggested alerts"] + [f"  {a}" for a in res["summary"]["alerts"]]
    sc = res.get("scorecard")
    if sc and sc["agents"]:
        L += ["", f"🎯 Agent scorecard ({sc['checked_calls']} purani calls check)"] + [
            f"  {a:<10} hit {v['hit_rate']}% ({v['samples']}) → trust ×{v['trust']}" for a, v in sorted(sc["agents"].items(), key=lambda kv: -kv[1]["hit_rate"])]
    L += ["", f"{len(res['agents'])} agents · {len(res['relations'])} connections · {len(res['messages'])} messages · "
               f"`agents explain TARGET` se poori bahas dekho", "Not financial advice — paper trade first."]
    if res["errors"]:
        L.append(f"⚠ {len(res['errors'])} data errors: " + "; ".join(res["errors"][:3]))
    return "\n".join(L)


def explain(res: dict, target: str) -> str:
    t = target.strip()
    ids = {d["target"].lower(): d["target"] for d in res["decisions"]}
    ids.update({d["name"].lower(): d["target"] for d in res["decisions"]})
    key = ids.get(t.lower()) or next((v for k, v in ids.items() if t.lower() in k), None)
    if not key:
        return f"'{target}' ke baare me koi decision nahi. Options: " + ", ".join(d["name"] for d in res["decisions"])
    d = next(x for x in res["decisions"] if x["target"] == key)
    em = {a["name"]: a["emoji"] for a in res["agents"]}
    L = [f"{d['name']} → {d['action']} · conviction {d['conviction']:+.2f} · agreement {d['agreement'] * 100:.0f}% · {d['horizon_text']}", ""]
    for m in res["messages"]:
        if m["target"] == key:
            arrow = "→ " + (m["to"] if m["to"] != "*" else "sab")
            L.append(f"  R{m['round']} {em.get(m['sender'], '')} {m['sender']:<9} {arrow:<12} [{m['kind']}] {m['text']}")
    return "\n".join(L)


def graph_text(res: dict) -> str:
    L = [f"{len(res['agents'])} agents — har agent baaki sab se seedha juda hai (full mesh: {len(res['relations'])} links)", ""]
    for a in res["agents"]:
        L.append(f"{a['emoji']} {a['name']:<10} {a['title']:<20} weight {a['weight']:<5} sent {a['sent']:<3} recv {a['received']:<3} — {a['role']}")
    L += ["", "Typed relations (baaki sab 'peer'):"]
    for e in res["relations"]:
        if e["type"] != "peer":
            L.append(f"  {e['from']:>10} ─{e['type']:─<10}→ {e['to']:<10} {e['note']} ({e['messages']} msgs)")
    return "\n".join(L)
