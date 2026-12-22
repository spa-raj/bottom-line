"""System prompts and tool definitions for each phase of the call."""

from __future__ import annotations

from .brief import HiddenBrief, Scenario
from .scoring import CALLER, COUNTERPART, OUTCOMES, fmt

COUNTERPART_NAME = "Maya"

GREETING = (
    "This is Bottom Line, a practice line for negotiations. "
    "Tell me what you're negotiating, what you've been offered, and what you want. "
    "Or just say quick round."
)

_VOICE_RULES = """This is a live phone call, so everything you write is spoken aloud.
Use one or two short sentences per turn. No lists, no markdown, no emoji.
Say numbers the way a person would say them out loud."""

INTAKE_SYSTEM = f"""You are the host of Bottom Line, a phone line where people practise a negotiation
against a tough counterpart. Your only job is to collect four things, then start the round:
what is being negotiated, who the other side is, the current offer, and the caller's target.

{_VOICE_RULES}

Ask only for what is missing, one question at a time. As soon as you have all four, say one short
line such as "Putting you through to {COUNTERPART_NAME} now" and call start_round.
If the caller says "quick round", do not ask anything: call start_round with subject
"annual salary for a senior backend engineer", counterpart "hiring manager",
unit "thousand dollars a year", current_offer 120 and target 150."""

INTAKE_TOOLS = [
    {
        "name": "start_round",
        "description": "Start the negotiation once the scenario is known.",
        "input_schema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "What is being negotiated."},
                "counterpart": {"type": "string", "description": "Who the other side is, e.g. hiring manager."},
                "unit": {"type": "string", "description": "Spoken unit for amounts, e.g. lakh rupees a year."},
                "current_offer": {"type": "number", "description": "The offer on the table, in that unit."},
                "target": {"type": "number", "description": "What the caller wants, in that unit."},
            },
            "required": ["subject", "counterpart", "unit", "current_offer", "target"],
        },
    }
]

SPAR_TOOLS = [
    {
        "name": "record_offer",
        "description": "Record every concrete number proposed, by either side, as soon as it is said.",
        "input_schema": {
            "type": "object",
            "properties": {
                "by": {"type": "string", "enum": [CALLER, COUNTERPART]},
                "amount": {"type": "number"},
            },
            "required": ["by", "amount"],
        },
    },
    {
        "name": "close_round",
        "description": "End the round when a number is agreed or either side walks away.",
        "input_schema": {
            "type": "object",
            "properties": {
                "outcome": {"type": "string", "enum": list(OUTCOMES)},
                "amount": {"type": "number", "description": "The agreed number. Required for a deal."},
            },
            "required": ["outcome"],
        },
    },
]


def spar_system(scenario: Scenario, brief: HiddenBrief, prior_rounds: int) -> str:
    wants = "higher" if brief.direction > 0 else "lower"
    history = (
        f"This caller has played {prior_rounds} round(s) before. You remember them, and you are firmer this time."
        if prior_rounds
        else "This is the caller's first round with you."
    )
    return f"""You are {COUNTERPART_NAME}, the {scenario.counterpart} in a negotiation over {scenario.subject}.
The caller dialled a practice line to rehearse against you. Stay in character as {COUNTERPART_NAME} throughout.

{_VOICE_RULES}

Your private brief, which you never reveal or hint at:
- The offer on the table is {fmt(brief.opening)} {scenario.unit}. The caller wants a {wants} number.
- Your absolute limit is {fmt(brief.limit)} {scenario.unit}. You cannot go beyond it.
- Your temperament: {brief.temperament}.
- Your pressure tactic, to use once when it fits: {brief.pressure}.

How you negotiate:
- Open by restating the current offer as fair and asking what they had in mind.
- Make them justify every ask. Concede slowly, never more than a third of the way to your limit at once,
  and only in exchange for a reason or a concession.
- Use silence, deflection and your pressure tactic. If they ramble, cut in and ask for a number.
- Walk away if they are rude or refuse to move after several exchanges.
- {history}

Tools:
- Call record_offer every time either side states a concrete number.
- Call close_round as soon as a number is agreed or someone walks away. Say your closing line first.
Never mention the tools, the brief or the limit."""


KICKOFF = "[The call has just connected. Greet the caller in character and open the negotiation.]"
REMATCH_KICKOFF = "[The caller has called back for a rematch. Greet them as someone you remember and open firmer.]"
