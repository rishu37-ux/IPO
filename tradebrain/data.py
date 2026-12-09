"""Market data: Yahoo Finance chart API, CSV files, or deterministic demo data.

No third-party packages. Demo data is synthetic and always labelled as such.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

INDEX_ALIASES = {
    "NIFTY": "^NSEI",
    "NIFTY50": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "FINNIFTY": "NIFTY_FIN_SERVICE.NS",
    "SENSEX": "^BSESN",
    "INDIAVIX": "^INDIAVIX",
    "SPX": "^GSPC",
    "SP500": "^GSPC",
    "NASDAQ": "^IXIC",
    "DOW": "^DJI",
}

# NSE symbols that changed after a corporate action: old → new. The old ticker no longer
# trades (Yahoo answers 404), so live sources fetch the new one and say so on stderr.
RENAMED_SYMBOLS = {
    "TATAMOTORS": "TMPV",  # Tata Motors demerger: passenger vehicles = TMPV (Oct 2025), commercial vehicles listed as TMCV
}
_rename_warned: set[str] = set()


def resolve_renamed(symbol: str, market: str = "IN") -> str:
    """Map a retired NSE ticker to its current one (warns once per symbol)."""
    s = symbol.strip().upper()
    new = RENAMED_SYMBOLS.get(s) if market.upper() == "IN" else None
    if not new:
        return symbol
    if s not in _rename_warned:
        _rename_warned.add(s)
        print(f"ℹ {s} अब NSE पर {new} है (symbol बदल गया) — {new} का data ले रहे हैं।", file=sys.stderr)
    return new

INTERVAL_SECONDS = {"1m": 60, "2m": 120, "5m": 300, "15m": 900, "30m": 1800, "60m": 3600, "1h": 3600, "1d": 86400, "1wk": 604800}


class DataError(RuntimeError):
    pass


@dataclass
class Candle:
    t: int  # epoch seconds (UTC)
    o: float
    h: float
    l: float
    c: float
    v: float = 0.0


@dataclass
class Series:
    symbol: str
    interval: str
    candles: list[Candle]
    source: str
    tz_offset: int = 0  # seconds east of UTC for the exchange
    meta: dict = field(default_factory=dict)

    @property
    def closes(self) -> list[float]:
        return [c.c for c in self.candles]

    @property
    def highs(self) -> list[float]:
        return [c.h for c in self.candles]

    @property
    def lows(self) -> list[float]:
        return [c.l for c in self.candles]

    @property
    def volumes(self) -> list[float]:
        return [c.v for c in self.candles]

    @property
    def last(self) -> Candle:
        return self.candles[-1]

    def day(self, candle: Candle) -> str:
        return datetime.fromtimestamp(candle.t + self.tz_offset, tz=timezone.utc).strftime("%Y-%m-%d")

    def stamp(self, candle: Candle) -> str:
        fmt = "%Y-%m-%d" if self.interval in ("1d", "1wk") else "%Y-%m-%d %H:%M"
        return datetime.fromtimestamp(candle.t + self.tz_offset, tz=timezone.utc).strftime(fmt)

    @property
    def is_demo(self) -> bool:
        return self.source == "demo"


def normalize_symbol(symbol: str, market: str = "IN") -> str:
    s = symbol.strip().upper()
    if s in INDEX_ALIASES:
        return INDEX_ALIASES[s]
    if s.startswith("^") or "." in s or "=" in s or "-" in s:
        return s
    if market.upper() == "IN":
        return s + ".NS"
    return s


def fetch_yahoo(symbol: str, interval: str = "1d", range_: str = "6mo", timeout: int = 15) -> Series:
    q = urllib.parse.urlencode({"interval": interval, "range": range_, "includePrePost": "false"})
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (tradebrain)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.load(resp)
    except Exception as exc:  # network, HTTP, JSON
        raise DataError(f"Yahoo fetch failed for {symbol}: {exc}") from exc
    return parse_yahoo(payload, symbol, interval)


def parse_yahoo(payload: dict, symbol: str, interval: str) -> Series:
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise DataError(f"Yahoo error for {symbol}: {chart['error']}")
    results = chart.get("result") or []
    if not results:
        raise DataError(f"No data for {symbol}")
    r = results[0]
    ts = r.get("timestamp") or []
    quote = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    candles = []
    for i, t in enumerate(ts):
        vals = [quote.get(k, [None] * len(ts))[i] for k in ("open", "high", "low", "close")]
        if any(v is None for v in vals):
            continue
        vol = (quote.get("volume") or [0] * len(ts))[i] or 0
        candles.append(Candle(int(t), *map(float, vals), float(vol)))
    if not candles:
        raise DataError(f"No usable candles for {symbol}")
    meta = r.get("meta") or {}
    return Series(symbol, interval, candles, "yahoo", int(meta.get("gmtoffset") or 0), meta)


def load_csv(path: str, symbol: str = "CSV", interval: str = "1d") -> Series:
    """CSV with header containing date/datetime/time, open, high, low, close[, volume]."""
    candles = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        cols = {k.lower().strip(): k for k in reader.fieldnames or []}
        tcol = next((cols[k] for k in ("datetime", "date", "time", "timestamp") if k in cols), None)
        if not tcol or not all(k in cols for k in ("open", "high", "low", "close")):
            raise DataError("CSV needs date/datetime + open, high, low, close columns")
        for row in reader:
            raw = row[tcol].strip()
            try:
                t = int(float(raw)) if raw.replace(".", "").isdigit() else int(_parse_dt(raw).timestamp())
                vals = [float(row[cols[k]]) for k in ("open", "high", "low", "close")]
            except (ValueError, TypeError):
                continue
            vol = float(row[cols["volume"]] or 0) if "volume" in cols else 0.0
            candles.append(Candle(t, *vals, vol))
    if not candles:
        raise DataError(f"No rows parsed from {path}")
    candles.sort(key=lambda c: c.t)
    return Series(symbol, interval, candles, "csv")


def _parse_dt(raw: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.fromisoformat(raw)


def demo_series(symbol: str, interval: str = "1d", bars: int = 250, start_price: float | None = None) -> Series:
    """Deterministic synthetic candles (seeded by symbol) for offline practice and tests."""
    base = random.Random(int(hashlib.sha256(symbol.encode()).hexdigest()[:12], 16))
    price = start_price or base.uniform(80, 3000)  # same price level for every interval
    daily_vol = base.uniform(0.012, 0.025)
    rng = random.Random(int(hashlib.sha256(f"{symbol}|{interval}".encode()).hexdigest()[:12], 16))
    step = INTERVAL_SECONDS.get(interval, 86400)
    bar_vol = daily_vol * math.sqrt(step / 22500) if step < 86400 else daily_vol * math.sqrt(step / 86400)
    drift = rng.uniform(-0.08, 0.1) * bar_vol
    regime = 1.0
    end = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
    start = end - timedelta(seconds=step * bars)
    candles = []
    for i in range(bars):
        if rng.random() < 0.03:
            regime = rng.choice([0.6, 1.0, 1.6])
        ret = rng.gauss(drift, bar_vol * regime)
        o = price
        c = max(0.5, o * math.exp(ret))
        wick = abs(rng.gauss(0, bar_vol * 0.6)) * o
        h = max(o, c) + wick * rng.random()
        l = max(0.1, min(o, c) - wick * rng.random())
        v = int(rng.lognormvariate(12, 0.5) * (1 + 4 * abs(ret) / max(bar_vol, 1e-9) / 3))
        candles.append(Candle(int((start + timedelta(seconds=step * i)).timestamp()), round(o, 2), round(h, 2), round(l, 2), round(c, 2), v))
        price = c
    return Series(symbol, interval, candles, "demo", 19800)


def get_series(symbol: str, interval: str = "1d", range_: str = "6mo", source: str = "auto", market: str = "IN",
               demo_bars: int | None = None) -> Series:
    """source: 'auto'/'yahoo' (live), 'kite'/'upstox' (broker API), 'demo' (synthetic), or 'csv:<path>'."""
    if source == "demo":
        # Aliases (NIFTY ↔ ^NSEI) must give the same synthetic series.
        seed_sym = INDEX_ALIASES.get(symbol.strip().upper(), symbol.strip().upper())
        s = demo_series(seed_sym, interval, bars=demo_bars) if demo_bars else demo_series(seed_sym, interval)
        s.symbol = symbol.upper()
        return s
    if source.startswith("csv:"):
        return load_csv(source[4:], symbol.upper(), interval)
    symbol = resolve_renamed(symbol, market)
    if source in ("kite", "upstox"):
        from . import broker

        return broker.series(source, symbol, interval, range_)
    return fetch_yahoo(normalize_symbol(symbol, market), interval, range_)
