"""Pending trigger orders and daily-bar exits in the paper ledger."""
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tradebrain import paper  # noqa: E402

CFG = {"capital": 50000, "risk_per_trade_pct": 0.5, "max_daily_loss_pct": 2, "max_open_positions": 3,
       "allow_leverage": False, "charges": "india_delivery"}
EVENING = datetime(2026, 12, 20, 18, 0, tzinfo=paper.IST)  # after the close: every bar up to 12-20 is final


@pytest.fixture(autouse=True)
def ledger_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "JOURNAL", tmp_path)


def _order(**kw):
    args = dict(qty=7, trigger=875, entry=877, stop=843, target=945, today="2026-12-10")
    args.update(kw)
    res = paper.place_order(CFG, "HDFCBANK", "long", args.pop("qty"), args.pop("trigger"), args.pop("entry"),
                            args.pop("stop"), args.pop("target"), today=args.pop("today"), **args)
    assert res["ok"], res
    return res["order"]


def _run(bars, now=EVENING):
    return paper.process_bars(CFG, {"HDFCBANK": bars}, now=now)


def _kinds(events):
    return [e["event"] for e in events]


def test_trigger_then_fill_at_limit():
    _order()
    ev = _run([("2026-12-10", 866, 870, 860, 868), ("2026-12-11", 869, 880, 868, 878),   # close 878 > 875: trigger
               ("2026-12-12", 882, 885, 874, 880)])                                       # low 874 ≤ 877: fill at 877
    assert _kinds(ev) == ["triggered", "filled"]
    pos = paper.load(CFG)["positions"][0]
    assert pos["entry"] == 877 and pos["entry_time"] == "2026-12-12"
    assert not paper.load(CFG)["pending"]


def test_open_below_limit_fills_at_open():
    _order()
    _run([("2026-12-11", 869, 880, 868, 878), ("2026-12-12", 872, 879, 870, 876)])
    assert paper.load(CFG)["positions"][0]["entry"] == 872


def test_gap_up_is_skipped_not_chased():
    _order()
    ev = _run([("2026-12-11", 869, 880, 868, 878), ("2026-12-12", 890, 900, 888, 895)])  # never back to 877
    assert _kinds(ev) == ["triggered", "skipped"]
    led = paper.load(CFG)
    assert not led["positions"] and not led["pending"] and led["order_log"][-1]["status"] == "skipped"


def test_expires_without_trigger():
    _order(valid_days=2)
    ev = _run([("2026-12-10", 866, 870, 860, 868), ("2026-12-11", 866, 874, 860, 870)])
    assert _kinds(ev) == ["expired"]


def test_todays_bar_ignored_before_close():
    _order()
    ev = _run([("2026-12-11", 869, 880, 868, 878)], now=datetime(2026, 12, 11, 11, 0, tzinfo=paper.IST))
    assert ev == [] and paper.load(CFG)["pending"][0]["status"] == "waiting"


def test_triggered_order_fills_on_a_later_check():
    _order()
    assert _kinds(_run([("2026-12-11", 869, 880, 868, 878)])) == ["triggered"]
    assert _kinds(_run([("2026-12-11", 869, 880, 868, 878), ("2026-12-12", 880, 884, 876, 882)])) == ["filled"]


def test_intraday_stop_caught_even_if_close_recovers():
    _order()
    ev = _run([("2026-12-11", 869, 880, 868, 878), ("2026-12-12", 880, 884, 876, 882),
               ("2026-12-15", 870, 875, 840, 860)])   # low 840 ≤ stop 843, close 860 above it
    assert _kinds(ev)[-1] == "exit"
    t = paper.load(CFG)["closed"][0]
    assert t["reason"] == "stop" and t["exit"] == 843 and t["exit_time"] == "2026-12-15"


def test_gap_through_stop_exits_at_open():
    _order()
    _run([("2026-12-11", 869, 880, 868, 878), ("2026-12-12", 880, 884, 876, 882), ("2026-12-15", 830, 835, 825, 832)])
    t = paper.load(CFG)["closed"][0]
    assert t["reason"] == "stop (gap)" and t["exit"] == 830


def test_target_hit_and_no_double_processing():
    _order()
    bars = [("2026-12-11", 869, 880, 868, 878), ("2026-12-12", 880, 884, 876, 882), ("2026-12-15", 900, 950, 898, 940)]
    assert _kinds(_run(bars))[-1] == "exit"
    assert _run(bars) == []  # replaying the same bars changes nothing
    led = paper.load(CFG)
    assert len(led["closed"]) == 1 and led["closed"][0]["reason"] == "target" and led["closed"][0]["exit"] == 945


def test_stop_on_fill_day():
    _order()
    _run([("2026-12-11", 869, 880, 868, 878), ("2026-12-12", 880, 950, 840, 850)])  # fill then stop same bar; target ignored
    assert paper.load(CFG)["closed"][0]["reason"] == "stop"


def test_order_checks_risk_up_front():
    res = paper.place_order(CFG, "HDFCBANK", "long", 20, 875, 877, 843, 945, today="2026-12-10")
    assert not res["ok"] and any("Risk" in p for p in res["problems"])


def test_cancel():
    _order()
    assert paper.cancel_order(CFG, "HDFCBANK")["ok"]
    assert not paper.load(CFG)["pending"]


def test_cli_order_and_check_demo(tmp_path):
    env = dict(os.environ, TRADEBRAIN_JOURNAL=str(tmp_path))

    def cli(*a):
        out = subprocess.run([sys.executable, "-m", "tradebrain", *a], cwd=ROOT, env=env, capture_output=True, text=True)
        assert out.returncode == 0, out.stderr
        return out.stdout

    o = json.loads(cli("paper", "order", "INFY", "--trigger", "1", "--entry", "2", "--stop", "1.5", "--target", "3",
                       "--qty", "10", "--json"))
    assert o["ok"]
    assert isinstance(json.loads(cli("paper", "check", "--demo", "--json")), list)
    assert "pending" in json.loads(cli("paper", "status", "--json"))
