"""Agent council plumbing: messages, a peer-to-peer bus, the agent base class and the relation graph.

Every agent can talk to every other agent directly (full mesh). Some pairs also have a typed
relation (feeds, confirms, challenges, vetoes, advises) that says what the link is used for and
how much one agent's view moves the other. Everything is deterministic and recorded in a log so
the website can replay the whole debate.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from itertools import combinations

STANCE_WORDS = [(0.5, "strong yes"), (0.15, "yes"), (-0.15, "neutral"), (-0.5, "no"), (-9, "strong no")]
HORIZONS = ("listing-day", "intraday", "swing", "positional", "long-term")
HORIZON_TEXT = {
    "listing-day": "Listing day (allotment → listing, ~1 week)",
    "intraday": "Intraday (same day)",
    "swing": "Swing: 3–10 trading days",
    "positional": "Positional: 3–8 weeks",
    "long-term": "Long-term: 3–12 months (review monthly)",
}
RELATION_TYPES = {
    "feeds": "data/context deta hai",
    "confirms": "cross-check karta hai",
    "challenges": "sawal uthata hai / counter-view",
    "vetoes": "rule toote to rok sakta hai",
    "advises": "final faisle ko salah deta hai",
    "peer": "zarurat pe seedha pooch sakta hai",
}


def stance_word(x: float) -> str:
    return next(w for t, w in STANCE_WORDS if x >= t)


@dataclass
class Message:
    seq: int
    round: int
    sender: str
    to: str  # agent name or "*" for broadcast
    kind: str  # finding | ask | reply | vote | challenge | concede | veto | decision
    text: str
    target: str | None = None  # symbol / IPO id the message is about
    data: dict = field(default_factory=dict)


@dataclass
class Vote:
    agent: str
    target: str
    stance: float  # -1 … +1
    weight: float
    reason: str
    horizon: str | None = None


class Bus:
    """Point-to-point message log. Agents address each other by name; '*' is a broadcast."""

    def __init__(self):
        self.log: list[Message] = []
        self.round = 0

    def send(self, sender: str, to: str, kind: str, text: str, target: str | None = None, **data) -> Message:
        m = Message(len(self.log) + 1, self.round, sender, to, kind, text, target, data)
        self.log.append(m)
        return m

    def inbox(self, name: str, kind: str | None = None, target: str | None = None) -> list[Message]:
        return [m for m in self.log if m.to in (name, "*") and m.sender != name
                and (kind is None or m.kind == kind) and (target is None or m.target == target)]

    def about(self, target: str) -> list[Message]:
        return [m for m in self.log if m.target == target]

    def dump(self) -> list[dict]:
        return [asdict(m) for m in self.log]


class Agent:
    name = "agent"
    title = "Agent"
    emoji = "🤖"
    role = ""
    inputs: tuple[str, ...] = ()
    base_weight = 1.0
    covers = ("stock",)  # which targets it votes on: stock, ipo

    def __init__(self):
        self.council = None
        self.findings: list[str] = []
        self.answers: dict = {}  # topic -> payload other agents can ask for
        self.trust = 1.0  # learned multiplier from the scorecard

    # wiring -------------------------------------------------------------------
    def bind(self, council):
        self.council = council

    @property
    def bus(self) -> Bus:
        return self.council.bus

    @property
    def weight(self) -> float:
        return round(self.base_weight * self.trust, 3)

    # talking -----------------------------------------------------------------
    def say(self, text: str, to: str = "*", kind: str = "finding", target: str | None = None, **data):
        if kind == "finding" and target is None:
            self.findings.append(text)
        return self.bus.send(self.name, to, kind, text, target, **data)

    def ask(self, peer: str, topic: str, target: str | None = None):
        """Direct peer-to-peer question; the answer is logged as a reply."""
        other = self.council.agents.get(peer)
        q = f"{topic}" + (f" ({target})" if target else "") + "?"
        self.bus.send(self.name, peer, "ask", q, target, topic=topic)
        ans = other.answer(topic, target) if other else None
        if other:
            text = ans if isinstance(ans, str) else (ans or {}).get("text", "data nahi")
            self.bus.send(peer, self.name, "reply", text, target, topic=topic,
                          payload={k: v for k, v in (ans or {}).items() if k != "text"} if isinstance(ans, dict) else {})
        return ans

    def answer(self, topic: str, target: str | None = None):
        val = self.answers.get((topic, target)) or self.answers.get(topic)
        return val if val is not None else {"text": "is par mere paas data nahi"}

    def vote(self, target: str, stance: float, reason: str, horizon: str | None = None, weight: float | None = None):
        stance = max(-1.0, min(1.0, stance))
        v = Vote(self.name, target, round(stance, 3), weight if weight is not None else self.weight, reason, horizon)
        self.council.votes.append(v)
        self.bus.send(self.name, "chief", "vote", f"{stance_word(stance)} ({stance:+.2f}): {reason}", target,
                      stance=v.stance, weight=v.weight, horizon=horizon)
        return v

    # lifecycle (override) ----------------------------------------------------
    def observe(self, ctx):
        """Round 1: read own data, post findings, publish answers for peers."""

    def react(self, ctx):
        """Round 2: read peers (ask / inbox) and vote on targets."""

    def challenge(self, ctx):
        """Round 3: counter-arguments (skeptic) and vetoes (risk)."""

    def info(self) -> dict:
        return {"name": self.name, "title": self.title, "emoji": self.emoji, "role": self.role, "inputs": list(self.inputs),
                "covers": list(self.covers), "base_weight": self.base_weight, "trust": round(self.trust, 3),
                "weight": self.weight, "findings": self.findings[:6]}


# Typed relations. Unlisted pairs are still connected as "peer" (full mesh).
RELATIONS: list[tuple[str, str, str, str]] = [
    ("regime", "chief", "advises", "market ka mood final faisle ka base"),
    ("regime", "risk", "feeds", "RISK-OFF me size aadha / naye long band"),
    ("regime", "listing", "feeds", "weak market me listing gain kam"),
    ("regime", "technical", "feeds", "trend ke saath trade"),
    ("sector", "momentum", "confirms", "stock ka sector bhi lead kar raha?"),
    ("sector", "listing", "feeds", "IPO ka sector hot hai ya thanda"),
    ("sector", "ipo", "feeds", "sector context"),
    ("flows", "regime", "confirms", "FII/DII flow market trend ko support karta hai?"),
    ("flows", "listing", "feeds", "FII selling me listing kamzor"),
    ("flows", "skeptic", "feeds", "smart money bech raha ho to red flag"),
    ("technical", "momentum", "confirms", "chart setup + relative strength"),
    ("technical", "odds", "feeds", "entry/stop/target simulation ke liye"),
    ("technical", "chief", "advises", "short-term setup"),
    ("momentum", "chief", "advises", "kaun sabse strong"),
    ("buzz", "technical", "confirms", "volume breakout ko confirm karta hai"),
    ("buzz", "skeptic", "feeds", "crowded trade ka khatra"),
    ("quant", "technical", "confirms", "kya is stock pe setup ka edge history me tha"),
    ("quant", "chief", "advises", "holding period (kitne din) history se"),
    ("odds", "risk", "feeds", "target-before-stop probability"),
    ("odds", "chief", "advises", "odds"),
    ("ipo", "listing", "feeds", "IPO score, GMP, subscription"),
    ("ipo", "chief", "advises", "IPO score"),
    ("listing", "chief", "advises", "IPO me kitne time ke liye (exit plan)"),
    ("research", "chief", "advises", "news / fundamentals"),
    ("research", "ipo", "feeds", "RHP / fundamentals notes"),
    ("research", "skeptic", "feeds", "negative news"),
    ("coach", "risk", "advises", "aapki galtiyon ke hisaab se size"),
    ("coach", "chief", "advises", "aapke past trades se seekh"),
    ("skeptic", "technical", "challenges", "overextended / weak setup"),
    ("skeptic", "momentum", "challenges", "late entry"),
    ("skeptic", "ipo", "challenges", "GMP hype / SME risk"),
    ("skeptic", "listing", "challenges", "hold plan bahut aggressive?"),
    ("skeptic", "chief", "challenges", "har pick ka counter-view"),
    ("risk", "chief", "vetoes", "hard rules toote to NO"),
    ("risk", "odds", "confirms", "R:R aur position size"),
]


def mesh(names: list[str]) -> list[dict]:
    """Every pair of agents is connected. Typed relations are kept (both directions possible)."""
    typed = {}
    for a, b, t, note in RELATIONS:
        if a in names and b in names:
            typed.setdefault(frozenset((a, b)), []).append({"from": a, "to": b, "type": t, "note": note})
    edges = []
    for a, b in combinations(names, 2):
        rel = typed.get(frozenset((a, b)))
        if rel:
            edges.extend(rel)
        else:
            edges.append({"from": a, "to": b, "type": "peer", "note": RELATION_TYPES["peer"]})
    return edges
