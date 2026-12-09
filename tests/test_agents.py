"""Tests for the agents council (peer-to-peer debate, decisions, horizons, risk vetoes, learning, publishing)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tradebrain import config, data  # noqa: E402
from tradebrain.agents import council, core  # noqa: E402

TODAY = "2026-12-09"
HORIZONS = set(core.HORIZONS)


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(council, "RESEARCH", tmp_path / "research.json")
    monkeypatch.setattr(council, "JOURNAL", tmp_path)
    monkeypatch.setattr(council.paper, "_path", lambda: tmp_path / "paper.json")
    monkeypatch.setattr(council.journal, "read_all", lambda include_paper=True: [])


def _get(sym, iv):
    return data.get_series(sym, iv, "2y", "demo", "IN")


# Pinned so these demo-data scenarios don't change when the default watchlist in
# brain/config.json is edited (demo series are seeded by symbol name).
TEST_WATCHLIST = ["RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "SBIN", "TATAMOTORS", "BHARTIARTL", "NIFTY", "BANKNIFTY"]


def _cfg(**kw):
    cfg = config.load()
    cfg["watchlist"] = list(TEST_WATCHLIST)
    cfg.update(kw)
    return cfg


def _run(cfg=None, **kw):
    kw.setdefault("record", False)
    return council.run(cfg or _cfg(), _get, today=TODAY, **kw)


def test_full_mesh_and_typed_relations():
    names = council.ORDER
    edges = core.mesh(names)
    pairs = {frozenset((e["from"], e["to"])) for e in edges}
    assert len(pairs) == len(names) * (len(names) - 1) // 2  # every agent connected to every other
    assert {e["type"] for e in edges} >= {"feeds", "confirms", "challenges", "vetoes", "advises", "peer"}
    for a, b, _, _ in core.RELATIONS:
        assert a in names and b in names


def test_council_runs_and_decides():
    res = _run()
    assert len(res["agents"]) == 15
    kinds = {m["kind"] for m in res["messages"]}
    assert {"finding", "ask", "reply", "vote", "challenge", "decision"} <= kinds
    # peer-to-peer: every ask gets a reply from the asked agent
    asks = [m for m in res["messages"] if m["kind"] == "ask"]
    assert asks
    for a in asks:
        assert any(r["kind"] == "reply" and r["sender"] == a["to"] and r["to"] == a["sender"] and r["seq"] > a["seq"]
                   for r in res["messages"])
    ipos = [d for d in res["decisions"] if d["kind"] == "ipo"]
    stocks = [d for d in res["decisions"] if d["kind"] == "stock"]
    assert ipos and stocks
    for d in res["decisions"]:
        assert d["horizon"] in HORIZONS and d["horizon_text"]
        assert -1 <= d["conviction"] <= 1 and 0 <= d["confidence"] <= 100
        assert d["votes"]
    for d in ipos:
        assert d["action"] in council.IPO_ACTIONS and d["exit_plan"]
    for d in stocks:
        assert d["action"] in council.STOCK_ACTIONS
        if d["action"] == "BUY":
            assert d["plan"] and d["plan"]["stop"] < d["plan"]["entry"] < d["plan"]["target"]
    s = res["summary"]
    assert abs(s["allocation"]["stocks_pct"] + s["allocation"]["ipo_pct"] + s["allocation"]["cash_pct"] - 100) < 0.2
    assert s["allocation"]["cash_pct"] >= s["allocation"]["cash_floor_pct"] - 0.1
    assert any("DEMO" in ln for ln in s["lines"])
    assert res["demo"] is True


def test_ipo_lots_and_dates_in_calendar():
    res = _run()
    green = next(d for d in res["decisions"] if d["target"] == "sample-green-energy")
    assert green["action"].startswith("APPLY")
    assert "1 lot" in green["lots"]
    assert green["horizon"] == "listing-day"
    assert any(r["target"] == green["name"] and r["date"] == "2026-12-12" for r in res["summary"]["reviews"])


def test_research_note_moves_the_call(tmp_path):
    base = next(d for d in _run()["decisions"] if d["target"] == "HDFCBANK")
    council.add_note("HDFCBANK", "bearish", "weak results", tag="results", today=TODAY)
    after = next(d for d in _run()["decisions"] if d["target"] == "HDFCBANK")
    assert after["conviction"] < base["conviction"]
    assert any(v["agent"] == "research" and v["stance"] < 0 for v in after["votes"])
    with pytest.raises(ValueError):
        council.add_note("X", "moon", "nope")


def test_risk_vetoes():
    # max 0 open positions → every BUY must be vetoed to WATCH
    res = _run(_cfg(max_open_positions=0))
    assert not [d for d in res["decisions"] if d["action"] == "BUY"]
    assert any(d.get("vetoed") and "rule 6" in d["vetoed"] for d in res["decisions"])
    assert any(m["kind"] == "veto" for m in res["messages"])
    # tiny capital → IPO application too large → SKIP with reason
    res = _run(_cfg(capital=20000))
    green = next(d for d in res["decisions"] if d["target"] == "sample-green-energy")
    assert green["action"] == "SKIP" and "30%" in green["vetoed"]


def test_position_cap_and_private_fields():
    res = _run(_cfg(max_position_pct=10))
    for d in res["decisions"]:
        if d["action"] == "BUY" and d.get("plan"):
            assert d["qty"] * d["plan"]["entry"] <= 0.1 * 100000 + 1e-6
    pub = council.sanitize(res)
    for d in pub["decisions"]:
        assert "qty" not in d and "max_loss" not in d
        if d.get("plan"):
            assert "qty" not in d["plan"] and "max_loss" not in d["plan"]
    blob = json.dumps(pub)  # nothing private anywhere, message payloads included
    for k in council.PRIVATE_KEYS:
        assert f'"{k}"' not in blob


def test_scorecard_trust():
    hist = [{"date": "2026-11-01", "kind": "stock", "target": "AAA", "price": 100, "stances": {"technical": 0.5, "momentum": -0.5}}
            for _ in range(10)]
    sc = council.scorecard(hist, {"AAA": 110}, TODAY)
    assert sc["checked_calls"] == 10
    assert sc["agents"]["technical"]["hit_rate"] == 100 and sc["agents"]["technical"]["trust"] == 1.2
    assert sc["agents"]["momentum"]["hit_rate"] == 0 and sc["agents"]["momentum"]["trust"] == 0.8
    # too recent → not checked
    assert council.scorecard([dict(hist[0], date=TODAY)], {"AAA": 110}, TODAY)["checked_calls"] == 0


def test_trust_changes_weight():
    res = council.Council(council.Context(_cfg(), _get, TODAY), trust={"technical": 1.2})
    assert res.agents["technical"].weight == pytest.approx(1.2 * res.agents["technical"].base_weight)


def test_explain_and_graph_text():
    res = _run()
    txt = council.explain(res, "green energy")
    assert "Sample Green Energy" in txt and "[vote]" in txt
    assert "Options" in council.explain(res, "zzz-nothing")
    g = council.graph_text(res)
    assert "full mesh" in g and "vetoes" in g


def test_bad_agent_does_not_stop_council(monkeypatch):
    def boom(self, ctx):
        raise RuntimeError("boom")

    monkeypatch.setattr(council.roster.BuzzAgent, "observe", boom)
    res = _run()
    assert any("buzz.observe" in e for e in res["errors"])
    assert res["decisions"]


def test_cli_agents(tmp_path):
    env = dict(os.environ, TRADEBRAIN_JOURNAL=str(tmp_path), TRADEBRAIN_RESEARCH=str(tmp_path / "r.json"))
    run = lambda *a: subprocess.run([sys.executable, "-m", "tradebrain", "agents", *a], cwd=ROOT, env=env,
                                    capture_output=True, text=True)
    out = run("run", "--demo", "--today", TODAY, "--no-quant")
    assert out.returncode == 0, out.stderr
    assert "CHIEF ADVISOR" in out.stdout and "DEMO" in out.stdout
    out = run("publish", "--demo", "--today", TODAY, "--no-quant", "--out", str(tmp_path / "a.json"))
    assert out.returncode == 0, out.stderr
    pub = json.loads((tmp_path / "a.json").read_text())
    assert pub["demo"] and len(pub["agents"]) == 15 and pub["relations"]
    out = run("note", "TCS", "--sentiment", "neutral", "--text", "inline results")
    assert out.returncode == 0 and json.loads((tmp_path / "r.json").read_text())["notes"][0]["target"] == "TCS"
    assert not (tmp_path / "agents_history.json").exists()  # demo runs are never recorded
