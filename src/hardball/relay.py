"""Builders for the messages this server sends to Twilio Conversation Relay.

Reference: https://www.twilio.com/docs/voice/conversationrelay/websocket-messages
"""

from __future__ import annotations

from typing import Any


def text(token: str, last: bool = False) -> dict[str, Any]:
    """One streamed chunk of speech. ``last=True`` closes the current talk cycle."""
    return {"type": "text", "token": token, "last": last}


def voice(tts_provider: str, voice_id: str) -> dict[str, Any]:
    """Switch the voice of the active language mid-call."""
    return {"type": "config", "language": {"ttsProvider": tts_provider, "voice": voice_id}}
