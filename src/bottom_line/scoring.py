"""Score a finished round from the recorded offers. No model involved, so the reveal is exact."""

from __future__ import annotations

from dataclasses import dataclass, field

from .brief import HiddenBrief

DEAL = "deal"
CALLER_WALKED = "caller_walked"
COUNTERPART_WALKED = "counterpart_walked"
OUTCOMES = (DEAL, CALLER_WALKED, COUNTERPART_WALKED)

CALLER = "caller"
COUNTERPART = "counterpart"


@dataclass(frozen=True)
class Offer:
    by: str
    amount: float


@dataclass(frozen=True)
class Result:
    outcome: str
    final: float | None
    opening: float
    limit: float
    left_on_table: float
    captured: float
    tips: list[str] = field(default_factory=list)


def fmt(amount: float) -> str:
    """Format a number for speech: no trailing zeros, no thousands separators."""
    return f"{amount:g}" if abs(amount) < 1e6 else f"{amount:.0f}"


def _moves(offers: list[Offer], by: str) -> int:
    amounts = [o.amount for o in offers if o.by == by]
    return sum(1 for a, b in zip(amounts, amounts[1:]) if a != b)


def score(brief: HiddenBrief, offers: list[Offer], outcome: str, final: float | None) -> Result:
    room = (brief.limit - brief.opening) * brief.direction
    if outcome == DEAL and final is not None:
        gained = (final - brief.opening) * brief.direction
        captured = max(0.0, min(gained / room, 1.0)) if room > 0 else 0.0
        left = max(room - gained, 0.0)
    else:
        final, captured, left = None, 0.0, room

    tips: list[str] = []
    caller_offers = [o.amount for o in offers if o.by == CALLER]
    if not caller_offers:
        tips.append("You never named a number. Whoever names the first number usually sets the range.")
    elif not brief.beyond_limit(caller_offers[0]) and caller_offers[0] != brief.limit:
        tips.append(
            f"Your first ask, {fmt(caller_offers[0])}, was already inside the bottom line. "
            "Open beyond what you expect to get."
        )
    caller_moves, counterpart_moves = _moves(offers, CALLER), _moves(offers, COUNTERPART)
    if caller_moves > counterpart_moves:
        tips.append(
            f"You moved {caller_moves} times and the other side moved {counterpart_moves}. "
            "Trade each concession for one of theirs."
        )
    if outcome == CALLER_WALKED:
        tips.append("You walked away while a deal was still possible.")
    if outcome == DEAL and captured >= 0.9:
        tips.append("You took almost everything that was available.")
    return Result(outcome, final, brief.opening, brief.limit, round(left, 6), captured, tips)


def spoken_debrief(result: Result, unit: str, name: str) -> str:
    """The coach's reveal, built from the computed result."""
    parts = [f"Round over. I'm your coach now. {name}'s bottom line was {fmt(result.limit)} {unit}."]
    if result.outcome == DEAL:
        if result.left_on_table > 0:
            parts.append(
                f"You settled at {fmt(result.final)}, so you left {fmt(result.left_on_table)} on the table "
                f"and captured {round(result.captured * 100)} percent of the room."
            )
        else:
            parts.append(f"You settled at {fmt(result.final)}, which was everything available.")
    elif result.outcome == CALLER_WALKED:
        parts.append(f"You walked away with {fmt(result.left_on_table)} of room still on the table.")
    else:
        parts.append(f"{name} ended the call. There was {fmt(result.left_on_table)} of room you never reached.")
    parts.extend(result.tips)
    parts.append("Say again for a harder rematch, or hang up when you're done.")
    return " ".join(parts)
