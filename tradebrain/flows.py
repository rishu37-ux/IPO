"""Institutional flows (FII/DII cash market, ₹ crore) and delivery % from NSE bhavcopy.

FII/DII history lives in docs/data/flows.json (public data, also shown on the website).
Bhavcopy days are cached in .cache/bhav/ (git-ignored).
"""

from __future__ import annotations

import csv
import http.cookiejar
import io
import json
import os
import random
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from .config import ROOT
from .data import DataError

FLOWS = Path(os.environ.get("TRADEBRAIN_FLOWS", ROOT / "docs" / "data" / "flows.json"))
BHAV_DIR = Path(os.environ.get("TRADEBRAIN_CACHE", ROOT / ".cache")) / "bhav"
NSE_FIIDII = "https://www.nseindia.com/api/fiidiiTradeReact"
BHAV_URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"


def _num(x) -> float | None:
    try:
        return float(str(x).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


# ---------------- FII / DII ----------------

def load_flows(path: Path | None = None) -> list[dict]:
    p = Path(path or FLOWS)
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8")).get("fii_dii", [])


def _file_meta(path: Path | None = None) -> dict:
    p = Path(path or FLOWS)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_flows(rows: list[dict], demo: bool = False, path: Path | None = None) -> Path:
    p = Path(path or FLOWS)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted({r["date"]: r for r in rows}.values(), key=lambda r: r["date"])[-250:]
    p.write_text(json.dumps({"updatedAt": date.today().isoformat(), "demo": demo, "unit": "₹ crore", "fii_dii": rows},
                            indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def parse_fii_dii(payload: list[dict]) -> dict:
    """NSE fiidiiTradeReact → one record. Categories look like 'FII/FPI *' and 'DII **'."""
    rec: dict = {}
    for item in payload:
        cat = item.get("category", "").upper()
        key = "fii" if "FII" in cat or "FPI" in cat else "dii" if "DII" in cat else None
        if not key:
            continue
        rec["date"] = datetime.strptime(item["date"].strip(), "%d-%b-%Y").date().isoformat()
        rec[f"{key}_buy"] = _num(item.get("buyValue"))
        rec[f"{key}_sell"] = _num(item.get("sellValue"))
        rec[f"{key}_net"] = _num(item.get("netValue"))
    if "fii_net" not in rec or "dii_net" not in rec:
        raise DataError("FII/DII response में दोनों categories नहीं मिलीं")
    return rec


def _nse_opener():
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    op.addheaders = [("User-Agent", UA), ("Accept", "application/json, text/plain, */*"), ("Referer", "https://www.nseindia.com/")]
    return op


def fetch_fii_dii(timeout: int = 15) -> dict:
    op = _nse_opener()
    try:
        op.open("https://www.nseindia.com/", timeout=timeout).read()
        payload = json.loads(op.open(NSE_FIIDII, timeout=timeout).read())
    except Exception as exc:
        raise DataError(f"NSE FII/DII fetch failed: {exc}") from exc
    return parse_fii_dii(payload)


def upsert(rec: dict, path: Path | None = None) -> list[dict]:
    meta = _file_meta(path)
    rows = [] if meta.get("demo") else meta.get("fii_dii", [])  # real data replaces demo data
    rows = [r for r in rows if r["date"] != rec["date"]] + [rec]
    save_flows(rows, demo=False, path=path)
    return load_flows(path)


def demo_flows(days: int = 30, seed: int = 11) -> list[dict]:
    rng = random.Random(seed)
    out, d, trend = [], date(2026, 12, 8), 0.0
    while len(out) < days:
        if d.weekday() < 5:
            trend = 0.7 * trend + rng.gauss(0, 900)
            fii = round(trend + rng.gauss(0, 1500), 2)
            dii = round(-0.8 * fii + rng.gauss(600, 900), 2)
            out.append({"date": d.isoformat(), "fii_net": fii, "dii_net": dii})
        d -= timedelta(days=1)
    return sorted(out, key=lambda r: r["date"])


def analyze_flows(rows: list[dict]) -> dict:
    rows = sorted(rows, key=lambda r: r["date"])
    if not rows:
        return {"summary": "data नहीं"}
    last = rows[-1]

    def total(key, n):
        return round(sum(r.get(key) or 0 for r in rows[-n:]), 2)

    def streak(key):
        sign = (last.get(key) or 0) > 0
        n = 0
        for r in reversed(rows):
            if ((r.get(key) or 0) > 0) == sign and (r.get(key) or 0) != 0:
                n += 1
            else:
                break
        return n, "buying" if sign else "selling"

    fs, fdir = streak("fii_net")
    ds, ddir = streak("dii_net")
    f5, f20, d5, d20 = total("fii_net", 5), total("fii_net", 20), total("dii_net", 5), total("dii_net", 20)
    if f5 > 0 and d5 > 0:
        mood = "दोनों खरीद रहे — strong support"
    elif f5 < 0 and d5 > abs(f5):
        mood = "FII बेच रहे, DII पूरा absorb कर रहे"
    elif f5 < 0 and d5 > 0:
        mood = "FII selling DII से ज़्यादा — दबाव"
    elif f5 > 0 and d5 < 0:
        mood = "FII buying, DII profit booking"
    else:
        mood = "दोनों बेच रहे — risk-off"
    summary = (f"{last['date']}: FII {last['fii_net']:+,.0f} cr · DII {last['dii_net']:+,.0f} cr | 5D FII {f5:+,.0f} / DII {d5:+,.0f} | "
               f"FII {fdir} {fs} दिन से → {mood}")
    return {"last": last, "fii_5d": f5, "fii_20d": f20, "dii_5d": d5, "dii_20d": d20, "fii_streak": [fs, fdir],
            "dii_streak": [ds, ddir], "mood": mood, "summary": summary, "days": len(rows)}


# ---------------- Delivery % (bhavcopy) ----------------

def parse_bhavcopy(text: str, series: tuple[str, ...] = ("EQ", "BE")) -> dict:
    """sec_bhavdata_full CSV → {SYMBOL: {close, prev_close, qty, deliv_qty, deliv_pct, turnover_lacs}}."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    reader.fieldnames = [f.strip().upper() for f in reader.fieldnames or []]
    out, day = {}, None
    for r in reader:
        r = {k: (v or "").strip() for k, v in r.items() if k}
        if r.get("SERIES") not in series:
            continue
        day = day or r.get("DATE1")
        out[r["SYMBOL"]] = {"close": _num(r.get("CLOSE_PRICE")), "prev_close": _num(r.get("PREV_CLOSE")),
                            "qty": _num(r.get("TTL_TRD_QNTY")), "deliv_qty": _num(r.get("DELIV_QTY")),
                            "deliv_pct": _num(r.get("DELIV_PER")), "turnover_lacs": _num(r.get("TURNOVER_LACS"))}
    if not out:
        raise DataError("bhavcopy में EQ rows नहीं मिलीं")
    iso = datetime.strptime(day, "%d-%b-%Y").date().isoformat() if day else None
    return {"date": iso, "rows": out}


def save_bhav(parsed: dict) -> Path:
    BHAV_DIR.mkdir(parents=True, exist_ok=True)
    p = BHAV_DIR / f"{parsed['date']}.json"
    p.write_text(json.dumps(parsed["rows"]), encoding="utf-8")
    return p


def fetch_bhav(d: date, timeout: int = 20) -> dict:
    req = urllib.request.Request(BHAV_URL.format(d=d), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return parse_bhavcopy(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise FileNotFoundError(d.isoformat()) from exc  # holiday/weekend or not published yet
        raise DataError(f"bhavcopy {d}: HTTP {exc.code}") from exc
    except Exception as exc:
        raise DataError(f"bhavcopy {d}: {exc}") from exc


def fetch_days(n: int = 20, end: date | None = None) -> list[str]:
    """Download the last n available trading days (skips cached days, weekends, holidays)."""
    got, d, tries = [], end or date.today(), 0
    while len(got) < n and tries < n * 2 + 10:
        tries += 1
        if d.weekday() < 5:
            if (BHAV_DIR / f"{d.isoformat()}.json").exists():
                got.append(d.isoformat())
            else:
                try:
                    save_bhav(fetch_bhav(d))
                    got.append(d.isoformat())
                except FileNotFoundError:
                    pass
        d -= timedelta(days=1)
    return got


def load_history(days: int = 20) -> list[tuple[str, dict]]:
    if not BHAV_DIR.exists():
        return []
    files = sorted(BHAV_DIR.glob("*.json"))[-days:]
    return [(f.stem, json.loads(f.read_text(encoding="utf-8"))) for f in files]


def analyze_delivery(history: list[tuple[str, dict]], symbol: str) -> dict:
    sym = symbol.upper().replace(".NS", "")
    pts = [(d, rows[sym]) for d, rows in history if sym in rows and rows[sym].get("deliv_pct") is not None]
    if len(pts) < 2:
        return {"symbol": sym, "error": "delivery history कम है (delivery fetch --days 20 चलाएँ)"}
    day, cur = pts[-1]
    prev = [p for _, p in pts[:-1]]
    avg_pct = sum(p["deliv_pct"] for p in prev) / len(prev)
    avg_dq = sum(p["deliv_qty"] or 0 for p in prev) / len(prev)
    chg = (cur["close"] / cur["prev_close"] - 1) * 100 if cur.get("prev_close") else 0.0
    pct_ratio = cur["deliv_pct"] / avg_pct if avg_pct else None
    qty_ratio = (cur["deliv_qty"] or 0) / avg_dq if avg_dq else None
    strong = (pct_ratio or 0) >= 1.3 and (qty_ratio or 0) >= 1.5
    if strong and chg > 0.5:
        read = "ACCUMULATION — ऊँची delivery के साथ तेज़ी (strong hands खरीद रहे)"
    elif strong and chg < -0.5:
        read = "DISTRIBUTION — ऊँची delivery के साथ गिरावट (असली selling)"
    elif (pct_ratio or 1) <= 0.7 and abs(chg) >= 2:
        read = "SPECULATIVE — बड़ी move पर delivery कम (intraday driven, टिकाऊ नहीं)"
    else:
        read = "NORMAL"
    return {"symbol": sym, "date": day, "close": cur["close"], "change_pct": round(chg, 2), "deliv_pct": cur["deliv_pct"],
            "avg_deliv_pct": round(avg_pct, 2), "deliv_pct_ratio": None if pct_ratio is None else round(pct_ratio, 2),
            "deliv_qty_ratio": None if qty_ratio is None else round(qty_ratio, 2), "days": len(pts), "read": read}


def top_delivery(history: list[tuple[str, dict]], symbols: list[str] | None = None, n: int = 15, min_turnover_lacs: float = 500) -> list[dict]:
    if not history:
        return []
    latest = history[-1][1]
    universe = [s.upper() for s in symbols] if symbols else [s for s, r in latest.items() if (r.get("turnover_lacs") or 0) >= min_turnover_lacs]
    rows = [analyze_delivery(history, s) for s in universe]
    rows = [r for r in rows if "error" not in r and r["deliv_qty_ratio"]]
    return sorted(rows, key=lambda r: -r["deliv_qty_ratio"])[:n]
