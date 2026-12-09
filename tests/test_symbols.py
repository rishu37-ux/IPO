"""Retired NSE tickers resolve to their new symbol, and one bad symbol doesn't stop a multi-symbol command."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tradebrain import cli, data  # noqa: E402


def test_tatamotors_resolves_to_tmpv(monkeypatch, capsys):
    seen = []

    def fake_fetch(symbol, interval="1d", range_="6mo", timeout=15):
        seen.append(symbol)
        return data.demo_series(symbol, interval)

    monkeypatch.setattr(data, "fetch_yahoo", fake_fetch)
    data.get_series("TATAMOTORS", "1d", "6mo", "auto", "IN")
    assert seen == ["TMPV.NS"]
    assert "TMPV" in capsys.readouterr().err


def test_rename_skips_demo_and_us():
    assert data.get_series("TATAMOTORS", "1d", source="demo").symbol == "TATAMOTORS"
    assert data.resolve_renamed("TATAMOTORS", "US") == "TATAMOTORS"


def test_scan_skips_failed_symbol(monkeypatch, capsys):
    def fake_fetch(symbol, interval="1d", range_="6mo", timeout=15):
        if symbol == "BADSYM.NS":
            raise data.DataError(f"Yahoo fetch failed for {symbol}: HTTP Error 404: Not Found")
        return data.demo_series(symbol, interval)

    monkeypatch.setattr(data, "fetch_yahoo", fake_fetch)
    monkeypatch.setattr(sys, "argv", ["tradebrain", "scan", "RELIANCE", "BADSYM", "SBIN", "--interval", "1d"])
    cli.main()
    out, err = capsys.readouterr()
    assert "RELIANCE" in out and "SBIN" in out and "BADSYM" not in out
    assert "BADSYM" in err


def test_scan_all_failed_exits(monkeypatch):
    def fake_fetch(symbol, interval="1d", range_="6mo", timeout=15):
        raise data.DataError("offline")

    monkeypatch.setattr(data, "fetch_yahoo", fake_fetch)
    monkeypatch.setattr(sys, "argv", ["tradebrain", "scan", "RELIANCE", "SBIN", "--interval", "1d"])
    with pytest.raises(SystemExit):
        cli.main()
