"""Daily schedule fetcher.

Pulls the player's playlist from the server once per day (at 00:05 local time)
and on-demand when a resync_schedule command arrives.  Falls back to cached
schedule on network failures, or returns an empty list (triggering the fallback
visual in the media player) when no cache is available.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from auramar_player.api_client import AuramarAPIClient, ConflictError
from auramar_player.config import Config
from auramar_player.rotator import PlaylistItem
from auramar_player.storage import Storage
from auramar_player.utils.logging import get_logger
from auramar_player.utils.retry import retry_with_backoff

logger = get_logger("auramar.scheduler")

OnScheduleCallback = Callable[[list[PlaylistItem]], Awaitable[None]]

# Seconds to wait between 409-retry attempts when the schedule isn't ready yet
_SCHEDULE_NOT_READY_BACKOFF = 30.0
_SCHEDULE_NOT_READY_MAX = 300.0
_SCHEDULE_NOT_READY_ATTEMPTS = 8


class ScheduleFetcher:
    def __init__(
        self,
        client: AuramarAPIClient,
        storage: Storage,
        config: Config,
    ) -> None:
        self._client = client
        self._storage = storage
        self._config = config

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def fetch_and_update(
        self,
        on_new_schedule: OnScheduleCallback,
        date: str | None = None,
    ) -> None:
        """Fetch the schedule for date (default: today) and invoke callback."""
        target_date = date or _today_iso()
        items = await self._fetch_with_cache_fallback(target_date)
        await on_new_schedule(items)

    async def run_daily_loop(
        self,
        on_new_schedule: OnScheduleCallback,
        resync_event: asyncio.Event,
    ) -> None:
        """Bootstrap fetch + 00:05 daily refetch + on-demand resync."""
        # Initial fetch at startup
        await self.fetch_and_update(on_new_schedule)

        while True:
            # Wait for whichever comes first: midnight+5min trigger or resync command
            sleep_task = asyncio.create_task(_sleep_until_next_0005())
            event_task = asyncio.create_task(resync_event.wait())

            done, pending = await asyncio.wait(
                {sleep_task, event_task}, return_when=asyncio.FIRST_COMPLETED
            )
            for t in pending:
                t.cancel()

            resync_event.clear()

            date_override: str | None = None
            # We don't have command payload here; the command executor sets the event
            # but can't easily pass a date — default to today
            await self.fetch_and_update(on_new_schedule, date=date_override)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _fetch_with_cache_fallback(self, date: str) -> list[PlaylistItem]:
        try:
            return await self._fetch_from_server(date)
        except Exception as exc:
            logger.warning("schedule fetch failed, trying cache", date=date, error=str(exc))
            return await self._load_from_cache(date)

    async def _fetch_from_server(self, date: str) -> list[PlaylistItem]:
        async def _attempt() -> list[PlaylistItem]:
            try:
                resp = await self._client.get_schedule(date=date)
            except ConflictError:
                logger.info("schedule not ready yet, will retry", date=date)
                raise

            # Persist as raw dict so cache doesn't depend on dataclass structure
            payload = {
                "player_id": resp.player_id,
                "date": resp.date,
                "generated_at": resp.generated_at,
                "policy": resp.policy,
                "items": [
                    {
                        "ad_order_id": it.ad_order_id,
                        "asset_id": it.asset_id,
                        "weight": it.weight,
                    }
                    for it in resp.items
                ],
            }
            await self._storage.save_schedule(
                self._config.player.id, date, payload, resp.generated_at
            )
            items = [
                PlaylistItem(
                    ad_order_id=it.ad_order_id,
                    asset_id=it.asset_id,
                    weight=it.weight,
                )
                for it in resp.items
            ]
            logger.info("schedule fetched from server", date=date, items=len(items))
            return items

        return await retry_with_backoff(
            _attempt,
            base_delay=_SCHEDULE_NOT_READY_BACKOFF,
            max_delay=_SCHEDULE_NOT_READY_MAX,
            max_attempts=_SCHEDULE_NOT_READY_ATTEMPTS,
            retry_on=ConflictError,
        )

    async def _load_from_cache(self, date: str) -> list[PlaylistItem]:
        cached = await self._storage.get_schedule(self._config.player.id, date)
        if cached is None:
            logger.warning("no cached schedule", date=date)
            return []
        items = [
            PlaylistItem(
                ad_order_id=str(it["ad_order_id"]),
                asset_id=str(it["asset_id"]),
                weight=float(it["weight"]),
            )
            for it in cached.get("items", [])
        ]
        logger.info("schedule loaded from cache", date=date, items=len(items))
        return items


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _today_iso() -> str:
    return datetime.now(tz=UTC).date().isoformat()


async def _sleep_until_next_0005() -> None:
    """Sleep until the next 00:05 local wall-clock time."""
    now = datetime.now()
    target = now.replace(hour=0, minute=5, second=0, microsecond=0)
    if now >= target:
        target += timedelta(days=1)
    wait = (target - now).total_seconds()
    logger.debug("next schedule fetch", in_seconds=round(wait))
    await asyncio.sleep(wait)
