"""Broker market-data adapters: Zerodha Kite Connect and Upstox (read-only: candles + LTP).

Credentials are read from environment variables only:
  Kite:   KITE_API_KEY, KITE_ACCESS_TOKEN   (KITE_API_SECRET only to create a token)
  Upstox: UPSTOX_ACCESS_TOKEN               (UPSTOX_API_KEY, UPSTOX_API_SECRET, UPSTOX_REDIRECT_URI to create one)
Access tokens expire daily (both brokers); regenerate each morning. On a server the login callback
(`python -m tradebrain serve`) stores the day's token in journal/tokens.json (git-ignored, mode 600),
which is used when the environment variable is not set.
Order placement lives in execution.py (paper-first, live only behind explicit gates).
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .config import JOURNAL, ROOT
from .data import Candle, DataError, Series

CACHE = ROOT / ".cache"
IST = timezone(timedelta(hours=5, minutes=30))

KITE_BASE = "https://api.kite.trade"
KITE_INTERVALS = {"1m": "minute", "3m": "3minute", "5m": "5minute", "10m": "10minute", "15m": "15minute",
                  "30m": "30minute", "60m": "60minute", "1h": "60minute", "1d": "day"}
# Max days per historical request (Kite documents these limits per interval).
KITE_MAX_DAYS = {"minute": 60, "3minute": 100, "5minute": 100, "10minute": 100, "15minute": 200, "30minute": 200,
                 "60minute": 400, "day": 2000}
KITE_INDEX = {"NIFTY": ("NSE", "NIFTY 50"), "NIFTY50": ("NSE", "NIFTY 50"), "BANKNIFTY": ("NSE", "NIFTY BANK"),
              "FINNIFTY": ("NSE", "NIFTY FIN SERVICE"), "INDIAVIX": ("NSE", "INDIA VIX"), "SENSEX": ("BSE", "SENSEX")}

UPSTOX_BASE = "https://api.upstox.com"
UPSTOX_INSTRUMENTS = "https://assets.upstox.com/market-quote/instruments/exchange/{exchange}.json.gz"
UPSTOX_UNITS = {"1m": ("minutes", 1), "3m": ("minutes", 3), "5m": ("minutes", 5), "10m": ("minutes", 10), "15m": ("minutes", 15),
                "30m": ("minutes", 30), "60m": ("hours", 1), "1h": ("hours", 1), "1d": ("days", 1), "1wk": ("weeks", 1)}
UPSTOX_INDEX = {"NIFTY": "NSE_INDEX|Nifty 50", "NIFTY50": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank",
                "FINNIFTY": "NSE_INDEX|Nifty Fin Service", "INDIAVIX": "NSE_INDEX|India VIX", "SENSEX": "BSE_INDEX|SENSEX"}

RANGE_DAYS = {"1d": 1, "5d": 7, "1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "2y": 731, "5y": 1827}


# ---------------- helpers ----------------

def range_days(range_: str) -> int:
    if range_ in RANGE_DAYS:
        return RANGE_DAYS[range_]
    m = re.fullmatch(r"(\d+)(d|mo|y)", range_ or "")
    if not m:
        return 183
    n, unit = int(m.group(1)), m.group(2)
    return n * {"d": 1, "mo": 31, "y": 366}[unit]


def parse_ts(raw: str) -> int:
    """'2026-12-04T09:15:00+0530' or '+05:30' → epoch seconds."""
    raw = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", raw.strip())
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return int(dt.timestamp())


def candles_from_rows(rows) -> list[Candle]:
    out = {}
    for r in rows:
        t = parse_ts(r[0])
        out[t] = Candle(t, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5] or 0))
    return [out[t] for t in sorted(out)]


def date_chunks(start: datetime, end: datetime, max_days: int):
    cur = start
    while cur < end:
        nxt = min(end, cur + timedelta(days=max_days))
        yield cur, nxt
        cur = nxt + timedelta(seconds=1)


def _get(url: str, headers: dict, timeout: int = 20, raw: bool = False):
    req = urllib.request.Request(url, headers={"User-Agent": "tradebrain", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode("utf-8", "replace")
        raise DataError(f"HTTP {exc.code} from {urllib.parse.urlparse(url).netloc}: {detail}") from exc
    except Exception as exc:
        raise DataError(f"request failed ({urllib.parse.urlparse(url).netloc}): {exc}") from exc
    return body if raw else json.loads(body)


def _post(url: str, form: dict, headers: dict | None = None, timeout: int = 20):
    body = urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "tradebrain", "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise DataError(f"HTTP {exc.code}: {exc.read()[:300].decode('utf-8', 'replace')}") from exc


def _cached(name: str, fetch, max_age_h: float = 12) -> bytes:
    """Cache instrument dumps for the day (they are large)."""
    p = CACHE / name
    if p.exists() and time.time() - p.stat().st_mtime < max_age_h * 3600:
        return p.read_bytes()
    body = fetch()
    CACHE.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)
    return body


TOKEN_FILE = JOURNAL / "tokens.json"
TOKEN_VARS = {"KITE_ACCESS_TOKEN": "kite", "UPSTOX_ACCESS_TOKEN": "upstox"}


def _ist_today() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def stored_tokens() -> dict:
    try:
        return json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_token(provider: str, token: str) -> None:
    """Keep today's access token on the server (never in the repo: journal/ is git-ignored)."""
    toks = stored_tokens()
    toks[provider] = {"token": token, "date": _ist_today(), "saved_at": datetime.now(IST).isoformat(timespec="seconds")}
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # never readable by others, not even briefly
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(toks, indent=1))
    try:
        os.chmod(TOKEN_FILE, 0o600)  # an older file created with wider permissions
    except OSError:
        pass


def secret(name: str) -> str | None:
    """Env var first; access tokens fall back to the token saved by the login callback (Kite tokens die at 6 AM IST)."""
    if os.environ.get(name):
        return os.environ[name]
    if name in TOKEN_VARS:
        t = stored_tokens().get(TOKEN_VARS[name])
        if t and (t.get("date") == _ist_today() or datetime.now(IST).hour < 6 and t.get("token")):
            return t["token"]
    return None


def _need(*names):
    missing = [n for n in names if not secret(n)]
    if missing:
        raise DataError(f"set environment variable(s): {', '.join(missing)}")


# ---------------- Kite ----------------

def kite_headers() -> dict:
    _need("KITE_API_KEY", "KITE_ACCESS_TOKEN")
    return {"X-Kite-Version": "3", "Authorization": f"token {secret('KITE_API_KEY')}:{secret('KITE_ACCESS_TOKEN')}"}


def kite_instruments(exchange: str = "NSE") -> list[dict]:
    body = _cached(f"kite-instruments-{exchange}.csv", lambda: _get(f"{KITE_BASE}/instruments/{exchange}", kite_headers(), raw=True))
    return list(csv.DictReader(io.StringIO(body.decode("utf-8"))))


def kite_resolve(symbol: str, instruments: list[dict] | None = None) -> tuple[str, str, int]:
    """→ (exchange, tradingsymbol, instrument_token)."""
    s = symbol.strip().upper()
    exch, ts = KITE_INDEX.get(s, ("BSE" if s.endswith(".BO") else "NSE", re.sub(r"\.(NS|BO)$", "", s)))
    rows = instruments if instruments is not None else kite_instruments(exch)
    for r in rows:
        if r["tradingsymbol"].upper() == ts.upper() and r.get("exchange", exch) == exch:
            return exch, r["tradingsymbol"], int(r["instrument_token"])
    raise DataError(f"Kite instrument '{ts}' ({exch}) नहीं मिला")


def kite_series(symbol: str, interval: str = "1d", range_: str = "6mo") -> Series:
    if interval not in KITE_INTERVALS:
        raise DataError(f"Kite interval {interval} supported नहीं ({', '.join(KITE_INTERVALS)})")
    kint = KITE_INTERVALS[interval]
    exch, ts, token = kite_resolve(symbol)
    end = datetime.now(IST)
    start = end - timedelta(days=range_days(range_))
    rows = []
    for a, b in date_chunks(start, end, KITE_MAX_DAYS[kint]):
        q = urllib.parse.urlencode({"from": a.strftime("%Y-%m-%d %H:%M:%S"), "to": b.strftime("%Y-%m-%d %H:%M:%S")})
        payload = _get(f"{KITE_BASE}/instruments/historical/{token}/{kint}?{q}", kite_headers())
        if payload.get("status") != "success":
            raise DataError(f"Kite: {payload.get('message', payload)}")
        rows += payload["data"]["candles"]
    candles = candles_from_rows(rows)
    if not candles:
        raise DataError(f"Kite: {ts} के लिए candles नहीं")
    return Series(symbol.upper(), interval, candles, "kite", 19800, {"instrument_token": token, "exchange": exch})


def kite_ltp(symbols: list[str]) -> dict[str, float]:
    keys = {}
    for s in symbols:
        u = s.strip().upper()
        exch, ts = KITE_INDEX.get(u, ("BSE" if u.endswith(".BO") else "NSE", re.sub(r"\.(NS|BO)$", "", u)))
        keys[f"{exch}:{ts}"] = s.upper()
    q = "&".join("i=" + urllib.parse.quote(k) for k in keys)
    payload = _get(f"{KITE_BASE}/quote/ltp?{q}", kite_headers())
    return {keys[k]: float(v["last_price"]) for k, v in (payload.get("data") or {}).items() if k in keys}


def kite_login_url() -> str:
    _need("KITE_API_KEY")
    return f"https://kite.zerodha.com/connect/login?v=3&api_key={os.environ['KITE_API_KEY']}"


def kite_checksum(api_key: str, request_token: str, api_secret: str) -> str:
    return hashlib.sha256((api_key + request_token + api_secret).encode()).hexdigest()


def kite_create_token(request_token: str) -> str:
    _need("KITE_API_KEY", "KITE_API_SECRET")
    key, api_secret = os.environ["KITE_API_KEY"], os.environ["KITE_API_SECRET"]
    payload = _post(f"{KITE_BASE}/session/token", {"api_key": key, "request_token": request_token,
                                                     "checksum": kite_checksum(key, request_token, api_secret)},
                    {"X-Kite-Version": "3"})
    return payload["data"]["access_token"]


# ---------------- Upstox ----------------

def upstox_headers() -> dict:
    _need("UPSTOX_ACCESS_TOKEN")
    return {"Accept": "application/json", "Authorization": f"Bearer {secret('UPSTOX_ACCESS_TOKEN')}"}


def upstox_instruments(exchange: str = "NSE") -> list[dict]:
    body = _cached(f"upstox-instruments-{exchange}.json.gz", lambda: _get(UPSTOX_INSTRUMENTS.format(exchange=exchange), {}, raw=True))
    return json.loads(gzip.decompress(body))


def upstox_resolve(symbol: str, instruments: list[dict] | None = None) -> str:
    s = symbol.strip().upper()
    if "|" in symbol:
        return symbol  # already an instrument_key
    if s in UPSTOX_INDEX:
        return UPSTOX_INDEX[s]
    exch = "BSE" if s.endswith(".BO") else "NSE"
    ts = re.sub(r"\.(NS|BO)$", "", s)
    rows = instruments if instruments is not None else upstox_instruments(exch)
    seg = f"{exch}_EQ"
    for r in rows:
        if r.get("segment") == seg and str(r.get("trading_symbol", "")).upper() == ts and r.get("instrument_type") in ("EQ", "BE", None):
            return r["instrument_key"]
    raise DataError(f"Upstox instrument '{ts}' ({seg}) नहीं मिला")


def upstox_series(symbol: str, interval: str = "1d", range_: str = "6mo") -> Series:
    if interval not in UPSTOX_UNITS:
        raise DataError(f"Upstox interval {interval} supported नहीं ({', '.join(UPSTOX_UNITS)})")
    unit, n = UPSTOX_UNITS[interval]
    key = upstox_resolve(symbol)
    qkey = urllib.parse.quote(key, safe="")
    end = datetime.now(IST)
    start = end - timedelta(days=range_days(range_))
    max_days = 28 if unit == "minutes" and n <= 15 else 88 if unit in ("minutes", "hours") else 3600
    rows = []
    for a, b in date_chunks(start, end, max_days):
        url = f"{UPSTOX_BASE}/v3/historical-candle/{qkey}/{unit}/{n}/{b:%Y-%m-%d}/{a:%Y-%m-%d}"
        payload = _get(url, upstox_headers())
        rows += (payload.get("data") or {}).get("candles") or []
    if unit in ("minutes", "hours"):  # today's session comes from the intraday endpoint
        try:
            payload = _get(f"{UPSTOX_BASE}/v3/historical-candle/intraday/{qkey}/{unit}/{n}", upstox_headers())
            rows += (payload.get("data") or {}).get("candles") or []
        except DataError:
            pass
    candles = candles_from_rows(rows)
    if not candles:
        raise DataError(f"Upstox: {key} के लिए candles नहीं")
    return Series(symbol.upper(), interval, candles, "upstox", 19800, {"instrument_key": key})


def upstox_ltp(symbols: list[str]) -> dict[str, float]:
    keys = {upstox_resolve(s): s.upper() for s in symbols}
    q = urllib.parse.urlencode({"instrument_key": ",".join(keys)})
    payload = _get(f"{UPSTOX_BASE}/v2/market-quote/ltp?{q}", upstox_headers())
    out = {}
    for v in (payload.get("data") or {}).values():
        k = v.get("instrument_token")
        if k in keys:
            out[keys[k]] = float(v["last_price"])
    return out


def upstox_login_url() -> str:
    _need("UPSTOX_API_KEY", "UPSTOX_REDIRECT_URI")
    q = urllib.parse.urlencode({"response_type": "code", "client_id": os.environ["UPSTOX_API_KEY"],
                                "redirect_uri": os.environ["UPSTOX_REDIRECT_URI"]})
    return f"{UPSTOX_BASE}/v2/login/authorization/dialog?{q}"


def upstox_create_token(code: str) -> str:
    _need("UPSTOX_API_KEY", "UPSTOX_API_SECRET", "UPSTOX_REDIRECT_URI")
    payload = _post(f"{UPSTOX_BASE}/v2/login/authorization/token", {
        "code": code, "client_id": os.environ["UPSTOX_API_KEY"], "client_secret": os.environ["UPSTOX_API_SECRET"],
        "redirect_uri": os.environ["UPSTOX_REDIRECT_URI"], "grant_type": "authorization_code"})
    return payload["access_token"]


# ---------------- dispatch ----------------

def series(provider: str, symbol: str, interval: str, range_: str) -> Series:
    if provider == "kite":
        return kite_series(symbol, interval, range_)
    if provider == "upstox":
        return upstox_series(symbol, interval, range_)
    raise DataError(f"unknown broker {provider}")


def ltp(provider: str, symbols: list[str]) -> dict[str, float]:
    return kite_ltp(symbols) if provider == "kite" else upstox_ltp(symbols)


def status() -> dict:
    return {
        "kite": {"api_key": bool(os.environ.get("KITE_API_KEY")), "access_token": bool(secret("KITE_ACCESS_TOKEN")),
                 "api_secret": bool(os.environ.get("KITE_API_SECRET"))},
        "upstox": {"access_token": bool(secret("UPSTOX_ACCESS_TOKEN")), "api_key": bool(os.environ.get("UPSTOX_API_KEY")),
                   "api_secret": bool(os.environ.get("UPSTOX_API_SECRET")), "redirect_uri": bool(os.environ.get("UPSTOX_REDIRECT_URI"))},
    }
