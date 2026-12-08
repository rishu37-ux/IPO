"""Load the brain's configuration.

`brain/config.json` holds shared defaults (committed). `brain/config.local.json`
holds your personal values such as capital (git-ignored), and overrides the defaults.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(os.environ.get("TRADEBRAIN_ROOT", Path(__file__).resolve().parent.parent))
BRAIN = ROOT / "brain"
JOURNAL = Path(os.environ.get("TRADEBRAIN_JOURNAL", ROOT / "journal"))

DEFAULTS: dict = {
    "market": "IN",
    "currency": "INR",
    "capital": 100000,
    "risk_per_trade_pct": 1.0,
    "max_daily_loss_pct": 3.0,
    "max_open_positions": 3,
    "min_reward_risk": 2.0,
    "allow_leverage": False,
    "mode": "paper",
    "default_interval": "5m",
    "default_range": "5d",
    "charges": "india_intraday",
    "watchlist": [],
}


def _read(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load() -> dict:
    cfg = dict(DEFAULTS)
    cfg.update(_read(BRAIN / "config.json"))
    cfg.update(_read(BRAIN / "config.local.json"))
    return cfg


def save_local(updates: dict) -> Path:
    """Write personal overrides to brain/config.local.json."""
    path = BRAIN / "config.local.json"
    data = _read(path)
    data.update(updates)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def currency_symbol(cfg: dict) -> str:
    return {"INR": "₹", "USD": "$"}.get(cfg.get("currency", "INR"), cfg.get("currency", ""))
