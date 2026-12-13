"""Optional local SQLite conversation history."""

import json
import os
import sqlite3
from pathlib import Path
from typing import Any


class SQLiteHistory:
    """Persist chat messages only when a local database path is explicitly configured."""

    def __init__(self, path: str | Path | None = None) -> None:
        configured_path = path or os.getenv("HARDWAREMIND_HISTORY_DB")
        if not configured_path:
            raise ValueError("Set HARDWAREMIND_HISTORY_DB to opt in to SQLite history.")
        self.path = Path(configured_path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS conversations ("
                "id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "messages_json TEXT NOT NULL)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=5)

    def save(self, messages: list[dict[str, Any]]) -> int:
        serialized = json.dumps(messages, ensure_ascii=False)
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO conversations (messages_json) VALUES (?)", (serialized,)
            )
            return int(cursor.lastrowid)

    def load_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be positive.")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT messages_json FROM conversations ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(row[0]) for row in reversed(rows)]
