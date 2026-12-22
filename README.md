# Bottom Line

A phone line for practising a negotiation. You call, describe what you are negotiating, and a counterpart called Maya picks up. She has a hidden limit and negotiates like a real person. When the round ends, a coach's voice reveals her limit, how much you left on the table, and what to do differently. Call back and she plays harder.

Built for the Twilio Voice AI Hackathon (Track 2, Voice-First NPC) on [Twilio Conversation Relay](https://www.twilio.com/docs/voice/conversationrelay). The build plan is in [plan.md](plan.md).

## Status

Early scaffold. The call logic, scoring, memory and server are in place and covered by tests that run without any API keys. It has not yet been run against a live Twilio call.

## How it works

Twilio answers the call and asks this server for instructions at `POST /twiml`. The reply connects the call to Conversation Relay, which handles speech recognition, speech synthesis and turn-taking, and exchanges text with this server over a WebSocket at `/ws`.

Each call moves through three phases:

1. **Intake.** A host asks what you are negotiating. The model calls `start_round`, and the server builds a hidden brief: a limit, a temperament and a pressure tactic.
2. **Spar.** The voice switches to Maya. The model records every number through `record_offer`, and the server refuses any offer or deal beyond her limit.
3. **Debrief.** The voice switches back. The reveal and the tips are computed in code from the recorded offers, so the numbers are exact.

| File | Purpose |
|---|---|
| `src/bottom_line/server.py` | Webhook, WebSocket endpoint, signature check, one-time tokens |
| `src/bottom_line/session.py` | Call phases, tool execution, interruption handling |
| `src/bottom_line/brief.py` | Scenario and hidden brief |
| `src/bottom_line/scoring.py` | Computed score, tips and spoken debrief |
| `src/bottom_line/prompts.py` | System prompts and tool definitions |
| `src/bottom_line/llm.py` | LLM interface, Anthropic adapter, scripted LLM for tests |
| `src/bottom_line/store.py` | Caller memory in SQLite |
| `src/bottom_line/relay.py` | Conversation Relay message builders |

## Run the tests

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Run it on a real call

You need an upgraded Twilio account (free trials do not include Conversation Relay), a Twilio phone number, an Anthropic API key and a tunnel such as ngrok.

1. In the Twilio Console, open Voice > Settings > Privacy & Security and accept the AI features addendum for Conversation Relay.
2. Copy `.env.example` to `.env` and fill in `ANTHROPIC_API_KEY`, `TWILIO_AUTH_TOKEN` and `CALLER_SALT`.
3. Start a tunnel with `ngrok http 8080` and put its hostname, without `https://`, in `PUBLIC_HOST`.
4. Start the server with `python -m bottom_line`.
5. Set your Twilio number's voice webhook to `https://<PUBLIC_HOST>/twiml` (HTTP POST).
6. Call the number and say "quick round".

## Using a different LLM

`llm.py` defines a small interface: `stream()` yields text as it is generated, then one final `Turn` holding any tool calls. Add a class with that method for another provider and pass it to `create_app`.

## Licence

MIT. See [LICENSE](LICENSE).
