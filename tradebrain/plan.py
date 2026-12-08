"""Trade plan: SETUP → ENTRY → TARGET → STOP → SIZE → ODDS, checked against the brain's rules."""

from __future__ import annotations

from . import indicators as ind
from . import levels as lv
from . import risk
from . import scanner
from . import timemachine as tm


def build(series, cfg: dict, side: str = "auto", entry: float | None = None, stop: float | None = None,
          target: float | None = None, runs: int = 10000, horizon: int | None = None, lot_size: int = 1) -> dict:
    setup = scanner.analyze(series)
    if "error" in setup:
        raise ValueError(setup["error"])
    if side == "auto":
        side = setup["bias"] if setup["bias"] != "neutral" else "long"
    long = side == "long"
    c, h, l = series.closes, series.highs, series.lows
    a = ind.atr(h, l, c, 14)[-1] or (max(h[-14:]) - min(l[-14:])) / 3
    levels = lv.swing_levels(series)
    entry = float(entry if entry is not None else c[-1])
    notes: list[str] = []

    # STOP: behind the nearest structure, kept between 0.5 and 3 ATR away.
    if stop is None:
        struct = lv.nearest(levels, entry, "support" if long else "resistance")
        if struct:
            raw = struct["price"] - 0.1 * a if long else struct["price"] + 0.1 * a
            dist = abs(entry - raw)
            if 0.5 * a <= dist <= 3 * a:
                stop = raw
                notes.append(f"Stop {'support' if long else 'resistance'} {struct['price']:.2f} के पीछे रखा")
        if stop is None:
            stop = entry - 1.5 * a if long else entry + 1.5 * a
            notes.append("Stop = 1.5 × ATR (पास में साफ़ structure नहीं मिला)")
    stop = float(stop)
    r_per_share = abs(entry - stop)
    min_rr = float(cfg.get("min_reward_risk", 2.0))

    # TARGET: at least min R:R. Flag if a level blocks the path.
    if target is None:
        target = entry + min_rr * r_per_share if long else entry - min_rr * r_per_share
    target = float(target)
    blocker = lv.nearest(levels, entry, "resistance" if long else "support")
    t1 = None
    if blocker and ((long and blocker["price"] < target) or (not long and blocker["price"] > target)):
        t1 = blocker["price"]
        notes.append(f"रास्ते में level {blocker['price']:.2f} है — यहाँ partial profit बुक करें (T1)")
    rr = abs(target - entry) / r_per_share

    size = risk.position_size(cfg, entry, stop, lot_size)
    if horizon is None:
        horizon = 75 if series.interval not in ("1d", "1wk") else 20
    sim = tm.simulate(c, entry, stop, target, horizon=horizon, runs=runs)

    checks = []

    def check(name, ok, msg):
        checks.append({"step": name, "ok": bool(ok), "msg": msg})

    check("SETUP", setup["bias"] == side, f"Scanner bias: {setup['bias']} (score {setup['score']}) — signals: {', '.join(setup['signals']) or 'none'}")
    check("NEWS", None, "News अभी check नहीं हुई — /trader-news चलाएँ (results, block deals, SEBI/RBI news)")
    check("ENTRY", True, f"Entry {entry:.2f} ({side})")
    check("TARGET", rr >= min_rr, f"Target {target:.2f} → R:R {rr:.2f} (min {min_rr})")
    check("STOP", 0.5 * a <= r_per_share <= 3 * a, f"Stop {stop:.2f} = {r_per_share / a:.2f} × ATR")
    check("SIZE", size["qty"] > 0, f"Qty {size['qty']} · max loss {size['max_loss']} · capital used {size['capital_used_pct']}%")
    check("ODDS", sim["expected_r"] >= 0, f"Target hit {sim['p_target'] * 100:.1f}% · Stop hit {sim['p_stop'] * 100:.1f}% · Expected {sim['expected_r']:+.2f}R ({sim['runs']:,} replays)")
    checks[1]["ok"] = None  # unknown until news is reviewed

    hard_fail = [x for x in checks if x["ok"] is False and x["step"] in ("TARGET", "SIZE")]
    soft_fail = [x for x in checks if x["ok"] is False and x["step"] not in ("TARGET", "SIZE")]
    if hard_fail:
        decision = "NO-TRADE"
    elif soft_fail:
        decision = "WAIT"
    else:
        decision = "GO (paper)" if cfg.get("mode", "paper") == "paper" else "GO"

    return {
        "symbol": series.symbol,
        "interval": series.interval,
        "source": series.source,
        "demo": series.is_demo,
        "as_of": series.stamp(series.last),
        "side": side,
        "entry": round(entry, 2),
        "stop": round(stop, 2),
        "target": round(target, 2),
        "t1": round(t1, 2) if t1 else None,
        "atr": round(a, 4),
        "reward_risk": round(rr, 2),
        "size": size,
        "setup": setup,
        "odds": {k: v for k, v in sim.items() if k not in ("fan", "paths")},
        "odds_verdict": tm.verdict(sim),
        "checks": checks,
        "decision": decision,
        "notes": notes,
        "_sim": sim,
        "_levels": levels,
    }
