# Bottom Line: build plan

Entry for the Twilio Voice AI Hackathon, Track 2 (Voice-First NPC).
Deadline: 26 Jan 2027, 6:30 am IST. Target submission: 24 Jan.

## What it is

A phone line for practising a negotiation. You call, say what you are negotiating, and a counterpart called Maya picks up. Maya has a hidden limit and negotiates like a real person: she anchors, stalls, applies pressure and cuts in. When the round ends, the voice changes to a coach who reveals her limit, tells you how much you left on the table, and gives you two or three specific tips. Call again and she remembers you and plays harder.

## What "done" means

A judge can dial one US number and, within 90 seconds, hear a round start, make an offer, get pushed back on, and hear the reveal. The repo is public with an MIT licence, the README gets a stranger running locally, and a video under three minutes shows a live call in its first 15 seconds.

## Decisions already made

| Decision | Choice | Why |
|---|---|---|
| Twilio product | Conversation Relay | Handles speech, interruptions and turn-taking, so the work goes into the character. |
| Language | Python 3.11+, FastAPI | Matches Twilio's Python starter kit; one process serves the webhook and the WebSocket. |
| LLM | Anthropic by default, behind a small interface | Swapping provider means one new class in `llm.py`. |
| Score | Computed in code from recorded offers | The reveal must be exact, so the model never does the arithmetic. |
| Memory | SQLite, caller number stored as a salted hash | Enough for a demo; no raw phone numbers on disk. |
| WebSocket auth | One-time token minted by the signed webhook | Stops strangers opening sessions and spending LLM credit. |

## How a call flows

```
Caller ──► Twilio number ──► POST /twiml (signature checked, token minted)
                                   │
                                   ▼
              <ConversationRelay url="wss://…/ws"> with the token as a parameter
                                   │
                                   ▼
   WebSocket /ws ──► CallSession ──► LLM (streaming, tool calls)
                         │
                         ├─ INTAKE   host voice asks what you are negotiating
                         │           tool: start_round ──► hidden brief is built
                         ├─ SPAR     Maya's voice; tools: record_offer, close_round
                         │           offers beyond her limit are rejected in code
                         └─ DEBRIEF  host voice; reveal and tips computed in code
                                     "again" starts a harder rematch
```

## What the scaffold already does

- `brief.py` builds the hidden limit. It lands between 70% and 130% of the gap the caller asked for, so sometimes the target is out of reach and sometimes there was more room than they asked for.
- `scoring.py` computes room captured, amount left on the table and the tips.
- `session.py` runs the three phases, executes tool calls, blocks Maya from exceeding her limit, and trims history when the caller interrupts.
- `server.py` serves `/twiml` and `/ws`, with signature validation and one-time tokens.
- `store.py` remembers past rounds per caller and feeds difficulty.
- Tests cover all of the above with a scripted LLM, so they run without API keys.

Not yet tested against a live call. That is the first job below.

## Spikes to run first (22 to 28 Dec)

Each of these could change the design, so do them before building further.

- [ ] Upgrade the Twilio account, accept the AI features addendum (Voice > Settings > Privacy & Security), buy a US number, request the $25 promo code.
- [ ] Run this scaffold behind ngrok and complete one real call end to end.
- [ ] Mid-call voice switch: does the `config` message change voice cleanly, and does speech queued before it finish in the old voice?
- [ ] Maya interrupting the caller: turn on `partialPrompts` and test whether speaking over a rambling caller sounds natural or broken.
- [ ] Measure time from end of caller speech to first audio. Target under 1 second. Try Deepgram Flux (`speechModel="flux"`) and a smaller model if it is slower.
- [ ] Browser testing with the Twilio Voice JavaScript SDK, to avoid international call charges.

## Milestones

**Week 2 (29 Dec to 4 Jan): make the round good**
- [ ] Tune Maya's prompt until five test rounds in a row feel like a real negotiation.
- [ ] Quick round: one phrase starts a preset scenario and reaches the reveal in 90 seconds.
- [ ] Coach commentary: quote one of the caller's own lines back in the debrief.
- [ ] Use ElevenLabs audio tags for sighs and pauses, if the chosen voice supports them.

**Week 3 (5 to 11 Jan): memory and range**
- [ ] Returning callers: Maya refers to the last round.
- [ ] Two more counterparts with their own voices: a landlord and a vendor.
- [ ] Callback: Maya phones back later with a revised offer (outbound call, needs geo permissions).
- [ ] Web scorecard page per round, linked from the debrief.
- [ ] Decide on 11 Jan whether a second hackathon entry is realistic.

**Week 4 (12 to 18 Jan): harden**
- [ ] Five people outside the project each play a round. Fix what confuses them.
- [ ] Deploy somewhere that stays up through judging (a small VM or container host).
- [ ] Spending cap: Twilio usage trigger plus a per-caller daily round limit.
- [ ] Handle silence, wrong numbers, "are you a robot", abuse and mid-round hang-ups.

**Week 5 (19 to 24 Jan): submit**
- [ ] README with architecture diagram and setup steps.
- [ ] Video: live call in the first 15 seconds, the reveal by 1:30, architecture in the last 30 seconds.
- [ ] Devpost text: what it does, who it is for, how it uses Twilio.
- [ ] Submit by 24 Jan. Keep the number live until winners are announced on 19 Feb.

## Risks

| Risk | Plan |
|---|---|
| Voice switch does not work mid-call | Fall back to one voice with a clear spoken handover, or transfer to a second Conversation Relay session. |
| Latency makes Maya feel slow | Shorter replies, smaller model, Flux turn detection, filler acknowledgements. |
| The model forgets to record an offer | Add a second pass that extracts numbers from the transcript before scoring. |
| Judges call for only two minutes | Quick round is the default path in the greeting. |
| Costs run away | Usage trigger, per-caller limit, test in the browser. |
| Promo code arrives late over the holidays | Request it today; development can start on a small top-up. |

## Submission checklist

- [ ] Public repo, MIT licence visible in the About section
- [ ] Phone number judges can call, stated in the submission
- [ ] Demo video under 3 minutes, public on YouTube
- [ ] Text description and optional architecture write-up
- [ ] Track 2 selected
