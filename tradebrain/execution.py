"""Order execution: one interface for Paper, Zerodha Kite Connect and Upstox.

The autopilot talks only to this interface, so paper and live run the *same* code path:
practise on paper with live prices first, then switch the broker when the paper record earns it.

Only LIMIT and SL (stop-limit) orders are used: no MARKET orders (rule 9, and exchanges now
require market-protection on API market orders). Prices are rounded to ₹0.05, which is valid for
every NSE equity tick size.

LIVE ORDERS ARE UNTESTED AGAINST REAL BROKER ACCOUNTS. Before trusting them, place one order
of 1 share by hand with `python -m tradebrain autopilot test-order` and check it in Kite/Upstox.
SEBI's retail-algo framework (mandatory from 1 Apr 2026) needs a static IP registered with the
broker for API orders; the broker tags each order with its algo ID.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime

from . import broker as bk
from .data import DataError

TICK = 0.05
DONE = "COMPLETE"
OPEN_STATES = {"OPEN", "TRIGGER PENDING", "PENDING", "PUT ORDER REQ RECEIVED", "VALIDATION PENDING", "OPEN PENDING",
               "MODIFY PENDING", "AMO REQ RECEIVED"}
DEAD_STATES = {"REJECTED", "CANCELLED"}


def round_tick(price: float, tick: float = TICK) -> float:
    return round(round(price / tick) * tick, 2)


def _request(method: str, url: str, headers: dict, form: dict | None = None, body: dict | None = None, timeout: int = 15):
    data, hdrs = None, {"User-Agent": "tradebrain", "Accept": "application/json", **headers}
    if form is not None:
        data = urllib.parse.urlencode({k: v for k, v in form.items() if v is not None}).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        raise DataError(f"HTTP {exc.code} {method} {urllib.parse.urlparse(url).path}: "
                        f"{exc.read()[:300].decode('utf-8', 'replace')}") from exc
    except Exception as exc:
        raise DataError(f"{method} {urllib.parse.urlparse(url).netloc} failed: {exc}") from exc


def _plain(symbol: str) -> str:
    return re.sub(r"\.(NS|BO)$", "", symbol.strip().upper())


class Broker:
    """Interface. side: BUY|SELL · order_type: LIMIT|SL · product: CNC (delivery) | MIS (intraday)."""
    name = "base"
    live = False

    def funds(self) -> float | None: ...
    def ltp(self, symbols: list[str]) -> dict[str, float]: ...
    def place(self, symbol: str, side: str, qty: int, order_type: str, price: float, trigger: float | None = None,
              product: str = "CNC", tag: str = "tradebrain") -> str: ...
    def order(self, order_id: str) -> dict: ...   # {status, filled, avg_price}
    def cancel(self, order_id: str) -> None: ...
    def check_session(self) -> tuple[bool, str]: return True, "ok"


# ---------------- paper ----------------

class PaperBroker(Broker):
    """Simulated fills on live prices. LIMIT BUY fills when LTP ≤ price, LIMIT SELL when LTP ≥ price,
    SL SELL triggers when LTP ≤ trigger (fills at min(trigger, LTP): gaps hurt, like real life)."""
    name = "paper"

    def __init__(self, state: dict, prices_fn, cash: float):
        self.book = state.setdefault("paper_orders", {})
        self.prices_fn = prices_fn
        self.cash = cash

    def funds(self):
        return self.cash

    def ltp(self, symbols):
        return self.prices_fn(symbols)

    def place(self, symbol, side, qty, order_type, price, trigger=None, product="CNC", tag="tradebrain"):
        oid = f"P{len(self.book) + 1:05d}"
        self.book[oid] = {"symbol": symbol.upper(), "side": side, "qty": int(qty), "type": order_type, "price": round_tick(price),
                          "trigger": None if trigger is None else round_tick(trigger), "product": product,
                          "status": "TRIGGER PENDING" if order_type == "SL" else "OPEN", "filled": 0, "avg_price": None,
                          "time": datetime.now().isoformat(timespec="seconds")}
        self._match(oid)
        return oid

    def _match(self, oid, px=None):
        o = self.book[oid]
        if o["status"] not in OPEN_STATES:
            return
        if px is None:
            px = self.prices_fn([o["symbol"]]).get(o["symbol"])
        if px is None:
            return
        fill = None
        if o["type"] == "SL":
            if (o["side"] == "SELL" and px <= o["trigger"]) or (o["side"] == "BUY" and px >= o["trigger"]):
                fill = min(o["trigger"], px) if o["side"] == "SELL" else max(o["trigger"], px)
        elif (o["side"] == "BUY" and px <= o["price"]) or (o["side"] == "SELL" and px >= o["price"]):
            fill = o["price"]
        if fill is not None:
            o.update(status=DONE, filled=o["qty"], avg_price=round(fill, 2))
            self.cash += (-1 if o["side"] == "BUY" else 1) * fill * o["qty"]

    def order(self, oid):
        self._match(oid)
        o = self.book[oid]
        return {"status": o["status"], "filled": o["filled"], "avg_price": o["avg_price"]}

    def cancel(self, oid):
        if self.book[oid]["status"] in OPEN_STATES:
            self.book[oid]["status"] = "CANCELLED"


# ---------------- Zerodha Kite Connect ----------------

class KiteBroker(Broker):
    name, live = "kite", True
    base = bk.KITE_BASE

    def _h(self):
        return bk.kite_headers()

    def funds(self):
        d = _request("GET", f"{self.base}/user/margins/equity", self._h()).get("data") or {}
        return float(d.get("net", 0.0))

    def ltp(self, symbols):
        return bk.kite_ltp(symbols)

    def check_session(self):
        try:
            d = _request("GET", f"{self.base}/user/profile", self._h()).get("data") or {}
            return True, f"logged in ({d.get('broker', 'ZERODHA')})"
        except DataError as exc:
            return False, str(exc)

    def place(self, symbol, side, qty, order_type, price, trigger=None, product="CNC", tag="tradebrain"):
        exch = "BSE" if symbol.upper().endswith(".BO") else "NSE"
        form = {"tradingsymbol": _plain(symbol), "exchange": exch, "transaction_type": side, "order_type": order_type,
                "quantity": int(qty), "product": product, "price": round_tick(price), "validity": "DAY", "tag": tag[:20]}
        if order_type == "SL":
            form["trigger_price"] = round_tick(trigger)
        r = _request("POST", f"{self.base}/orders/regular", self._h(), form=form)
        if r.get("status") != "success":
            raise DataError(f"Kite order rejected: {r.get('message', r)}")
        return str(r["data"]["order_id"])

    def order(self, oid):
        hist = _request("GET", f"{self.base}/orders/{oid}", self._h()).get("data") or []
        last = hist[-1] if hist else {}
        return {"status": str(last.get("status", "UNKNOWN")).upper(), "filled": int(last.get("filled_quantity") or 0),
                "avg_price": last.get("average_price") or None, "message": last.get("status_message")}

    def cancel(self, oid):
        _request("DELETE", f"{self.base}/orders/regular/{oid}", self._h())


# ---------------- Upstox ----------------

class UpstoxBroker(Broker):
    name, live = "upstox", True
    base, hft = bk.UPSTOX_BASE, "https://api-hft.upstox.com"
    PRODUCT = {"CNC": "D", "MIS": "I"}

    def _h(self):
        h = dict(bk.upstox_headers())
        if os.environ.get("UPSTOX_ALGO_NAME"):  # algo identifier, if your Upstox app requires one
            h["X-Algo-Name"] = os.environ["UPSTOX_ALGO_NAME"]
        return h

    def funds(self):
        d = _request("GET", f"{self.base}/v2/user/get-funds-and-margin?segment=SEC", self._h()).get("data") or {}
        return float((d.get("equity") or {}).get("available_margin", 0.0))

    def ltp(self, symbols):
        return bk.upstox_ltp(symbols)

    def check_session(self):
        try:
            _request("GET", f"{self.base}/v2/user/profile", self._h())
            return True, "logged in (UPSTOX)"
        except DataError as exc:
            return False, str(exc)

    def place(self, symbol, side, qty, order_type, price, trigger=None, product="CNC", tag="tradebrain"):
        body = {"quantity": int(qty), "product": self.PRODUCT.get(product, "D"), "validity": "DAY", "price": round_tick(price),
                "tag": tag[:20], "instrument_token": bk.upstox_resolve(symbol), "order_type": order_type,
                "transaction_type": side, "disclosed_quantity": 0, "trigger_price": round_tick(trigger) if trigger else 0,
                "is_amo": False}
        r = _request("POST", f"{self.hft}/v2/order/place", self._h(), body=body)
        oid = (r.get("data") or {}).get("order_id")
        if not oid:
            raise DataError(f"Upstox order rejected: {r}")
        return str(oid)

    def order(self, oid):
        d = _request("GET", f"{self.base}/v2/order/details?order_id={urllib.parse.quote(oid)}", self._h()).get("data") or {}
        return {"status": str(d.get("status", "unknown")).upper(), "filled": int(d.get("filled_quantity") or 0),
                "avg_price": d.get("average_price") or None, "message": d.get("status_message")}

    def cancel(self, oid):
        _request("DELETE", f"{self.hft}/v2/order/cancel?order_id={urllib.parse.quote(oid)}", self._h())


def make(name: str, state: dict | None = None, prices_fn=None, cash: float = 0.0) -> Broker:
    if name == "kite":
        return KiteBroker()
    if name == "upstox":
        return UpstoxBroker()
    return PaperBroker(state if state is not None else {}, prices_fn, cash)
