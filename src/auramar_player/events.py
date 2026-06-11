"""Playback event buffer and uploader.

Events are written to SQLite immediately after each reproduction.
The upload loop flushes in batches of up to 500 every N seconds,
or immediately when the buffer reaches EAGER_FLUSH_THRESHOLD events.

Idempotency: the server deduplicates by (player_id, client_event_id).
On upload failure the events stay in the buffer and are retried next tick.
"""

from __future__ import annotations

import asyncio
import json

from auramar_player.api_client import AuramarAPIClient, PlaybackEvent
from auramar_player.storage import Storage
from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.events")

_EAGER_FLUSH_THRESHOLD = 20
_UPLOAD_BATCH_SIZE = 500


class EventUploader:
    def __init__(
        self,
        client: AuramarAPIClient,
        storage: Storage,
        *,
        upload_interval_seconds: int = 30,
    ) -> None:
        self._client = client
        self._storage = storage
        self._interval = upload_interval_seconds

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def record(
        self,
        *,
        client_event_id: str,
        ad_order_id: str | None,
        asset_id: str,
        started_at: str,
        ended_at: str,
        duration_played_seconds: float,
        completed: bool,
        round_id: str | None = None,
    ) -> None:
        """Buffer one playback event.  Triggers eager flush if threshold is reached."""
        payload = {"round_id": round_id} if round_id else None
        await self._storage.buffer_event(
            client_event_id=client_event_id,
            ad_order_id=ad_order_id,
            asset_id=asset_id,
            started_at=started_at,
            ended_at=ended_at,
            duration_played_seconds=duration_played_seconds,
            completed=completed,
            payload=payload,
        )
        if await self._storage.pending_event_count() >= _EAGER_FLUSH_THRESHOLD:
            await self._flush()

    async def run_upload_loop(self) -> None:
        """Periodic flush regardless of buffer size."""
        while True:
            await asyncio.sleep(self._interval)
            await self._flush()

    async def flush_all(self) -> None:
        """Force-upload everything pending (e.g. on clean shutdown)."""
        while await self._storage.pending_event_count() > 0:
            await self._flush()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _flush(self) -> None:
        rows = await self._storage.get_pending_events(limit=_UPLOAD_BATCH_SIZE)
        if not rows:
            return

        events = [_row_to_event(row) for row in rows]
        try:
            resp = await self._client.upload_playback_events(events)
            ids = [r["client_event_id"] for r in rows]
            await self._storage.mark_events_uploaded(ids)
            logger.info(
                "events uploaded",
                accepted=resp.accepted,
                duplicates=len(resp.duplicates),
                rejected=len(resp.rejected),
                total=len(events),
            )
        except Exception as exc:
            logger.warning("event upload failed, will retry", error=str(exc))


def _row_to_event(row: dict[str, object]) -> PlaybackEvent:
    payload_raw = row.get("payload_json")
    payload = json.loads(str(payload_raw)) if payload_raw else None

    return PlaybackEvent(
        client_event_id=str(row["client_event_id"]),
        ad_order_id=str(row["ad_order_id"]) if row.get("ad_order_id") else None,
        asset_id=str(row["asset_id"]),
        started_at=str(row["started_at"]),
        ended_at=str(row["ended_at"]) if row.get("ended_at") else str(row["started_at"]),
        duration_played_seconds=float(str(row["duration_played_seconds"] or 0)),
        completed=bool(row["completed"]),
        payload=payload,
    )
