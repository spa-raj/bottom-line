"""Caller memory in SQLite. Phone numbers are stored only as salted hashes."""

from __future__ import annotations

import hashlib
import hmac
import sqlite3
import time

from .scoring import Result

_SCHEMA = """
CREATE TABLE IF NOT EXISTS rounds (
    id INTEGER PRIMARY KEY,
    caller TEXT NOT NULL,
    played_at REAL NOT NULL,
    subject TEXT NOT NULL,
    outcome TEXT NOT NULL,
    final REAL,
    limit_amount REAL NOT NULL,
    captured REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS rounds_caller ON rounds (caller, played_at);
"""


class Store:
    def __init__(self, path: str, salt: str):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(_SCHEMA)
        self._salt = salt.encode()

    def caller_key(self, phone_number: str) -> str:
        return hmac.new(self._salt, phone_number.encode(), hashlib.sha256).hexdigest()

    def rounds_played(self, caller: str) -> int:
        row = self._db.execute("SELECT COUNT(*) AS n FROM rounds WHERE caller = ?", (caller,)).fetchone()
        return row["n"]

    def last_round(self, caller: str) -> sqlite3.Row | None:
        return self._db.execute(
            "SELECT * FROM rounds WHERE caller = ? ORDER BY played_at DESC, id DESC LIMIT 1", (caller,)
        ).fetchone()

    def save_round(self, caller: str, subject: str, result: Result) -> None:
        self._db.execute(
            "INSERT INTO rounds (caller, played_at, subject, outcome, final, limit_amount, captured) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (caller, time.time(), subject, result.outcome, result.final, result.limit, result.captured),
        )
        self._db.commit()
