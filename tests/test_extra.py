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
