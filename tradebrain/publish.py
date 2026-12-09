"""Build docs/data/market.json for the website's market dashboard."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import searchtrends, trends
from .config import ROOT

OUT = ROOT / "docs" / "data" / "market.json"
INDEX_NAMES = {"NIFTY", "NIFTY50", "BANKNIFTY", "SENSEX", "FINNIFTY", "INDIAVIX"}


def _r(x, d=2):
    return None if x is None else round(x, d)


def snapshot(cfg: dict, get_series, sectors: bool = True) -> dict:
    mkt = cfg["market"].upper()
    bench_sym = cfg.get("benchmark") or trends.BENCHMARK.get(mkt, "^NSEI")
    bench = get_series(bench_sym, "1d")
    st = trends.trend_state(bench)
    demo = bench.is_demo
    stocks, errors = [], []
    for sym in cfg.get("watchlist") or []:
        if sym.upper() in INDEX_NAMES:
            continue
        try:
            stocks.append(get_series(sym, "1d"))
        except Exception as exc:
            errors.append(f"{sym}: {exc}")
    br = trends.breadth(stocks)
    rg = trends.market_regime(st, br if br.get("count") else None)

    sector_rows = []
    if sectors:
        sec_map = cfg.get("sectors") or (trends.SECTORS_IN if mkt == "IN" else trends.SECTORS_US)
        for name, sym in sec_map.items():
            try:
                s = get_series(sym, "1d")
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                continue
            rs, ts = trends.relative_strength(s, bench), trends.trend_state(s)
            if "error" in rs or "error" in ts:
                continue
            sector_rows.append({"sector": name, "symbol": sym, "rs_ratio": rs["rs_ratio"], "rs_momentum": rs["rs_momentum"],
                                "quadrant": rs["quadrant"], "tail": rs["tail"], "trend": ts["trend"], "ret_1m": _r(ts["ret_1m"])})

    ranked = []
    for s in stocks:
        ts = trends.trend_state(s)
        if "error" in ts:
            continue
        rs = trends.relative_strength(s, bench)
        ts["quadrant"] = rs.get("quadrant")
        ranked.append(ts)
    ranked = trends.rank_momentum(ranked)
    leaders = [{"symbol": t["symbol"], "last": _r(t["last"]), "trend": t["trend"], "ret_1m": _r(t["ret_1m"]), "ret_3m": _r(t["ret_3m"]),
                "from_52w_high": _r(t["from_52w_high_pct"]), "quadrant": t.get("quadrant"), "momentum": t["momentum_score"]} for t in ranked]

    buzz = []
    for s in stocks:
        va = searchtrends.volume_attention(s)
        if "error" not in va:
            buzz.append({k: va[k] for k in ("symbol", "rvol", "rvol_5", "change_pct", "attention")})
    buzz.sort(key=lambda r: -r["rvol"])

    keep = ("last", "trend", "score", "regime", "adx", "ret_1w", "ret_1m", "ret_3m", "ret_6m", "from_52w_high_pct", "volatility_rank")
    return {
        "generatedAt": datetime.now(timezone(timedelta(hours=5, minutes=30))).isoformat(timespec="minutes"),
        "demo": demo,
        "benchmark": {"symbol": bench_sym, **{k: (_r(st[k]) if isinstance(st[k], float) else st[k]) for k in keep}},
        "breadth": br,
        "regime": rg,
        "sectors": sector_rows,
        "leaders": leaders,
        "buzz": buzz[:10],
        "errors": errors,
    }


def write(snap: dict, path: Path | None = None) -> Path:
    p = Path(path or OUT)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(snap, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return p
