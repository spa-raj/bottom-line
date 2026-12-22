"""Settings read from the environment. See .env.example for what each one does."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class Settings:
    public_host: str = "localhost:8080"
    anthropic_api_key: str = ""
    llm_model: str = "claude-haiku-5-5"
    twilio_auth_token: str = ""
    tts_provider: str = "ElevenLabs"
    host_voice: str = "UgBBYS2sOqTuMpoF3BR0"
    counterpart_voice: str = "FGY2WhTYpPnrIDTdsKH5"
    db_path: str = "bottom_line.db"
    caller_salt: str = "change-me"
    port: int = 8080


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    defaults = Settings()
    values = {}
    for name in Settings.__dataclass_fields__:
        raw = env.get(name.upper())
        if raw:
            values[name] = type(getattr(defaults, name))(raw)
    return Settings(**values)
