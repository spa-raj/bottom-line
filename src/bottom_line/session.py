"""One phone call: intake, the sparring round, and the coach's debrief."""

from __future__ import annotations

import random
from enum import Enum
from typing import Any, AsyncIterator

from . import prompts, relay
from .brief import HiddenBrief, Scenario, build_brief
from .config import Settings
from .llm import LLM, ToolCall, Turn
from .scoring import COUNTERPART, DEAL, OUTCOMES, Offer, Result, fmt, score, spoken_debrief
from .store import Store

MAX_STEPS = 4
_REMATCH_WORDS = ("again", "rematch", "another", "harder", "yes", "sure")


class Phase(str, Enum):
    INTAKE = "intake"
    SPAR = "spar"
    DEBRIEF = "debrief"


class CallSession:
    def __init__(
        self,
        *,
        llm: LLM,
        store: Store,
        settings: Settings,
        caller: str,
        rng: random.Random | None = None,
    ):
        self.llm = llm
        self.store = store
        self.settings = settings
        self.caller = caller
        self.rng = rng or random.Random()
        self.phase = Phase.INTAKE
        self.messages: list[dict[str, Any]] = []
        self.scenario: Scenario | None = None
        self.brief: HiddenBrief | None = None
        self.offers: list[Offer] = []
        self.result: Result | None = None
        self.prior_rounds = store.rounds_played(caller)
        self.rounds_this_call = 0
        self._pending = ""

    # --- entry points called by the WebSocket handler -------------------------------------

    async def on_prompt(self, text: str) -> AsyncIterator[dict[str, Any]]:
        """Handle one finished caller utterance. Yields Conversation Relay messages to send."""
        if self.phase is Phase.DEBRIEF:
            async for message in self._after_debrief(text):
                yield message
            return
        self._add_user(text)
        async for message in self._run():
            yield message

    def abort(self) -> None:
        """Call after cancelling a reply in progress, so the part already generated is kept."""
        if self._pending.strip():
            self.messages.append({"role": "assistant", "content": [{"type": "text", "text": self._pending}]})
        self._pending = ""

    def on_interrupt(self, spoken: str) -> None:
        """The caller cut in. Trim the last reply to what they actually heard."""
        self.abort()
        spoken = spoken.strip()
        if not spoken:
            return
        for message in reversed(self.messages):
            if message["role"] != "assistant" or isinstance(message["content"], str):
                continue
            for block in message["content"]:
                if block["type"] == "text" and spoken in block["text"]:
                    end = block["text"].index(spoken) + len(spoken)
                    block["text"] = block["text"][:end]
            return

    # --- the reply loop ----------------------------------------------------------------------

    async def _run(self) -> AsyncIterator[dict[str, Any]]:
        for _ in range(MAX_STEPS):
            turn: Turn | None = None
            async for item in self.llm.stream(
                system=self._system(), messages=self.messages, tools=self._tools()
            ):
                if isinstance(item, str):
                    self._pending += item
                    yield relay.text(item)
                else:
                    turn = item
            self._pending = ""
            if turn is None or not turn.content:
                break
            self.messages.append({"role": "assistant", "content": turn.content})
            if not turn.tool_calls:
                break

            # No awaits between here and the tool results, so history is never left half-written.
            results, transition = [], None
            for tool_call in turn.tool_calls:
                output, moved_to = self._execute(tool_call)
                results.append({"type": "tool_result", "tool_use_id": tool_call.id, "content": output})
                transition = transition or moved_to
            self.messages.append({"role": "user", "content": results})

            if transition is Phase.SPAR:
                yield relay.text("", last=True)
                yield relay.voice(self.settings.tts_provider, self.settings.counterpart_voice)
                self.messages = [{"role": "user", "content": prompts.KICKOFF}]
            elif transition is Phase.DEBRIEF:
                yield relay.text("", last=True)
                yield relay.voice(self.settings.tts_provider, self.settings.host_voice)
                debrief = spoken_debrief(self.result, self.scenario.unit, prompts.COUNTERPART_NAME)
                yield relay.text(debrief, last=True)
                return
        yield relay.text("", last=True)

    async def _after_debrief(self, text: str) -> AsyncIterator[dict[str, Any]]:
        words = text.lower()
        if not any(word in words for word in _REMATCH_WORDS):
            yield relay.text("Good luck with the real one. Goodbye.", last=True)
            return
        self._start_round(self.scenario)
        self.messages = [{"role": "user", "content": prompts.REMATCH_KICKOFF}]
        yield relay.voice(self.settings.tts_provider, self.settings.counterpart_voice)
        async for message in self._run():
            yield message

    # --- phase plumbing ----------------------------------------------------------------------

    def _system(self) -> str:
        if self.phase is Phase.INTAKE:
            return prompts.INTAKE_SYSTEM
        return prompts.spar_system(self.scenario, self.brief, self.prior_rounds + self.rounds_this_call)

    def _tools(self) -> list[dict[str, Any]]:
        return prompts.INTAKE_TOOLS if self.phase is Phase.INTAKE else prompts.SPAR_TOOLS

    def _add_user(self, text: str) -> None:
        last = self.messages[-1] if self.messages else None
        if last and last["role"] == "user" and isinstance(last["content"], str):
            last["content"] += "\n" + text
        else:
            self.messages.append({"role": "user", "content": text})

    def _start_round(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self.brief = build_brief(scenario, self.rng, difficulty=self.prior_rounds + self.rounds_this_call)
        self.offers = [Offer(COUNTERPART, scenario.current_offer)]
        self.result = None
        self.phase = Phase.SPAR

    # --- tools -------------------------------------------------------------------------------

    def _execute(self, tool_call: ToolCall) -> tuple[str, Phase | None]:
        args = tool_call.input
        try:
            if self.phase is Phase.INTAKE and tool_call.name == "start_round":
                self._start_round(
                    Scenario(
                        subject=str(args["subject"]),
                        counterpart=str(args["counterpart"]),
                        unit=str(args["unit"]),
                        current_offer=float(args["current_offer"]),
                        target=float(args["target"]),
                    )
                )
                return "Round started.", Phase.SPAR
            if self.phase is Phase.SPAR and tool_call.name == "record_offer":
                return self._record_offer(str(args["by"]), float(args["amount"])), None
            if self.phase is Phase.SPAR and tool_call.name == "close_round":
                amount = args.get("amount")
                return self._close_round(str(args["outcome"]), None if amount is None else float(amount))
        except (KeyError, TypeError, ValueError) as error:
            return f"Invalid arguments: {error}", None
        return f"Tool {tool_call.name} is not available right now.", None

    def _record_offer(self, by: str, amount: float) -> str:
        if by == COUNTERPART and self.brief.beyond_limit(amount):
            return (
                f"Rejected: {fmt(amount)} is beyond your limit of {fmt(self.brief.limit)}. "
                "Correct yourself out loud with an offer inside your limit."
            )
        self.offers.append(Offer(by, amount))
        return "Recorded."

    def _close_round(self, outcome: str, amount: float | None) -> tuple[str, Phase | None]:
        if outcome not in OUTCOMES:
            return f"Unknown outcome {outcome}.", None
        if outcome == DEAL:
            if amount is None:
                return "A deal needs the agreed amount.", None
            if self.brief.beyond_limit(amount):
                return (
                    f"Rejected: you cannot agree to {fmt(amount)}. Your limit is {fmt(self.brief.limit)}. "
                    "Tell the caller you can't do that number.",
                    None,
                )
        self.result = score(self.brief, self.offers, outcome, amount)
        self.store.save_round(self.caller, self.scenario.subject, self.result)
        self.rounds_this_call += 1
        self.phase = Phase.DEBRIEF
        return "Round closed.", Phase.DEBRIEF
