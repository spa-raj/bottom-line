"""HTTP webhook and WebSocket endpoint for Twilio Conversation Relay."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import secrets
import time
from urllib.parse import parse_qsl
from xml.etree import ElementTree as ET

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect

from . import prompts
from .config import Settings, load_settings
from .llm import LLM, AnthropicLLM
from .session import CallSession
from .store import Store

log = logging.getLogger("bottom_line")
TOKEN_TTL_SECONDS = 60


class Tokens:
    """One-time tokens that tie a WebSocket session to a webhook request Twilio signed."""

    def __init__(self) -> None:
        self._expiry: dict[str, float] = {}

    def issue(self) -> str:
        now = time.monotonic()
        self._expiry = {token: at for token, at in self._expiry.items() if at > now}
        token = secrets.token_urlsafe(16)
        self._expiry[token] = now + TOKEN_TTL_SECONDS
        return token

    def redeem(self, token: str) -> bool:
        return self._expiry.pop(token, 0.0) > time.monotonic()


def build_twiml(settings: Settings, token: str) -> str:
    response = ET.Element("Response")
    connect = ET.SubElement(response, "Connect")
    relay = ET.SubElement(
        connect,
        "ConversationRelay",
        url=f"wss://{settings.public_host}/ws",
        welcomeGreeting=prompts.GREETING,
        ttsProvider=settings.tts_provider,
        voice=settings.host_voice,
        interruptible="any",
        ignoreBackchannel="true",
    )
    ET.SubElement(relay, "Parameter", name="token", value=token)
    return '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(response, encoding="unicode")


def create_app(settings: Settings, llm: LLM, store: Store) -> FastAPI:
    app = FastAPI(title="Bottom Line")
    tokens = Tokens()

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/twiml")
    async def twiml(request: Request) -> Response:
        if settings.twilio_auth_token:
            from twilio.request_validator import RequestValidator

            params = dict(parse_qsl((await request.body()).decode(), keep_blank_values=True))
            valid = RequestValidator(settings.twilio_auth_token).validate(
                f"https://{settings.public_host}/twiml", params, request.headers.get("X-Twilio-Signature", "")
            )
            if not valid:
                return Response(status_code=403)
        return Response(build_twiml(settings, tokens.issue()), media_type="text/xml")

    @app.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        await websocket.accept()
        session: CallSession | None = None
        reply: asyncio.Task | None = None

        async def speak(text: str) -> None:
            async with contextlib.aclosing(session.on_prompt(text)) as messages:
                async for message in messages:
                    await websocket.send_json(message)

        async def stop_reply() -> None:
            nonlocal reply
            if reply and not reply.done():
                reply.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await reply
            reply = None

        try:
            while True:
                message = json.loads(await websocket.receive_text())
                kind = message.get("type")
                if kind == "setup":
                    token = (message.get("customParameters") or {}).get("token", "")
                    if not tokens.redeem(token):
                        await websocket.close(code=1008)
                        return
                    caller = store.caller_key(message.get("from", ""))
                    session = CallSession(llm=llm, store=store, settings=settings, caller=caller)
                    log.info("call %s connected", message.get("callSid"))
                elif session is None:
                    await websocket.close(code=1008)
                    return
                elif kind == "prompt" and message.get("last", True):
                    await stop_reply()
                    session.abort()
                    reply = asyncio.create_task(speak(message.get("voicePrompt", "")))
                elif kind == "interrupt":
                    await stop_reply()
                    session.on_interrupt(message.get("utteranceUntilInterrupt", ""))
                elif kind == "error":
                    log.warning("Conversation Relay error: %s", message.get("description"))
        except WebSocketDisconnect:
            log.info("call disconnected")
        finally:
            await stop_reply()

    return app


def create_default_app() -> FastAPI:
    """Factory for uvicorn: ``uvicorn bottom_line.server:create_default_app --factory``."""
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    if not settings.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill it in.")
    llm = AnthropicLLM(settings.anthropic_api_key, settings.llm_model)
    return create_app(settings, llm, Store(settings.db_path, settings.caller_salt))
