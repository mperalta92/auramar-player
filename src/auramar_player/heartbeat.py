"""Heartbeat loop: periodic telemetry → server, commands ← server.

Sends a POST /heartbeat every next_heartbeat_in_seconds (default 60, adjustable
by the server).  On failure: silent backoff, keeps playing.

Commands received in the heartbeat response are queued for CommandExecutor.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from auramar_player import __version__
from auramar_player.api_client import AuramarAPIClient, HeartbeatPayload
from auramar_player.events import EventUploader
from auramar_player.state import PlayerState
from auramar_player.storage import Storage
from auramar_player.system_info import SystemInfo
from auramar_player.utils.logging import get_logger
from auramar_player.utils.retry import retry_with_backoff

logger = get_logger("auramar.heartbeat")

_BASE_RETRY = 1.0
_MAX_RETRY = 600.0


class HeartbeatLoop:
    def __init__(
        self,
        client: AuramarAPIClient,
        storage: Storage,
        system_info: SystemInfo,
        event_uploader: EventUploader,
        state: PlayerState,
        *,
        default_interval: int = 60,
    ) -> None:
        self._client = client
        self._storage = storage
        self._sys = system_info
        self._events = event_uploader
        self._state = state
        self._interval = default_interval

    async def run(self) -> None:
        while True:
            try:
                await retry_with_backoff(
                    self._send,
                    base_delay=_BASE_RETRY,
                    max_delay=_MAX_RETRY,
                    max_attempts=5,
                )
            except Exception as exc:
                logger.warning("heartbeat failed after retries", error=str(exc))

            await asyncio.sleep(self._interval)

    async def _send(self) -> None:
        payload = HeartbeatPayload(
            reported_at=datetime.now(tz=UTC).isoformat(),
            software_version=__version__,
            cpu_pct=self._sys.cpu_pct(),
            mem_pct=self._sys.mem_pct(),
            disk_pct=self._sys.disk_pct(),
            temperature_c=self._sys.temperature_c(),
            network_quality=self._sys.network_quality(),
            last_played_asset_id=self._state.last_played_asset_id,
            current_schedule_date=self._state.current_schedule_date,
            buffered_events_count=await self._storage.pending_event_count(),
            payload={"wifi_rssi_dbm": self._sys.wifi_rssi_dbm()},
        )
        resp = await self._client.heartbeat(payload)
        self._interval = resp.next_heartbeat_in_seconds

        for command in resp.commands:
            logger.info("command received", kind=command.kind, id=command.id)
            await self._state.command_queue.put(command)

        logger.debug("heartbeat ok", interval=self._interval, commands=len(resp.commands))
