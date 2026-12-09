"""Tests for alerts, brief, broker adapters, option chain, flows/delivery, publish and optimizer."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tradebrain import alerts, data, notify  # noqa: E402
from tradebrain.data import Candle, Series  # noqa: E402


def _cli(tmp_path, *args, env_extra=None):
    env = dict(os.environ, TRADEBRAIN_JOURNAL=str(tmp_path), **(env_extra or {}))
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "SMTP_HOST", "KITE_API_KEY", "UPSTOX_ACCESS_TOKEN"):
        if k not in (env_extra or {}):
            env.pop(k, None)
    out = subprocess.run([sys.executable, "-m", "tradebrain", *args], cwd=ROOT, env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout
    return out.stdout


def _series(prices, vols=None, sym="X"):
    cs = [Candle(86400 * i, p, p * 1.01, p * 0.99, p, (vols or [1000] * len(prices))[i]) for i, p in enumerate(prices)]
    return Series(sym, "1d", cs, "test")


# ---------- 1. alerts ----------

@pytest.fixture
def alert_file(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADEBRAIN_ALERTS", str(tmp_path / "alerts.json"))
    return tmp_path / "alerts.json"


def test_alert_kinds(alert_file):
    s = _series([100 + i for i in range(29)] + [140], [1000] * 29 + [5000])
    cases = {("above", 120): True, ("above", 200): False, ("below", 50): False, ("breakout", None): True,
             ("breakdown", None): False, ("rvol", 3): True, ("rsi_above", 90): True, ("change_above", 0.5): True}
    for (kind, val), expect in cases.items():
        hit, _ = alerts.evaluate({"kind": kind, "value": val}, s)
        assert hit is expect, kind


def test_alert_lifecycle_and_repeat(alert_file):
    alerts.add("ABC", "above", 10)
    alerts.add("ABC", "above", 10, repeat=True)
    alerts.add("ABC", "above", 1000)
    get = lambda sym, iv: _series([100] * 30, sym=sym)
    r1 = alerts.check(get, now="2026-12-09T10:00:00")
    assert len(r1["triggered"]) == 2 and len(r1["pending"]) == 1
    r2 = alerts.check(get, now="2026-12-09T11:00:00")
    assert len(r2["triggered"]) == 0  # one-shot deactivated, repeat already fired today
    r3 = alerts.check(get, now="2026-12-10T10:00:00")
    assert [t["id"] for t in r3["triggered"]] == [2]


def test_alert_needs_value(alert_file):
    with pytest.raises(ValueError):
        alerts.add("ABC", "above")
    with pytest.raises(ValueError):
        alerts.add("ABC", "nonsense", 1)


def test_ipo_alert(alert_file):
    alerts.add("green energy", "gain_above", 15)
    res = alerts.check(lambda *a: None)
    assert res["triggered"] and "listing gain" in res["triggered"][0]["now"]


def test_notify_without_channels(monkeypatch):
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "SMTP_HOST"):
        monkeypatch.delenv(k, raising=False)
    assert "console" in notify.send("s", "t")


def test_notify_telegram_payload(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    sent = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *a):
            return b'{"ok": true}'

    def fake_urlopen(req, timeout=0):
        sent.append((req.full_url, req.data.decode()))
        return Resp()

    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_urlopen)
    res = notify.send("Hi", "x\n" * 3000)  # long → split into chunks
    assert res == {"telegram": "sent"}
    assert len(sent) >= 2 and sent[0][0].endswith("/bot123:abc/sendMessage") and "chat_id=42" in sent[0][1]


def test_alert_cli(tmp_path):
    env = {"TRADEBRAIN_ALERTS": str(tmp_path / "a.json")}
    _cli(tmp_path, "alert", "add", "RELIANCE", "--above", "1", "--rsi-below", "101", env_extra=env)
    out = _cli(tmp_path, "alert", "check", "--demo", "--notify", "--dry-run", env_extra=env)
    assert "triggered 2" in out
    assert "⚪" in _cli(tmp_path, "alert", "list", env_extra=env)


# ---------- 2. brief ----------

from tradebrain import brief, config  # noqa: E402


def test_brief_survives_missing_data():
    cfg = dict(config.load(), watchlist=["AAA", "BBB"])

    def flaky(sym, iv):
        if sym in ("^NSEI",):
            raise data.DataError("blocked")
        return data.demo_series(sym, iv)

    b = brief.build(cfg, flaky, sectors=False, today="2026-12-09")
    titles = [s["title"] for s in b["sections"]]
    assert "🌐 Market" in titles and any("Market" in e for e in b["errors"])
    assert any("setup" in t.lower() for t in titles)
    assert "Pre-market brief" in brief.to_text(b) and "<html" in brief.to_html(b) and brief.to_markdown(b).startswith("# ")


def test_brief_cli(tmp_path):
    out = _cli(tmp_path, "brief", "--demo", "--no-sectors", "--md", str(tmp_path / "b.md"), "--send", "--dry-run")
    assert "REGIME" in out and (tmp_path / "b.md").exists()


def test_demo_aliases_match():
    assert data.get_series("NIFTY", "1d", source="demo").closes == data.get_series("^NSEI", "1d", source="demo").closes


# ---------- 3. broker adapters ----------

from tradebrain import broker  # noqa: E402


def test_parse_ts_formats():
    a = broker.parse_ts("2026-12-04T09:15:00+0530")
    b = broker.parse_ts("2026-12-04T09:15:00+05:30")
    from datetime import datetime, timezone
    assert a == b == int(datetime(2026, 12, 4, 3, 45, tzinfo=timezone.utc).timestamp())  # 09:15 IST


def test_date_chunks_cover_range():
    from datetime import datetime, timedelta
    start = datetime(2026, 1, 1)
    chunks = list(broker.date_chunks(start, start + timedelta(days=250), 100))
    assert len(chunks) == 3 and chunks[0][0] == start and chunks[-1][1] == start + timedelta(days=250)


def test_kite_series_and_resolve(monkeypatch):
    monkeypatch.setenv("KITE_API_KEY", "k")
    monkeypatch.setenv("KITE_ACCESS_TOKEN", "t")
    instruments = [{"instrument_token": "408065", "tradingsymbol": "INFY", "exchange": "NSE"},
                   {"instrument_token": "256265", "tradingsymbol": "NIFTY 50", "exchange": "NSE"}]
    monkeypatch.setattr(broker, "kite_instruments", lambda exch="NSE": instruments)
    calls = []

    def fake_get(url, headers, timeout=20, raw=False):
        calls.append((url, headers))
        return {"status": "success", "data": {"candles": [
            ["2026-12-03T00:00:00+0530", 1500, 1510, 1490, 1505, 1000],
            ["2026-12-04T00:00:00+0530", 1505, 1520, 1500, 1515, 1200]]}}

    monkeypatch.setattr(broker, "_get", fake_get)
    s = broker.kite_series("INFY", "1d", "6mo")
    assert s.source == "kite" and [c.c for c in s.candles] == [1505, 1515]  # chunks de-duplicated
    assert "/instruments/historical/408065/day" in calls[0][0] and calls[0][1]["Authorization"] == "token k:t"
    assert broker.kite_resolve("NIFTY", instruments)[2] == 256265
    with pytest.raises(data.DataError):
        broker.kite_resolve("NOPE", instruments)


def test_kite_checksum():
    import hashlib
    assert broker.kite_checksum("a", "b", "c") == hashlib.sha256(b"abc").hexdigest()


def test_upstox_series_newest_first(monkeypatch):
    monkeypatch.setenv("UPSTOX_ACCESS_TOKEN", "x")
    inst = [{"segment": "NSE_EQ", "trading_symbol": "INFY", "instrument_type": "EQ", "instrument_key": "NSE_EQ|INE009A01021"}]
    monkeypatch.setattr(broker, "upstox_instruments", lambda exch="NSE": inst)
    urls = []

    def fake_get(url, headers, timeout=20, raw=False):
        urls.append(url)
        if "/intraday/" in url:
            return {"status": "success", "data": {"candles": [["2026-12-04T09:20:00+05:30", 3, 4, 2, 3.5, 10, 0]]}}
        return {"status": "success", "data": {"candles": [["2026-12-03T09:20:00+05:30", 2, 3, 1, 2.5, 10, 0],
                                                           ["2026-12-03T09:15:00+05:30", 1, 2, 0.5, 1.5, 10, 0]]}}

    monkeypatch.setattr(broker, "_get", fake_get)
    s = broker.upstox_series("INFY", "5m", "5d")
    assert [c.c for c in s.candles] == [1.5, 2.5, 3.5]  # sorted oldest → newest, intraday appended
    assert "NSE_EQ%7CINE009A01021/minutes/5/" in urls[0] and urls[0].startswith("https://api.upstox.com/v3/historical-candle/")
    assert broker.upstox_resolve("BANKNIFTY") == "NSE_INDEX|Nifty Bank"


def test_upstox_ltp_mapping(monkeypatch):
    monkeypatch.setenv("UPSTOX_ACCESS_TOKEN", "x")
    monkeypatch.setattr(broker, "upstox_resolve", lambda s, instruments=None: {"INFY": "NSE_EQ|INE009A01021"}[s.upper()])
    monkeypatch.setattr(broker, "_get", lambda url, headers, timeout=20, raw=False: {
        "data": {"NSE_EQ:INFY": {"last_price": 1523.4, "instrument_token": "NSE_EQ|INE009A01021"}}})
    assert broker.upstox_ltp(["INFY"]) == {"INFY": 1523.4}


def test_broker_missing_credentials(monkeypatch):
    monkeypatch.delenv("KITE_API_KEY", raising=False)
    with pytest.raises(data.DataError, match="KITE_API_KEY"):
        broker.kite_headers()


def test_broker_status_cli(tmp_path):
    assert "Kite" in _cli(tmp_path, "broker", "status")


# ---------- 4. option chain ----------

from tradebrain import optionchain as oc  # noqa: E402


def _row(k, ce_oi, pe_oi, ce_ltp=10, pe_ltp=10):
    return {"strike": k, "ce": oc._leg(ce_oi, 0, ce_ltp, 0, 12), "pe": oc._leg(pe_oi, 0, pe_ltp, 0, 14)}


def test_max_pain_and_walls():
    rows = [_row(100, 10, 500), _row(110, 50, 300), _row(120, 400, 40), _row(130, 600, 5)]
    assert oc.max_pain(rows) == 110
    a = oc.analyze({"spot": 115, "rows": rows})
    assert a["resistance"] == 130 and a["support"] == 100
    assert a["pcr_oi"] == pytest.approx(845 / 1060, abs=0.01)


def test_buildup_quadrants():
    assert oc.buildup(+1, +1) == "Long buildup"
    assert oc.buildup(-1, +1) == "Short buildup"
    assert oc.buildup(+1, -1) == "Short covering"
    assert oc.buildup(-1, -1) == "Long unwinding"


def test_parse_nse_payload():
    payload = {"records": {"expiryDates": ["30-Dec-2026", "06-Jan-2027"], "underlyingValue": 24010.5, "data": [
        {"strikePrice": 24000, "expiryDate": "30-Dec-2026",
         "CE": {"openInterest": 1000, "changeinOpenInterest": 200, "lastPrice": 150, "change": 12, "impliedVolatility": 12.5, "totalTradedVolume": 5000},
         "PE": {"openInterest": 1500, "changeinOpenInterest": -100, "lastPrice": 140, "change": -8, "impliedVolatility": 13.1, "totalTradedVolume": 4000}},
        {"strikePrice": 24000, "expiryDate": "06-Jan-2027", "CE": {"openInterest": 9}, "PE": {"openInterest": 9}}]}}
    ch = oc.parse_nse(payload)
    assert ch["expiry"] == "2026-12-30" and len(ch["rows"]) == 1 and ch["spot"] == 24010.5
    assert ch["rows"][0]["pe"]["chg_oi"] == -100
    assert len(oc.parse_nse(payload, "2027-01-06")["rows"]) == 1


def test_parse_upstox_payload():
    payload = {"status": "success", "data": [{"expiry": "2026-12-30", "strike_price": 24000, "underlying_spot_price": 23990,
        "call_options": {"market_data": {"ltp": 150, "close_price": 140, "oi": 1200, "prev_oi": 1000, "volume": 10}, "option_greeks": {"iv": 12.1}},
        "put_options": {"market_data": {"ltp": 130, "close_price": 150, "oi": 800, "prev_oi": 900, "volume": 8}, "option_greeks": {"iv": 13.0}}}]}
    ch = oc.parse_upstox(payload)
    r = ch["rows"][0]
    assert ch["spot"] == 23990 and r["ce"]["chg_oi"] == 200 and r["ce"]["chg"] == 10 and r["pe"]["chg"] == -20
    assert oc.buildup(r["ce"]["chg"], r["ce"]["chg_oi"]) == "Long buildup"


def test_chain_csv_and_demo(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("strike,ce_oi,ce_ltp,pe_oi,pe_ltp\n100,10,12,90,1\n110,50,5,40,5\n120,80,1,5,11\n")
    ch = oc.load_csv(str(p))
    assert ch["spot"] == 110  # CE ≈ PE premium
    a = oc.analyze(oc.demo_chain("NIFTY", 24000))
    assert a["expected_range"][0] < 24000 < a["expected_range"][1] and a["demo"]
    assert a["support"] <= 24000 <= a["resistance"]


def test_chain_cli(tmp_path):
    out = _cli(tmp_path, "chain", "BANKNIFTY", "--demo", "--spot", "52000")
    assert "Max pain" in out and "STRIKE" in out


# ---------- 5. flows & delivery ----------

from tradebrain import flows as fl  # noqa: E402

BHAV = """SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, LAST_PRICE, CLOSE_PRICE, AVG_PRICE, TTL_TRD_QNTY, TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER
INFY, EQ, {d}, {pc}, 1, 1, 1, 1, {c}, 1, 100000, 1500, 10, {dq}, {dp}
ABCGOLD, GB, {d}, 10, 1, 1, 1, 1, 10, 1, 10, 1, 1, 1, 10
"""


def test_parse_fii_dii():
    payload = [{"category": "DII **", "date": "08-Dec-2026", "buyValue": "12,000.50", "sellValue": "10,000.00", "netValue": "2000.50"},
               {"category": "FII/FPI *", "date": "08-Dec-2026", "buyValue": "9000", "sellValue": "11500", "netValue": "-2500"}]
    rec = fl.parse_fii_dii(payload)
    assert rec == {"date": "2026-12-08", "dii_buy": 12000.5, "dii_sell": 10000.0, "dii_net": 2000.5,
                   "fii_buy": 9000.0, "fii_sell": 11500.0, "fii_net": -2500.0}


def test_flows_analysis_and_upsert(tmp_path):
    path = tmp_path / "flows.json"
    fl.save_flows(fl.demo_flows(10), demo=True, path=path)
    rows = fl.upsert({"date": "2026-12-09", "fii_net": -100, "dii_net": 50}, path=path)
    assert len(rows) == 1  # real data replaced the demo history
    rows = fl.upsert({"date": "2026-12-10", "fii_net": -200, "dii_net": 300}, path=path)
    a = fl.analyze_flows(rows)
    assert a["fii_streak"] == [2, "selling"] and a["fii_5d"] == -300 and "absorb" in a["mood"]


def test_bhavcopy_and_delivery_reads():
    hist = []
    for i, d in enumerate(["01-Dec-2026", "02-Dec-2026", "03-Dec-2026", "04-Dec-2026"]):
        last = i == 3
        parsed = fl.parse_bhavcopy(BHAV.format(d=d, pc=100, c=105 if last else 100, dq=90000 if last else 30000, dp=90 if last else 30))
        assert "ABCGOLD" not in parsed["rows"]  # only EQ/BE series
        hist.append((parsed["date"], parsed["rows"]))
    r = fl.analyze_delivery(hist, "INFY")
    assert r["date"] == "2026-12-04" and r["deliv_qty_ratio"] == 3.0 and r["read"].startswith("ACCUMULATION")
    assert fl.top_delivery(hist, min_turnover_lacs=100)[0]["symbol"] == "INFY"
    assert "error" in fl.analyze_delivery(hist[:1], "INFY")


def test_flows_cli(tmp_path):
    env = {"TRADEBRAIN_FLOWS": str(tmp_path / "f.json"), "TRADEBRAIN_CACHE": str(tmp_path / "c")}
    assert "DEMO" in _cli(tmp_path, "flows", "demo", env_extra=env)
    out = _cli(tmp_path, "flows", "add", "--date", "2026-12-09", "--fii", "-500", "--dii", "800", env_extra=env)
    assert "DEMO" not in out and "FII -500" in out
    bhav = tmp_path / "b.csv"
    bhav.write_text(BHAV.format(d="04-Dec-2026", pc=100, c=101, dq=1, dp=10))
    assert "2026-12-04.json" in _cli(tmp_path, "delivery", "import", str(bhav), env_extra=env)


# ---------- 6. publish (website data) ----------

from tradebrain import publish  # noqa: E402


def test_publish_snapshot(tmp_path):
    cfg = dict(config.load(), watchlist=["AAA", "BBB", "NIFTY"])
    snap = publish.snapshot(cfg, lambda s, iv: data.get_series(s, iv, source="demo"))
    assert snap["demo"] and snap["regime"]["verdict"] in ("RISK-ON", "RISK-OFF", "MIXED / CHOPPY")
    assert {x["symbol"] for x in snap["leaders"]} == {"AAA", "BBB"}  # indices excluded
    assert len(snap["sectors"]) >= 10 and all("tail" in s for s in snap["sectors"])
    p = publish.write(snap, tmp_path / "m.json")
    assert json.loads(p.read_text())["benchmark"]["symbol"] == "^NSEI"


def test_site_files_present():
    for f in ("docs/index.html", "docs/market.html", "docs/js/market.js", "docs/data/market.json", "docs/data/flows.json", "docs/brief/index.html"):
        assert (ROOT / f).exists(), f


# ---------------------------------------------------------------- optimizer
def test_optimize_walk_forward_shape():
    from tradebrain import backtest

    s = data.get_series("RELIANCE", "1d", source="demo", demo_bars=750)
    rows = backtest.optimize(s, folds=3)
    assert {r["strategy"] for r in rows} == set(backtest.STRATEGIES)
    start = int(len(s.candles) * 0.5)
    for r in rows:
        assert r["verdict"] in {"ROBUST", "FRAGILE", "UNPROVEN", "TOO FEW TRADES", "OVERFIT", "NO EDGE"}
        assert len(r["folds"]) == 3
        assert r["oos"]["trades"] == sum(f["oos_trades"] for f in r["folds"])
        assert r["grid_size"] == 48
        assert r["demo"] is True
        assert r["folds"][0]["test_from"] == s.stamp(s.candles[start])


def test_optimize_has_no_lookahead():
    """Fold-1 parameters must not change when the bars it tests on are replaced."""
    from tradebrain import backtest

    s = data.get_series("TCS", "1d", source="demo", demo_bars=600)
    lo = int(len(s.candles) * 0.5)
    before = {r["strategy"]: r["folds"][0]["params"] for r in backtest.optimize(s, min_trades=3)}
    scrambled = list(s.candles[:lo]) + [Candle(c.t, c.o * 0.7, c.h * 0.7, c.l * 0.7, c.c * 0.7, c.v) for c in reversed(s.candles[lo:])]
    s2 = Series(s.symbol, s.interval, scrambled, s.source)
    after = {r["strategy"]: r["folds"][0]["params"] for r in backtest.optimize(s2, min_trades=3)}
    assert before == after


def test_optimize_verdicts():
    from tradebrain.backtest import _verdict

    assert _verdict(0.4, {"trades": 20, "expectancy_r": 0.3}, 10, 60) == "ROBUST"
    assert _verdict(0.4, {"trades": 20, "expectancy_r": 0.1}, 10, 60) == "FRAGILE"
    assert _verdict(0.4, {"trades": 20, "expectancy_r": 0.3}, 10, 10) == "FRAGILE"
    assert _verdict(-0.1, {"trades": 20, "expectancy_r": 0.3}, 10, 60) == "UNPROVEN"
    assert _verdict(0.4, {"trades": 20, "expectancy_r": -0.2}, 10, 60) == "OVERFIT"
    assert _verdict(-0.1, {"trades": 20, "expectancy_r": -0.2}, 10, 60) == "NO EDGE"
    assert _verdict(0.4, {"trades": 2, "expectancy_r": 1.0}, 10, 60) == "TOO FEW TRADES"


def test_optimize_too_short_and_run_unchanged():
    from tradebrain import backtest

    with pytest.raises(ValueError):
        backtest.optimize(_series([100 + i for i in range(12)]), folds=3)
    s = data.get_series("INFY", "1d", source="demo")
    r = backtest.run(s, "breakout")
    assert set(r) >= {"trades", "win_rate", "expectancy_r", "equity_curve_r", "last_trades", "params", "demo"}


def test_cli_optimize(tmp_path):
    rows = json.loads(_cli(tmp_path, "optimize", "SBIN", "--demo", "--strategy", "ema_cross", "--folds", "2", "--json"))
    assert rows[0]["strategy"] == "ema_cross" and len(rows[0]["folds"]) == 2
    assert "walk-forward" in _cli(tmp_path, "optimize", "SBIN", "--demo", "--long-only")
