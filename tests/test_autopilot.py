"""Autopilot: simulated trading days through the same order path paper and live use."""

import json
from datetime import datetime

import pytest

from tradebrain import autopilot as ap
from tradebrain import execution as ex
from tradebrain import paper

IST = ap.IST


def at(hm, day="2026-12-09"):  # a Wednesday
    h, m = map(int, hm.split(":"))
    y, mo, d = map(int, day.split("-"))
    return datetime(y, mo, d, h, m, tzinfo=IST)


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "LOG", tmp_path / "log.jsonl")
    monkeypatch.setattr(ap, "CONTROL", tmp_path / "control.jsonl")
    monkeypatch.setattr(paper, "_path", lambda: tmp_path / "ledger.json")
    monkeypatch.delenv("TRADEBRAIN_LIVE_CONFIRM", raising=False)


def cfg(**auto):
    return {"capital": 100000, "risk_per_trade_pct": 1.0, "max_daily_loss_pct": 3.0, "max_open_positions": 3,
            "min_reward_risk": 2.0, "max_position_pct": 25, "mode": "paper", "market": "IN",
            "autopilot": {"mode": "paper", **auto}}


def council(action="BUY", entry=100.0, stop=98.0, target=104.0, t1=102.0, horizon="swing", sym="AAA", demo=False):
    return {"today": "2026-12-09", "demo": demo, "market": {}, "summary": {"lines": ["test"]},
            "decisions": [{"kind": "stock", "target": sym, "name": sym, "action": action, "horizon": horizon,
                           "horizon_text": horizon, "hold_bars_hint": 5, "qty": 10, "conviction": 0.4, "review_on": "2026-12-16",
                           "plan": {"entry": entry, "stop": stop, "target": target, "t1": t1, "rr": 2.0}}]}


class Market:
    def __init__(self, px):
        self.px = dict(px)

    def __call__(self, symbols):
        return {s: self.px[s] for s in symbols if s in self.px}


def make(c, mkt, res=None, broker=None, state=None):
    state = state or ap.new_state(c)
    sent = []
    brk = broker or ex.PaperBroker(state, mkt, 100000.0)
    deps = ap.Deps(mkt, (lambda: res or council()), brk, lambda subj, text: sent.append((subj, text)))
    return state, deps, sent


def test_paper_trade_entry_breakeven_target():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, sent = make(c, mkt)
    ap.tick(c, st, at("09:20"), deps)                      # council runs, plan sent
    assert st["plan"] and any("plan" in s[0] for s in sent)
    ap.tick(c, st, at("09:25"), deps)                      # rule 9: no entry before 09:30
    assert not st["positions"]
    ap.tick(c, st, at("09:31"), deps)                      # entry: limit just above LTP → fills on paper
    pos = st["positions"][0]
    assert pos["status"] == "pending" and pos["qty"] == 250  # min(risk 1000/2=500, cap 25k/100=250)
    ap.tick(c, st, at("09:32"), deps)
    pos = st["positions"][0]
    assert pos["status"] == "open" and pos["stop_order"]   # stop-loss order is AT THE BROKER right after the fill
    assert st["paper_orders"][pos["stop_order"]]["type"] == "SL"
    mkt.px["AAA"] = 102.5
    ap.tick(c, st, at("10:00"), deps)                      # T1 → stop to breakeven
    assert st["positions"][0]["be_moved"] and st["positions"][0]["stop"] >= st["positions"][0]["entry_price"]
    mkt.px["AAA"] = 104.2
    ap.tick(c, st, at("11:00"), deps)                      # target → exit
    assert not st["positions"]
    t = st["closed"][0]
    assert t["reason"] == "target" and t["pnl"] > 0 and t["mode"] == "paper"
    assert ap.paper_record(st, c)["trades"] == 1


def test_stop_loss_and_two_stops_cooldown():
    c = cfg()
    mkt = Market({"AAA": 100.0, "BBB": 50.0})
    res = council()
    res["decisions"].append(council(sym="BBB", entry=50, stop=49, target=52, t1=51)["decisions"][0])
    st, deps, sent = make(c, mkt, res)
    for hm in ("09:20", "09:31", "09:32"):
        ap.tick(c, st, at(hm), deps)
    assert {p["status"] for p in st["positions"]} == {"open"}
    mkt.px.update(AAA=97.9, BBB=48.9)
    ap.tick(c, st, at("09:40"), deps)
    assert len(st["closed"]) == 2 and all(t["reason"] == "stop" and t["pnl"] < 0 for t in st["closed"])
    assert st["stops_in_row"] == 2 and st["cooldown_until"] == "10:10"   # rule 8
    assert any("break" in s[1] for s in sent)


def test_gap_down_fills_below_stop():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, _ = make(c, mkt)
    for hm in ("09:20", "09:31", "09:32"):
        ap.tick(c, st, at(hm), deps)
    mkt.px["AAA"] = 95.0                                   # gap through the stop: real life fills worse
    ap.tick(c, st, at("09:33"), deps)
    assert st["closed"][0]["exit"] == 95.0


def test_daily_loss_limit_blocks_entries():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, sent = make(c, mkt)
    ap.tick(c, st, at("09:20"), deps)
    st["realized_today"] = -3000.0
    ap.tick(c, st, at("09:31"), deps)
    assert st["halted"] and not st["positions"] and any("Daily loss" in s[0] for s in sent)


def test_chase_and_rr_skip():
    c, mkt = cfg(), Market({"AAA": 101.5})                 # 1.5% above plan entry
    st, deps, sent = make(c, mkt)
    ap.tick(c, st, at("09:20"), deps)
    ap.tick(c, st, at("09:31"), deps)
    assert not st["positions"] and "AAA" in st["attempted_today"]


def test_entry_timeout_cancels():
    c, mkt = cfg(entry_timeout_min=20), Market({"AAA": 100.0})
    st, deps, _ = make(c, mkt)
    ap.tick(c, st, at("09:20"), deps)
    mkt.px["AAA"] = 100.0
    deps.broker.place = (lambda *a, _p=deps.broker.place, **k: _p(a[0], a[1], a[2], a[3], 1.0, *a[5:], **k))  # unfillable limit
    ap.tick(c, st, at("09:31"), deps)
    assert st["positions"][0]["status"] == "pending"
    ap.tick(c, st, at("09:52"), deps)
    assert not st["positions"]


def test_mis_square_off():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, _ = make(c, mkt, council(horizon="intraday"))
    for hm in ("09:20", "09:31", "09:32"):
        ap.tick(c, st, at(hm), deps)
    assert st["positions"][0]["product"] == "MIS"
    mkt.px["AAA"] = 101.0
    ap.tick(c, st, at("15:10"), deps)
    assert st["closed"][0]["reason"].startswith("square-off")


def test_swing_stop_replaced_next_day_and_time_exit():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, _ = make(c, mkt)
    for hm in ("09:20", "09:31", "09:32"):
        ap.tick(c, st, at(hm), deps)
    old = st["positions"][0]["stop_order"]
    st["paper_orders"][old]["status"] = "CANCELLED"         # DAY order expired overnight
    ap.tick(c, st, at("09:16", "2026-12-10"), deps)
    assert st["positions"][0]["stop_order"] != old         # protected again
    ap.tick(c, st, at("15:00", "2026-12-16"), deps)         # 5 trading days held
    assert st["closed"][0]["reason"].startswith("time exit")


def test_kill_and_flatten_commands():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, _ = make(c, mkt)
    for hm in ("09:20", "09:31", "09:32"):
        ap.tick(c, st, at(hm), deps)
    assert "Kill" in ap.command(st, c, "/kill", deps) and st["killed"]
    ap.command(st, c, "/flatten", deps)
    ap.tick(c, st, at("10:00"), deps)
    assert st["closed"][0]["reason"].startswith("flatten")
    ap.queue_command("resume")
    ap.apply_queued(st, c, deps)
    assert not st["killed"]


def test_council_failure_means_no_entries():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, sent = make(c, mkt)
    deps.council_fn = lambda: (_ for _ in ()).throw(RuntimeError("yahoo down"))
    ap.tick(c, st, at("09:20"), deps)
    ap.tick(c, st, at("09:31"), deps)
    assert st["plan"] is None and not st["positions"] and any("nahi chal" in s[0] for s in sent)


def test_suggest_mode_places_nothing():
    c, mkt = cfg(mode="suggest"), Market({"AAA": 100.0})
    st, deps, sent = make(c, mkt)
    deps.broker = None
    for hm in ("09:20", "09:31", "09:40"):
        ap.tick(c, st, at(hm), deps)
    assert not st["positions"]
    zone = [s for s in sent if "entry zone" in s[0]]
    assert len(zone) == 1 and "~250 sh" in zone[0][1]       # told once, with quantity and amount


def test_weekend_and_holiday_idle():
    c, mkt = cfg(holidays=["2026-12-09"]), Market({"AAA": 100.0})
    st, deps, sent = make(c, mkt)
    ap.tick(c, st, at("10:00"), deps)
    ap.tick(c, st, at("10:00", "2026-12-12"), deps)         # Saturday
    assert st["plan"] is None and not sent


class LiveOK(ex.PaperBroker):
    name, live = "kite", True

    def check_session(self):
        return True, "ok"


def test_live_gates(monkeypatch):
    c = cfg(mode="live", broker="kite")
    st = ap.new_state(c)
    brk = LiveOK(st, Market({}), 0)
    why = ap.live_gates(c, st, brk)
    assert len(why) == 3                                   # brain mode, paper record, env confirm
    c["mode"] = "live"
    st["closed"] = [{"mode": "paper", "pnl": 50.0}] * 30
    monkeypatch.setenv("TRADEBRAIN_LIVE_CONFIRM", "YES")
    assert ap.live_gates(c, st, brk) == []
    st["closed"] = [{"mode": "paper", "pnl": -5.0}] * 30
    assert any("expectancy" in w for w in ap.live_gates(c, st, brk))


def test_live_falls_back_to_paper_until_gates_pass():
    c, mkt = cfg(mode="live", broker="kite"), Market({"AAA": 100.0})
    st, deps, sent = make(c, mkt)
    ap.tick(c, st, at("09:20"), deps)
    assert ap.effective_mode(c, st, deps) == "paper"
    assert any("Live trading band" in s[0] for s in sent)


def test_kite_order_form(monkeypatch):
    calls = []
    monkeypatch.setenv("KITE_API_KEY", "k")
    monkeypatch.setenv("KITE_ACCESS_TOKEN", "t")
    monkeypatch.setattr(ex, "_request", lambda m, url, h, form=None, body=None: calls.append((m, url, form)) or
                        {"status": "success", "data": {"order_id": "123"}})
    oid = ex.KiteBroker().place("RELIANCE", "SELL", 5, "SL", 1234.567, trigger=1240.02, product="CNC")
    m, url, form = calls[0]
    assert oid == "123" and m == "POST" and url.endswith("/orders/regular")
    assert form["tradingsymbol"] == "RELIANCE" and form["order_type"] == "SL" and form["price"] == 1234.55
    assert form["trigger_price"] == 1240.0 and form["exchange"] == "NSE" and "MARKET" not in json.dumps(form)


def test_login_callback_rejects_other_account(monkeypatch):
    from tradebrain import server
    from tradebrain.data import DataError

    monkeypatch.setenv("KITE_USER_ID", "AB1234")
    monkeypatch.setattr(server.bk, "kite_create_token", lambda code: "tok")
    monkeypatch.setattr(server, "_profile_id", lambda p, t: "ZZ9999")
    saved = []
    monkeypatch.setattr(server.bk, "save_token", lambda p, t: saved.append(t))
    with pytest.raises(DataError):
        server.accept_login("kite", "req")
    monkeypatch.setattr(server, "_profile_id", lambda p, t: "ab1234")
    assert "✓" in server.accept_login("kite", "req") and saved == ["tok"]


def test_token_store_fallback(tmp_path, monkeypatch):
    from tradebrain import broker as bk

    monkeypatch.setattr(bk, "TOKEN_FILE", tmp_path / "tokens.json")
    monkeypatch.delenv("KITE_ACCESS_TOKEN", raising=False)
    assert bk.secret("KITE_ACCESS_TOKEN") is None
    bk.save_token("kite", "abc")
    assert bk.secret("KITE_ACCESS_TOKEN") == "abc"


def test_stranded_live_positions_alert():
    c, mkt = cfg(mode="live", broker="kite"), Market({"AAA": 100.0})
    st, deps, sent = make(c, mkt)
    st["positions"].append({"symbol": "AAA", "mode": "live", "status": "open"})
    ap.tick(c, st, at("09:16"), deps)
    assert ap.effective_mode(c, st, deps) == "paper"
    assert any("bina engine" in s[0] for s in sent)


class Scripted(ex.PaperBroker):
    """Paper broker whose next order status can be forced (partial fills, broker quirks)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.force = {}
        self.fail_symbols = set()

    def place(self, symbol, *a, **k):
        if symbol in self.fail_symbols:
            raise ex.DataError("broker rejected")
        return super().place(symbol, *a, **k)

    def order(self, oid):
        if oid in self.force:
            return dict(self.force[oid])
        return super().order(oid)

    def cancel(self, oid):
        super().cancel(oid)


def scripted(c, mkt, res=None, live=False):
    st = ap.new_state(c)
    brk = Scripted(st, mkt, 100000.0)
    if live:
        brk.name, brk.live = "kite", True
        brk.check_session = lambda: (True, "ok")
    return make(c, mkt, res, brk, st)


def test_partial_entry_fill_gets_a_stop():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, sent = scripted(c, mkt)
    ap.tick(c, st, at("09:20"), deps)
    ap.tick(c, st, at("09:31"), deps)
    oid = st["positions"][0]["entry_order"]
    deps.broker.force[oid] = {"status": "CANCELLED", "filled": 40, "avg_price": 100.05}
    ap.tick(c, st, at("09:32"), deps)
    pos = st["positions"][0]
    assert pos["status"] == "open" and pos["qty"] == 40 and pos["stop_order"]
    assert st["paper_orders"][pos["stop_order"]]["qty"] == 40


def test_entry_order_failure_does_not_stop_others():
    c, mkt = cfg(), Market({"AAA": 100.0, "BBB": 50.0})
    res = council()
    res["decisions"].append(council(sym="BBB", entry=50, stop=49, target=52, t1=51)["decisions"][0])
    st, deps, _ = scripted(c, mkt, res)
    deps.broker.fail_symbols = {"AAA"}
    ap.tick(c, st, at("09:20"), deps)
    ap.tick(c, st, at("09:31"), deps)
    assert [p["symbol"] for p in st["positions"]] == ["BBB"] and "AAA" in st["attempted_today"]


def test_pick_without_entry_is_ignored():
    c, mkt = cfg(), Market({"AAA": 100.0})
    res = council()
    res["decisions"][0]["plan"]["entry"] = None
    st, deps, _ = scripted(c, mkt, res)
    ap.tick(c, st, at("09:20"), deps)
    ap.tick(c, st, at("09:31"), deps)
    assert not st["positions"]


def test_exit_without_avg_price_and_partial_exit_never_oversells():
    c, mkt = cfg(), Market({"AAA": 100.0})
    st, deps, _ = scripted(c, mkt)
    for hm in ("09:20", "09:31", "09:32"):
        ap.tick(c, st, at(hm), deps)
    mkt.px["AAA"] = 104.5
    deps.broker.place = (lambda sym, side, qty, ot, price, *a, _p=deps.broker.place, **k:
                         _p(sym, side, qty, ot, 999.0 if side == "SELL" and ot == "LIMIT" else price, *a, **k))  # exit won't fill
    ap.tick(c, st, at("11:00"), deps)
    pos = st["positions"][0]
    assert pos["status"] == "exiting"
    deps.broker.force[pos["exit_order"]] = {"status": "CANCELLED", "filled": 100, "avg_price": 104.4}
    ap.tick(c, st, at("11:04"), deps)                       # retry: sells only the 150 still held
    pos = st["positions"][0]
    assert pos["qty"] == 150 and st["paper_orders"][pos["exit_order"]]["qty"] == 150
    assert st["closed"][0]["qty"] == 100
    deps.broker.force[pos["exit_order"]] = {"status": "COMPLETE", "filled": 150, "avg_price": None}
    ap.tick(c, st, at("11:05"), deps)                       # no avg price from broker: falls back to the limit
    assert not st["positions"] and sum(t["qty"] for t in st["closed"]) == 250


def test_flatten_reaches_live_positions_while_gates_closed():
    c, mkt = cfg(mode="live", broker="kite"), Market({"AAA": 100.0})
    st, deps, _ = scripted(c, mkt, live=True)
    st["plan"] = ap.plan_from_council(council())
    st["date"] = "2026-12-09"
    st["positions"].append({"id": "x", "symbol": "AAA", "mode": "live", "broker": "kite", "qty": 10, "product": "CNC",
                            "horizon": "swing", "hold_days": 5, "plan_entry": 100, "limit": 100, "stop": 98.0, "target": 104.0,
                            "t1": 102.0, "status": "open", "entry_order": None, "entry_price": 100.0, "initial_stop": 98.0,
                            "stop_order": deps.broker.place("AAA", "SELL", 10, "SL", 97.5, trigger=98.0),
                            "exit_order": None, "be_moved": False, "opened": "2026-12-09", "opened_at": "2026-12-09T09:31:00"})
    ap.command(st, c, "/flatten", deps)                     # kill switch makes the gates fail…
    assert ap.effective_mode(c, st, deps) == "paper"
    ap.tick(c, st, at("10:00"), deps)                       # …but the live book is still managed and sold
    assert st["closed"] and st["closed"][0]["reason"].startswith("flatten")
    assert not any(o["side"] == "BUY" for o in st["paper_orders"].values())   # and no new entries


def test_server_key_non_ascii_is_403():
    from tradebrain import server

    h = server.Handler.__new__(server.Handler)
    import os
    os.environ["TRADEBRAIN_WEB_KEY"] = "k" * 20
    try:
        assert h._authed({"key": ["é"]}) is False and h._authed({"key": ["k" * 20]}) is True
    finally:
        del os.environ["TRADEBRAIN_WEB_KEY"]
