"""Option chain analysis: PCR, max pain, OI walls, OI build-up, ATM straddle expected move, IV skew.

Sources: NSE website JSON (needs browser-like cookies; NSE changes it often), Upstox API,
a CSV you export, or synthetic demo data.
"""

from __future__ import annotations

import csv
import http.cookiejar
import json
import math
import os
import urllib.parse
import urllib.request
from datetime import date, datetime

from . import options
from .data import DataError

INDICES = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"}


def _leg(oi=0.0, chg_oi=0.0, ltp=0.0, chg=0.0, iv=None, volume=0.0) -> dict:
    return {"oi": float(oi or 0), "chg_oi": float(chg_oi or 0), "ltp": float(ltp or 0), "chg": float(chg or 0),
            "iv": None if iv in (None, "", 0, "-") else float(iv), "volume": float(volume or 0)}


# ---------------- sources ----------------

def parse_nse(payload: dict, expiry: str | None = None) -> dict:
    rec = payload.get("records") or {}
    expiries = rec.get("expiryDates") or []
    want = expiry or (expiries[0] if expiries else None)
    if want and "-" in want and want[4] == "-":  # 2026-12-29 → 29-Dec-2026
        want = datetime.strptime(want, "%Y-%m-%d").strftime("%d-%b-%Y")
    rows = []
    for d in rec.get("data") or []:
        if want and d.get("expiryDate") != want:
            continue
        ce, pe = d.get("CE") or {}, d.get("PE") or {}
        rows.append({"strike": float(d["strikePrice"]),
                     "ce": _leg(ce.get("openInterest"), ce.get("changeinOpenInterest"), ce.get("lastPrice"), ce.get("change"),
                                ce.get("impliedVolatility"), ce.get("totalTradedVolume")),
                     "pe": _leg(pe.get("openInterest"), pe.get("changeinOpenInterest"), pe.get("lastPrice"), pe.get("change"),
                                pe.get("impliedVolatility"), pe.get("totalTradedVolume"))})
    if not rows:
        raise DataError("NSE chain में rows नहीं मिलीं (expiry check करें)")
    exp_iso = datetime.strptime(want, "%d-%b-%Y").date().isoformat() if want else None
    return {"spot": float(rec.get("underlyingValue") or 0), "expiry": exp_iso, "expiries": expiries,
            "rows": sorted(rows, key=lambda r: r["strike"]), "source": "nse"}


def fetch_nse(symbol: str, expiry: str | None = None, timeout: int = 15) -> dict:
    sym = symbol.upper()
    kind = "indices" if sym in INDICES else "equities"
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"),
                         ("Accept", "application/json, text/plain, */*"), ("Accept-Language", "en-US,en;q=0.9"),
                         ("Referer", "https://www.nseindia.com/option-chain")]
    try:
        opener.open("https://www.nseindia.com/option-chain", timeout=timeout).read()  # sets cookies
        url = f"https://www.nseindia.com/api/option-chain-{kind}?symbol={urllib.parse.quote(sym)}"
        payload = json.loads(opener.open(url, timeout=timeout).read())
    except Exception as exc:
        raise DataError(f"NSE option chain fetch failed ({exc}). NSE अक्सर bots block करता है — --source upstox या --csv आज़माएँ") from exc
    chain = parse_nse(payload, expiry)
    chain["underlying"] = sym
    return chain


def parse_upstox(payload: dict) -> dict:
    data = payload.get("data") or []
    if not data:
        raise DataError("Upstox chain खाली है (expiry check करें)")
    rows = []
    for d in data:
        legs = {}
        for side, key in (("ce", "call_options"), ("pe", "put_options")):
            o = d.get(key) or {}
            md, g = o.get("market_data") or {}, o.get("option_greeks") or {}
            oi, prev = md.get("oi") or 0, md.get("prev_oi") or 0
            legs[side] = _leg(oi, oi - prev, md.get("ltp"), (md.get("ltp") or 0) - (md.get("close_price") or 0), g.get("iv"), md.get("volume"))
        rows.append({"strike": float(d["strike_price"]), **legs})
    return {"spot": float(data[0].get("underlying_spot_price") or 0), "expiry": data[0].get("expiry"),
            "rows": sorted(rows, key=lambda r: r["strike"]), "source": "upstox"}


def fetch_upstox(symbol: str, expiry: str | None = None) -> dict:
    from . import broker

    key = broker.upstox_resolve(symbol)
    headers = broker.upstox_headers()
    q = urllib.parse.quote(key, safe="")
    if not expiry:
        contracts = broker._get(f"{broker.UPSTOX_BASE}/v2/option/contract?instrument_key={q}", headers)
        today = date.today().isoformat()
        exps = sorted({c["expiry"] for c in contracts.get("data") or [] if c.get("expiry", "") >= today})
        if not exps:
            raise DataError("Upstox: कोई upcoming expiry नहीं मिली")
        expiry = exps[0]
    payload = broker._get(f"{broker.UPSTOX_BASE}/v2/option/chain?instrument_key={q}&expiry_date={expiry}", headers)
    chain = parse_upstox(payload)
    chain["underlying"] = symbol.upper()
    return chain


def load_csv(path: str, spot: float | None = None) -> dict:
    """CSV columns: strike, ce_oi, ce_chg_oi, ce_ltp, ce_chg, ce_iv, ce_volume, pe_oi, … (missing ones = 0)."""
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            r = {k.strip().lower(): (v or "").strip() for k, v in r.items()}
            g = lambda k: r.get(k) or 0
            rows.append({"strike": float(r["strike"]),
                         "ce": _leg(g("ce_oi"), g("ce_chg_oi"), g("ce_ltp"), g("ce_chg"), r.get("ce_iv") or None, g("ce_volume")),
                         "pe": _leg(g("pe_oi"), g("pe_chg_oi"), g("pe_ltp"), g("pe_chg"), r.get("pe_iv") or None, g("pe_volume"))})
    if not rows:
        raise DataError("CSV खाली है")
    rows.sort(key=lambda r: r["strike"])
    if spot is None:  # put-call parity proxy: strike where CE ≈ PE premium
        spot = min(rows, key=lambda r: abs(r["ce"]["ltp"] - r["pe"]["ltp"]))["strike"]
    return {"spot": spot, "expiry": None, "rows": rows, "source": "csv"}


def demo_chain(symbol: str = "NIFTY", spot: float = 24000.0, days: float = 7, step: float | None = None, seed: int = 3) -> dict:
    import random

    rng = random.Random(f"{symbol}{seed}")
    step = step or (50 if spot < 30000 else 100)
    atm = round(spot / step) * step
    rows = []
    for i in range(-20, 21):
        k = atm + i * step
        dist = (k - spot) / spot
        iv = 13 + 40 * dist * dist * 100 / 10 - 6 * dist  # smile + put skew
        ce = options.bs(spot, k, days, iv, "call")["price"]
        pe = options.bs(spot, k, days, iv, "put")["price"]
        ce_oi = 1e5 * math.exp(-((dist - 0.012) / 0.02) ** 2) * rng.uniform(0.6, 1.4) + 5e3
        pe_oi = 1e5 * math.exp(-((dist + 0.012) / 0.02) ** 2) * rng.uniform(0.6, 1.4) + 5e3
        if i % 4 == 0:  # round-number walls
            ce_oi *= 1.6 if k > spot else 1
            pe_oi *= 1.6 if k < spot else 1
        rows.append({"strike": float(k),
                     "ce": _leg(round(ce_oi), round(ce_oi * rng.uniform(-0.2, 0.35)), round(ce, 2), round(rng.uniform(-0.3, 0.3) * ce, 2), round(iv, 2), round(ce_oi * 3)),
                     "pe": _leg(round(pe_oi), round(pe_oi * rng.uniform(-0.2, 0.35)), round(pe, 2), round(rng.uniform(-0.3, 0.3) * pe, 2), round(iv, 2), round(pe_oi * 3))})
    return {"underlying": symbol.upper(), "spot": spot, "expiry": None, "rows": rows, "source": "demo"}


def get_chain(symbol: str, source: str = "nse", expiry: str | None = None, spot: float | None = None) -> dict:
    if source == "demo":
        return demo_chain(symbol, spot or 24000.0)
    if source.startswith("csv:"):
        ch = load_csv(source[4:], spot)
        ch["underlying"] = symbol.upper()
        return ch
    if source == "upstox":
        return fetch_upstox(symbol, expiry)
    return fetch_nse(symbol, expiry)


# ---------------- analysis ----------------

def buildup(price_chg: float, oi_chg: float) -> str:
    """Classic OI interpretation from price change + OI change (works for futures and options)."""
    if oi_chg > 0 and price_chg > 0:
        return "Long buildup"
    if oi_chg > 0 and price_chg < 0:
        return "Short buildup"
    if oi_chg < 0 and price_chg > 0:
        return "Short covering"
    if oi_chg < 0 and price_chg < 0:
        return "Long unwinding"
    return "—"


def max_pain(rows: list[dict]) -> float:
    best, best_k = math.inf, rows[0]["strike"]
    for cand in rows:
        k = cand["strike"]
        pain = sum(r["ce"]["oi"] * max(0.0, k - r["strike"]) + r["pe"]["oi"] * max(0.0, r["strike"] - k) for r in rows)
        if pain < best:
            best, best_k = pain, k
    return best_k


def analyze(chain: dict, window: int = 6) -> dict:
    rows, spot = chain["rows"], chain["spot"]
    ce_oi = sum(r["ce"]["oi"] for r in rows)
    pe_oi = sum(r["pe"]["oi"] for r in rows)
    ce_chg = sum(r["ce"]["chg_oi"] for r in rows)
    pe_chg = sum(r["pe"]["chg_oi"] for r in rows)
    pcr = pe_oi / ce_oi if ce_oi else None
    pcr_chg = pe_chg / ce_chg if ce_chg > 0 else None
    atm = min(rows, key=lambda r: abs(r["strike"] - spot))
    above = [r for r in rows if r["strike"] >= spot] or rows
    below = [r for r in rows if r["strike"] <= spot] or rows
    resistance = max(above, key=lambda r: r["ce"]["oi"])["strike"]
    support = max(below, key=lambda r: r["pe"]["oi"])["strike"]
    straddle = atm["ce"]["ltp"] + atm["pe"]["ltp"]
    ivs = [x for x in (atm["ce"]["iv"], atm["pe"]["iv"]) if x]
    atm_iv = sum(ivs) / len(ivs) if ivs else None

    def iv_near(target, side):
        r = min(rows, key=lambda r: abs(r["strike"] - target))
        return r[side]["iv"]

    put_iv, call_iv = iv_near(spot * 0.97, "pe"), iv_near(spot * 1.03, "ce")
    skew = (put_iv - call_iv) if put_iv and call_iv else None

    i = rows.index(atm)
    near = rows[max(0, i - window) : i + window + 1]
    table = [{"strike": r["strike"], "ce_oi": r["ce"]["oi"], "ce_chg_oi": r["ce"]["chg_oi"], "ce_ltp": r["ce"]["ltp"],
              "ce_buildup": buildup(r["ce"]["chg"], r["ce"]["chg_oi"]), "pe_oi": r["pe"]["oi"], "pe_chg_oi": r["pe"]["chg_oi"],
              "pe_ltp": r["pe"]["ltp"], "pe_buildup": buildup(r["pe"]["chg"], r["pe"]["chg_oi"]), "atm": r is atm} for r in near]
    top_ce_add = sorted(rows, key=lambda r: -r["ce"]["chg_oi"])[:3]
    top_pe_add = sorted(rows, key=lambda r: -r["pe"]["chg_oi"])[:3]

    reads, score = [], 0
    if pcr is not None:
        if pcr >= 1.5:
            reads.append(f"PCR {pcr:.2f} बहुत ऊँचा — over-bullish positioning (contrarian: ऊपर limited)")
        elif pcr >= 1.0:
            score += 1
            reads.append(f"PCR {pcr:.2f} — put writing ज़्यादा, नीचे support (bullish tilt)")
        elif pcr <= 0.7:
            score -= 1
            reads.append(f"PCR {pcr:.2f} — call writing ज़्यादा, ऊपर resistance (bearish tilt)")
        else:
            reads.append(f"PCR {pcr:.2f} — neutral")
    if pe_chg > ce_chg * 1.2:
        score += 1
        reads.append("आज puts में ज़्यादा OI जुड़ा (writers support दे रहे)")
    elif ce_chg > pe_chg * 1.2:
        score -= 1
        reads.append("आज calls में ज़्यादा OI जुड़ा (writers ऊपर cap कर रहे)")
    mp = max_pain(rows)
    reads.append(f"Max pain {mp:,.0f} ({(mp / spot - 1) * 100:+.1f}% from spot) — expiry के पास price इसकी तरफ़ खिंच सकता है")
    if skew is not None and skew > 2:
        reads.append(f"Put skew {skew:+.1f} IV pts — downside hedging demand")
    bias = "Bullish" if score >= 1 else "Bearish" if score <= -1 else "Neutral"
    return {
        "underlying": chain.get("underlying"), "spot": spot, "expiry": chain.get("expiry"), "source": chain.get("source"),
        "pcr_oi": None if pcr is None else round(pcr, 2), "pcr_chg_oi": None if pcr_chg is None else round(pcr_chg, 2),
        "total_ce_oi": ce_oi, "total_pe_oi": pe_oi, "max_pain": mp, "resistance": resistance, "support": support,
        "atm_strike": atm["strike"], "atm_straddle": round(straddle, 2),
        "expected_range": [round(spot - straddle, 2), round(spot + straddle, 2)],
        "atm_iv": None if atm_iv is None else round(atm_iv, 2), "iv_skew": None if skew is None else round(skew, 2),
        "top_call_oi_adds": [r["strike"] for r in top_ce_add], "top_put_oi_adds": [r["strike"] for r in top_pe_add],
        "bias": bias, "reads": reads, "table": table, "demo": chain.get("source") == "demo",
    }
