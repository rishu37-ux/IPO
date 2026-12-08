import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tradebrain import backtest, data, indicators as ind, ipo, levels, options, plan, risk, scanner  # noqa: E402
from tradebrain import timemachine as tm  # noqa: E402

CFG = {
    "market": "IN", "currency": "INR", "capital": 100000, "risk_per_trade_pct": 1.0, "max_daily_loss_pct": 3.0,
    "max_open_positions": 2, "min_reward_risk": 2.0, "allow_leverage": False, "mode": "paper", "charges": "india_intraday",
}


# ---------- data ----------

def test_normalize_symbol():
    assert data.normalize_symbol("reliance") == "RELIANCE.NS"
    assert data.normalize_symbol("NIFTY") == "^NSEI"
    assert data.normalize_symbol("AAPL", "US") == "AAPL"
    assert data.normalize_symbol("TCS.BO") == "TCS.BO"


def test_demo_is_deterministic_and_consistent_across_intervals():
    a, b = data.demo_series("ABC", "5m"), data.demo_series("ABC", "5m")
    assert [c.c for c in a.candles] == [c.c for c in b.candles]
    d = data.demo_series("ABC", "1d")
    assert d.candles[0].o == a.candles[0].o  # same price level
    assert a.is_demo


def test_parse_yahoo_skips_nulls():
    payload = {"chart": {"result": [{"meta": {"gmtoffset": 19800}, "timestamp": [1, 2, 3],
               "indicators": {"quote": [{"open": [1, None, 3], "high": [2, 2, 4], "low": [0.5, 1, 2], "close": [1.5, 2, 3.5], "volume": [10, 20, None]}]}}]}}
    s = data.parse_yahoo(payload, "X", "1d")
    assert len(s.candles) == 2 and s.candles[1].v == 0 and s.tz_offset == 19800


def test_load_csv(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("Date,Open,High,Low,Close,Volume\n2026-01-02,10,12,9,11,100\n2026-01-01,9,10,8,9.5,50\n")
    s = data.load_csv(str(p), "X")
    assert [c.c for c in s.candles] == [9.5, 11]


# ---------- indicators ----------

def test_sma_ema():
    assert ind.sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    e = ind.ema([1, 2, 3, 4, 5], 3)
    assert e[2] == 2 and e[3] == pytest.approx(3) and e[4] == pytest.approx(4)


def test_rsi_extremes():
    up = list(range(1, 40))
    assert ind.rsi(up)[-1] == 100.0
    down = list(range(40, 1, -1))
    assert ind.rsi(down)[-1] == pytest.approx(0.0)


def test_atr_constant_range():
    h, l, c = [11] * 30, [9] * 30, [10] * 30
    assert ind.atr(h, l, c, 14)[-1] == pytest.approx(2.0)


def test_vwap_resets_daily():
    s = data.demo_series("VW", "5m", bars=200)
    v = ind.vwap(s)
    first_of_days = [i for i in range(1, len(s.candles)) if s.day(s.candles[i]) != s.day(s.candles[i - 1])]
    c = s.candles[first_of_days[0]]
    assert v[first_of_days[0]] == pytest.approx((c.h + c.l + c.c) / 3)


def test_supertrend_direction_in_strong_trend():
    c = [100 + i for i in range(60)]
    h = [x + 1 for x in c]
    l = [x - 1 for x in c]
    _, d = ind.supertrend(h, l, c)
    assert d[-1] == 1


# ---------- levels ----------

def test_pivots_and_cpr():
    p = levels.pivots(110, 90, 100)
    assert p["P"] == 100 and p["R1"] == 110 and p["S1"] == 90 and p["R2"] == 120
    c = levels.cpr(110, 90, 100)
    assert c["TC"] >= c["BC"] and c["P"] == 100


def test_summary_runs():
    out = levels.summary(data.demo_series("LV", "15m"))
    assert out["swing_levels"] and "CPR" not in out and "cpr" in out


# ---------- risk ----------

def test_position_size_risk_and_capital_caps():
    r = risk.position_size(CFG, 100, 98)
    assert r["qty"] == 500 and r["capped_by"] == "risk"
    r = risk.position_size(CFG, 1000, 999)  # 1000 shares by risk → capped to 100 by capital
    assert r["qty"] == 100 and r["capped_by"] == "capital"
    r = risk.position_size(CFG, 100, 102)
    assert r["side"] == "short"


def test_position_size_respects_lot():
    assert risk.position_size(CFG, 100, 98, lot_size=75)["qty"] == 450


def test_charges_positive_and_capped():
    c = risk.charges(1_000_000, 1_010_000)
    assert c["brokerage"] == 40.0 and c["total"] > c["stt"] > 0
    assert risk.charges(1000, 1000, "none")["total"] == 0


# ---------- time machine ----------

def test_symmetric_odds_near_half():
    closes = data.demo_series("TMX", "5m", bars=400).closes
    e = closes[-1]
    sim = tm.simulate(closes, e, e * 0.99, e * 1.01, horizon=400, runs=4000, drift="none")
    assert abs(sim["p_target"] - sim["p_stop"]) < 0.08
    assert sim["p_target"] + sim["p_stop"] + sim["p_neither"] == pytest.approx(1)


def test_far_target_less_likely():
    closes = data.demo_series("TMY", "5m", bars=400).closes
    e = closes[-1]
    near = tm.simulate(closes, e, e * 0.99, e * 1.01, runs=2000)
    far = tm.simulate(closes, e, e * 0.99, e * 1.03, runs=2000)
    assert far["p_target"] < near["p_target"]


def test_odds_validation():
    closes = data.demo_series("TMZ", "1d").closes
    with pytest.raises(ValueError):
        tm.simulate(closes, 100, 101, 105)  # stop above entry for a long


def test_time_machine_is_reproducible():
    closes = data.demo_series("TMR", "1d").closes
    e = closes[-1]
    a = tm.simulate(closes, e, e * 0.97, e * 1.06, runs=500)
    b = tm.simulate(closes, e, e * 0.97, e * 1.06, runs=500)
    assert a["p_target"] == b["p_target"]


# ---------- scanner / plan ----------

def test_scanner_and_plan():
    s = data.demo_series("TATAMOTORS", "5m")
    a = scanner.analyze(s)
    assert a["bias"] in ("long", "short", "neutral")
    pl = plan.build(s, CFG, runs=500)
    assert pl["decision"] in ("GO (paper)", "WAIT", "NO-TRADE")
    if pl["side"] == "long":
        assert pl["stop"] < pl["entry"] < pl["target"]
    else:
        assert pl["target"] < pl["entry"] < pl["stop"]
    assert pl["reward_risk"] >= 2.0 - 1e-9
    assert [c["step"] for c in pl["checks"]] == ["SETUP", "NEWS", "ENTRY", "TARGET", "STOP", "SIZE", "ODDS"]


def test_plan_low_rr_is_no_trade():
    s = data.demo_series("XYZ", "1d")
    e = s.closes[-1]
    pl = plan.build(s, CFG, "long", entry=e, stop=e * 0.98, target=e * 1.01, runs=300)
    assert pl["decision"] == "NO-TRADE"


# ---------- backtest ----------

@pytest.mark.parametrize("strategy", backtest.STRATEGIES)
def test_backtest_strategies(strategy):
    r = backtest.run(data.demo_series("BT", "1d"), strategy)
    assert r["trades"] >= 0 and len(r["equity_curve_r"]) == r["trades"]
    for t in r["last_trades"]:
        assert t["r"] >= -1.0 - 1e-9 or t["reason"] == "time"


# ---------- options ----------

def test_put_call_parity():
    s, k, d, iv, r = 24000, 24200, 30, 14, 6.5
    c = options.bs(s, k, d, iv, "call", r)["price"]
    p = options.bs(s, k, d, iv, "put", r)["price"]
    assert c - p == pytest.approx(s - k * math.exp(-r / 100 * d / 365), abs=1e-6)


def test_implied_vol_roundtrip():
    price = options.bs(500, 520, 20, 32, "call")["price"]
    assert options.implied_vol(price, 500, 520, 20, "call") == pytest.approx(32, abs=0.01)


def test_bull_call_spread_payoff():
    legs = options.parse_legs("+1 call 100 @5, -1 call 110 @2")
    res = options.payoff(legs, (80, 130))
    assert res["max_loss"] == pytest.approx(-3)
    assert res["max_profit"] == pytest.approx(7)
    assert res["breakevens"][0] == pytest.approx(103, abs=0.3)


def test_naked_call_unlimited_loss():
    res = options.payoff(options.parse_legs("-1 call 100 @5"), (80, 130))
    assert res["max_loss"] == "unlimited"


# ---------- ipo ----------

def test_ipo_scoring_on_demo_file():
    res = ipo.analyze_all(today="2026-12-08")
    by = {r["name"]: r for r in res["ipos"]}
    assert res["demo"] is True
    assert by["Sample Green Energy Ltd"]["status"] == "open"
    assert by["Sample Green Energy Ltd"]["score"] > by["Sample Fintech Services Ltd"]["score"]
    assert by["Sample Foods & Beverages Ltd"]["status"] == "listed"
    assert by["Sample Foods & Beverages Ltd"]["actual_gain_pct"] == pytest.approx(21.12, abs=0.01)


# ---------- CLI + paper ledger (isolated journal dir) ----------

def _cli(tmp_path, *args):
    env = dict(os.environ, TRADEBRAIN_JOURNAL=str(tmp_path))
    out = subprocess.run([sys.executable, "-m", "tradebrain", *args], cwd=ROOT, env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout


def test_cli_smoke(tmp_path):
    assert "SIGNALS" in _cli(tmp_path, "scan", "RELIANCE", "INFY", "--demo")
    assert json.loads(_cli(tmp_path, "plan", "SBIN", "--demo", "--runs", "300", "--json"))["symbol"] == "SBIN"
    html = tmp_path / "r.html"
    _cli(tmp_path, "plan", "SBIN", "--demo", "--runs", "300", "--html", str(html))
    assert "<svg" in html.read_text()
    assert "CPR" in _cli(tmp_path, "levels", "NIFTY", "--demo")
    assert "Breakevens" in _cli(tmp_path, "options", "payoff", "--spot", "24000", "--legs", "+1 call 24000 @120, -1 call 24200 @50", "--lot", "75")


def test_paper_flow(tmp_path):
    o = json.loads(_cli(tmp_path, "paper", "open", "INFY", "--qty", "50", "--entry", "1500", "--stop", "1480", "--target", "1540", "--json"))
    assert o["ok"]
    bad = json.loads(_cli(tmp_path, "paper", "open", "TCS", "--qty", "1000", "--entry", "100", "--stop", "90", "--json"))
    assert not bad["ok"]  # risk 10,000 > 1,000 limit
    res = json.loads(_cli(tmp_path, "paper", "check", "--prices", "INFY=1545", "--json"))
    assert res[0]["trade"]["reason"] == "target" and res[0]["trade"]["r"] == 2.0
    st = json.loads(_cli(tmp_path, "paper", "status", "--json"))
    assert st["closed_count"] == 1 and st["realized_pnl"] > 0
    stats = json.loads(_cli(tmp_path, "journal", "stats", "--json"))
    assert stats["trades"] == 1 and stats["win_rate"] == 100.0
