"""The scenario the caller describes, and the hidden brief the counterpart plays from."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

TEMPERAMENTS = (
    "warm but immovable",
    "brisk and impatient",
    "friendly at first, then suddenly cold",
)
PRESSURE_TACTICS = (
    "another strong candidate for the same deal",
    "a budget freeze that starts next week",
    "needing an answer before the end of this call",
)


@dataclass(frozen=True)
class Scenario:
    """What the caller is negotiating, in their own units."""

    subject: str
    counterpart: str
    unit: str
    current_offer: float
    target: float

    @property
    def direction(self) -> int:
        """+1 when the caller wants a higher number (salary), -1 when lower (rent)."""
        return 1 if self.target >= self.current_offer else -1


@dataclass(frozen=True)
class HiddenBrief:
    """What the counterpart knows and the caller does not."""

    opening: float
    limit: float
    direction: int
    temperament: str
    pressure: str
    difficulty: int

    def beyond_limit(self, amount: float) -> bool:
        return (amount - self.limit) * self.direction > 1e-9


def _step(gap: float) -> float:
    """A rounding step one order of magnitude below the gap, so limits sound natural."""
    return 10 ** (math.floor(math.log10(gap)) - 1)


def build_brief(scenario: Scenario, rng: random.Random, difficulty: int = 0) -> HiddenBrief:
    """Place the hidden limit between 70% and 130% of the gap the caller asked for.

    Sometimes the caller's target is out of reach, and sometimes there is more room
    than they asked for. Each level of difficulty takes 10% off the room, up to 30%.
    """
    gap = abs(scenario.target - scenario.current_offer)
    if gap == 0:
        gap = abs(scenario.current_offer) * 0.1 or 1.0
    difficulty = max(0, min(difficulty, 3))
    room = gap * rng.uniform(0.7, 1.3) * (1 - 0.1 * difficulty)
    step = _step(gap)
    room = max(step, round(room / step) * step)
    limit = round(scenario.current_offer + scenario.direction * room, 6)
    return HiddenBrief(
        opening=scenario.current_offer,
        limit=limit,
        direction=scenario.direction,
        temperament=rng.choice(TEMPERAMENTS),
        pressure=rng.choice(PRESSURE_TACTICS),
        difficulty=difficulty,
    )
