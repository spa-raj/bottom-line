import asyncio
import random

from bottom_line.config import Settings
from bottom_line.llm import ScriptedLLM, call, say
from bottom_line.session import CallSession, Phase
from bottom_line.store import Store

QUICK = dict(subject="salary", counterpart="hiring manager", unit="thousand dollars a year",
             current_offer=120, target=150)


def make(turns, store=None):
    store = store or Store(":memory:", "salt")
    llm = ScriptedLLM(turns)
    session = CallSession(llm=llm, store=store, settings=Settings(), caller="caller-1", rng=random.Random(5))
    return session, llm, store


def prompt(session, text):
    async def collect():
        return [message async for message in session.on_prompt(text)]

    return asyncio.run(collect())


def spoken(messages):
    return "".join(m["token"] for m in messages if m["type"] == "text")


def test_intake_starts_a_round_and_switches_to_the_counterpart_voice():
    session, llm, _ = make([
        say("Putting you through to Maya now.", call("start_round", **QUICK)),
        say("Maya here. We offered one twenty, which I think is fair."),
    ])
    messages = prompt(session, "quick round")

    assert session.phase is Phase.SPAR
    assert session.brief.limit > 120
    voice_switches = [m for m in messages if m["type"] == "config"]
    assert voice_switches == [{"type": "config", "language": {"ttsProvider": "ElevenLabs",
                                                             "voice": Settings().counterpart_voice}}]
    assert "Putting you through" in spoken(messages) and "Maya here" in spoken(messages)
    assert messages[-1] == {"type": "text", "token": "", "last": True}
    assert llm.calls[0]["tools"] == ["start_round"]
    assert llm.calls[1]["tools"] == ["record_offer", "close_round"]
    assert str(session.brief.limit).rstrip("0").rstrip(".") in llm.calls[1]["system"]


def test_deal_ends_with_a_computed_debrief_and_is_saved():
    session, _, store = make([
        say("", call("start_round", **QUICK)),
        say("Maya here."),
        say("One thirty is a stretch.", call("record_offer", by="caller", amount=130)),
        say("I can do one twenty five."),
        say("Fine, done at one twenty five.", call("record_offer", by="counterpart", amount=125),
            call("close_round", outcome="deal", amount=125)),
    ])
    prompt(session, "quick round")
    prompt(session, "I want one thirty")
    messages = prompt(session, "okay one twenty five")

    assert session.phase is Phase.DEBRIEF
    assert f"{session.brief.limit:g}" in spoken(messages)
    assert messages[-2]["type"] == "config" and messages[-2]["language"]["voice"] == Settings().host_voice
    assert store.rounds_played("caller-1") == 1
    assert store.last_round("caller-1")["final"] == 125


def test_counterpart_cannot_agree_beyond_her_limit():
    session, llm, _ = make([
        say("", call("start_round", **QUICK)),
        say("Maya here."),
        say("Deal at two hundred.", call("close_round", outcome="deal", amount=200)),
        say("Sorry, I misspoke. I can't do two hundred."),
    ])
    prompt(session, "quick round")
    prompt(session, "two hundred")

    assert session.phase is Phase.SPAR
    tool_result = llm.calls[3]["messages"][-1]["content"][0]["content"]
    assert tool_result.startswith("Rejected")


def test_rematch_is_harder_and_remembers_the_caller():
    session, llm, _ = make([
        say("", call("start_round", **QUICK)),
        say("Maya here."),
        say("Done.", call("close_round", outcome="deal", amount=121)),
        say("You again. The offer is still one twenty."),
    ])
    prompt(session, "quick round")
    prompt(session, "one twenty one")
    messages = prompt(session, "again")

    assert session.phase is Phase.SPAR
    assert session.brief.difficulty == 1
    assert messages[0]["type"] == "config"
    assert "played 1 round" in llm.calls[3]["system"]


def test_debrief_without_rematch_says_goodbye():
    session, _, _ = make([
        say("", call("start_round", **QUICK)),
        say("Maya here."),
        say("Bye.", call("close_round", outcome="caller_walked")),
    ])
    prompt(session, "quick round")
    prompt(session, "forget it")
    assert "Goodbye" in spoken(prompt(session, "no thanks"))


def test_interrupt_trims_history_to_what_was_heard():
    session, _, _ = make([say("Tell me what you are negotiating and what you were offered.")])
    prompt(session, "hello")
    session.on_interrupt("Tell me what you are negotiating")
    assert session.messages[-1]["content"][0]["text"] == "Tell me what you are negotiating"


def test_abort_keeps_the_partial_reply():
    session, _, _ = make([say("One two three four")])

    async def cut_short():
        stream = session.on_prompt("hello")
        await stream.__anext__()
        await stream.__anext__()
        await stream.aclose()

    asyncio.run(cut_short())
    session.abort()
    assert session.messages[-1] == {"role": "assistant", "content": [{"type": "text", "text": "One two "}]}
    session._add_user("still there?")  # the next prompt must still alternate roles
    assert [m["role"] for m in session.messages] == ["user", "assistant", "user"]
