"""Trade journal + learning loop. Lessons go into brain/lessons.md so every skill reads them."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .config import BRAIN, JOURNAL


def _path() -> Path:
    return JOURNAL / "trades.jsonl"


def add(entry: dict) -> dict:
    entry = dict(entry)
    entry.setdefault("date", datetime.now().strftime("%Y-%m-%d"))
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def read_all(include_paper: bool = True) -> list[dict]:
    rows = []
    p = _path()
    if p.exists():
        rows += [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    if include_paper:
        ledger = JOURNAL / "paper-ledger.json"
        if ledger.exists():
            for t in json.loads(ledger.read_text(encoding="utf-8")).get("closed", []):
                rows.append({"date": t["exit_time"][:10], "symbol": t["symbol"], "side": t["side"], "setup": t.get("setup", ""),
                             "pnl": t["pnl"], "r": t.get("r"), "mode": "paper", "reason": t.get("reason")})
    return rows


def stats(rows: list[dict]) -> dict:
    if not rows:
        return {"trades": 0}
    pnl = [float(r.get("pnl", 0)) for r in rows]
    wins = [x for x in pnl if x > 0]
    losses = [x for x in pnl if x <= 0]
    rs = [float(r["r"]) for r in rows if r.get("r") is not None]
    by_setup = defaultdict(list)
    for r in rows:
        by_setup[r.get("setup") or "unlabelled"].append(float(r.get("pnl", 0)))
    eq, peak, max_dd = 0.0, 0.0, 0.0
    for x in pnl:
        eq += x
        peak = max(peak, eq)
        max_dd = min(max_dd, eq - peak)
    streak = worst_streak = 0
    for x in pnl:
        streak = streak + 1 if x <= 0 else 0
        worst_streak = max(worst_streak, streak)
    mistakes = defaultdict(int)
    for r in rows:
        for m in r.get("mistakes", []) or []:
            mistakes[m] += 1
    return {
        "trades": len(rows),
        "net_pnl": round(sum(pnl), 2),
        "win_rate": round(len(wins) / len(pnl) * 100, 1),
        "avg_win": round(sum(wins) / len(wins), 2) if wins else 0,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else 0,
        "profit_factor": round(sum(wins) / abs(sum(losses)), 2) if losses and sum(losses) else None,
        "avg_r": round(sum(rs) / len(rs), 2) if rs else None,
        "max_drawdown": round(max_dd, 2),
        "worst_losing_streak": worst_streak,
        "by_setup": {k: {"trades": len(v), "net": round(sum(v), 2), "win_rate": round(sum(1 for x in v if x > 0) / len(v) * 100, 1)}
                     for k, v in sorted(by_setup.items(), key=lambda kv: -sum(kv[1]))},
        "top_mistakes": dict(sorted(mistakes.items(), key=lambda kv: -kv[1])[:5]),
    }


def add_lesson(text: str, tag: str = "general") -> Path:
    p = BRAIN / "lessons.md"
    line = f"- {datetime.now().strftime('%Y-%m-%d')} [{tag}] {text.strip()}\n"
    with p.open("a", encoding="utf-8") as f:
        f.write(line)
    return p
