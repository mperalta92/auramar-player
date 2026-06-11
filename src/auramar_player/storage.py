"""SQLite-backed local persistence.

Three concerns:
  - schedule_cache: daily playlist from the server, survives WiFi outages.
  - asset_states: download state of each asset file.
  - event_buffer: playback events queued for upload while offline.
  - player_state: key-value store for runtime state (e.g. api_key).

WAL mode + batched writes to minimise microSD wear.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.storage")

_SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;

CREATE TABLE IF NOT EXISTS player_state (
    key        TEXT NOT NULL PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schedule_cache (
    player_id    TEXT NOT NULL,
    for_date     TEXT NOT NULL,  -- YYYY-MM-DD
    payload_json TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    cached_at    TEXT NOT NULL,
    PRIMARY KEY (player_id, for_date)
);

CREATE TABLE IF NOT EXISTS asset_states (
    asset_id         TEXT NOT NULL PRIMARY KEY,
    state            TEXT NOT NULL,  -- pending|downloading|downloaded|failed|removed
    downloaded_at    TEXT,
    checksum_ok      INTEGER NOT NULL DEFAULT 0,
    bytes_local      INTEGER,
    error_message    TEXT,
    updated_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS event_buffer (
    client_event_id        TEXT NOT NULL PRIMARY KEY,
    ad_order_id            TEXT,
    asset_id               TEXT NOT NULL,
    started_at             TEXT NOT NULL,
    ended_at               TEXT,
    duration_played_seconds REAL,
    completed              INTEGER NOT NULL DEFAULT 0,
    payload_json           TEXT,
    created_at             TEXT NOT NULL,
    uploaded_at            TEXT  -- NULL until successfully uploaded
);
"""


def _now_iso() -> str:
    return datetime.now(tz=UTC).isoformat()


class Storage:
    """Async SQLite storage.  Use as an async context manager or call open()/close()."""

    def __init__(self, db_path: str) -> None:
        self._path = db_path
        self._db: aiosqlite.Connection | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def open(self) -> None:
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._path)
        self._db.row_factory = aiosqlite.Row
        await self._db.executescript(_SCHEMA)
        await self._db.commit()
        logger.info("storage opened", path=self._path)

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    async def __aenter__(self) -> Storage:
        await self.open()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    @property
    def _conn(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Storage not open — call open() first")
        return self._db

    # ------------------------------------------------------------------
    # player_state (key-value)
    # ------------------------------------------------------------------

    async def get_player_state(self, key: str) -> str | None:
        async with self._conn.execute(
            "SELECT value FROM player_state WHERE key = ?", (key,)
        ) as cur:
            row = await cur.fetchone()
            return str(row["value"]) if row else None

    async def set_player_state(self, key: str, value: str) -> None:
        await self._conn.execute(
            """
            INSERT INTO player_state (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key, value, _now_iso()),
        )
        await self._conn.commit()

    # ------------------------------------------------------------------
    # schedule_cache
    # ------------------------------------------------------------------

    async def save_schedule(
        self, player_id: str, for_date: str, payload: dict[str, Any], generated_at: str
    ) -> None:
        await self._conn.execute(
            """
            INSERT INTO schedule_cache (player_id, for_date, payload_json, generated_at, cached_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(player_id, for_date) DO UPDATE SET
                payload_json = excluded.payload_json,
                generated_at = excluded.generated_at,
                cached_at    = excluded.cached_at
            """,
            (player_id, for_date, json.dumps(payload), generated_at, _now_iso()),
        )
        await self._conn.commit()
        logger.debug("schedule cached", player_id=player_id, date=for_date)

    async def get_schedule(self, player_id: str, for_date: str) -> dict[str, Any] | None:
        async with self._conn.execute(
            "SELECT payload_json FROM schedule_cache WHERE player_id = ? AND for_date = ?",
            (player_id, for_date),
        ) as cur:
            row = await cur.fetchone()
            if row is None:
                return None
            result: dict[str, Any] = json.loads(row["payload_json"])
            return result

    # ------------------------------------------------------------------
    # asset_states
    # ------------------------------------------------------------------

    async def upsert_asset_state(
        self,
        asset_id: str,
        state: str,
        *,
        downloaded_at: str | None = None,
        checksum_ok: bool = False,
        bytes_local: int | None = None,
        error_message: str | None = None,
    ) -> None:
        await self._conn.execute(
            """
            INSERT INTO asset_states
                (asset_id, state, downloaded_at, checksum_ok, bytes_local,
                 error_message, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(asset_id) DO UPDATE SET
                state         = excluded.state,
                downloaded_at = excluded.downloaded_at,
                checksum_ok   = excluded.checksum_ok,
                bytes_local   = excluded.bytes_local,
                error_message = excluded.error_message,
                updated_at    = excluded.updated_at
            """,
            (
                asset_id,
                state,
                downloaded_at,
                int(checksum_ok),
                bytes_local,
                error_message,
                _now_iso(),
            ),
        )
        await self._conn.commit()

    async def get_asset_state(self, asset_id: str) -> dict[str, Any] | None:
        async with self._conn.execute(
            "SELECT * FROM asset_states WHERE asset_id = ?", (asset_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

    async def get_downloaded_asset_ids(self) -> list[str]:
        async with self._conn.execute(
            "SELECT asset_id FROM asset_states WHERE state = 'downloaded' AND checksum_ok = 1"
        ) as cur:
            rows = await cur.fetchall()
            return [str(r["asset_id"]) for r in rows]

    # ------------------------------------------------------------------
    # event_buffer
    # ------------------------------------------------------------------

    async def buffer_event(
        self,
        *,
        client_event_id: str,
        ad_order_id: str | None,
        asset_id: str,
        started_at: str,
        ended_at: str | None,
        duration_played_seconds: float | None,
        completed: bool,
        payload: dict[str, Any] | None = None,
    ) -> None:
        await self._conn.execute(
            """
            INSERT OR IGNORE INTO event_buffer
                (client_event_id, ad_order_id, asset_id, started_at, ended_at,
                 duration_played_seconds, completed, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                client_event_id,
                ad_order_id,
                asset_id,
                started_at,
                ended_at,
                duration_played_seconds,
                int(completed),
                json.dumps(payload) if payload else None,
                _now_iso(),
            ),
        )
        await self._conn.commit()

    async def get_pending_events(self, limit: int = 500) -> list[dict[str, Any]]:
        """Return up to `limit` events not yet uploaded."""
        async with self._conn.execute(
            """
            SELECT * FROM event_buffer
            WHERE uploaded_at IS NULL
            ORDER BY created_at
            LIMIT ?
            """,
            (limit,),
        ) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    async def mark_events_uploaded(self, client_event_ids: list[str]) -> None:
        """Mark a batch of events as successfully uploaded."""
        if not client_event_ids:
            return
        placeholders = ",".join("?" * len(client_event_ids))
        await self._conn.execute(
            f"UPDATE event_buffer SET uploaded_at = ? WHERE client_event_id IN ({placeholders})",
            (_now_iso(), *client_event_ids),
        )
        await self._conn.commit()

    async def pending_event_count(self) -> int:
        async with self._conn.execute(
            "SELECT COUNT(*) AS n FROM event_buffer WHERE uploaded_at IS NULL"
        ) as cur:
            row = await cur.fetchone()
            return int(row["n"]) if row else 0
