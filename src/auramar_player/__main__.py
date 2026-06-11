"""Entry point: python -m auramar_player

Boot flow:
  1. Load config (TOML + env)
  2. Setup logging
  3. Open SQLite storage
  4. Provision (exchange provisioning_code → api_key if needed)
  5. Launch 6 concurrent loops:
       - schedule_fetcher  (daily + on-demand resync)
       - distributor       (asset download + removal, event-driven)
       - media_player      (continuous weighted-round playback)
       - event_uploader    (periodic flush of playback_events)
       - heartbeat         (60s telemetry → server + command ingestion)
       - command_executor  (drains command queue, dispatches each kind)
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable

from auramar_player import __version__
from auramar_player.api_client import AuramarAPIClient
from auramar_player.commands import CommandExecutor
from auramar_player.config import load_config
from auramar_player.distributor import AssetDistributor
from auramar_player.events import EventUploader
from auramar_player.heartbeat import HeartbeatLoop
from auramar_player.player_media import MediaPlayer
from auramar_player.provisioning import ensure_provisioned
from auramar_player.rotator import PlaylistItem, Rotator
from auramar_player.scheduler import ScheduleFetcher
from auramar_player.state import PlayerState
from auramar_player.storage import Storage
from auramar_player.system_info import SystemInfo
from auramar_player.utils.logging import get_logger, setup_logging


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Auramar Player firmware")
    parser.add_argument("--version", action="version", version=f"auramar-player {__version__}")
    parser.add_argument(
        "--selfcheck",
        action="store_true",
        help="Smoke test: load config, open storage, exit 0 if OK",
    )
    return parser.parse_args()


async def _boot() -> None:
    config = load_config()
    setup_logging(level=config.logging.level, journald=config.logging.journald)
    log = get_logger("auramar.main")
    log.info("starting", version=__version__, player_id=config.player.id)

    state = PlayerState()
    rotator = Rotator([])

    async with (
        Storage(config.storage.sqlite_path) as storage,
        AuramarAPIClient(config.server.base_url, config.player.id, __version__) as client,
    ):
        await ensure_provisioned(config, storage, client)
        log.info("provisioned — starting loops")

        sys_info = SystemInfo(config.storage.assets_dir)
        scheduler = ScheduleFetcher(client, storage, config)
        distributor = AssetDistributor(client, storage, config)
        event_uploader = EventUploader(
            client, storage, upload_interval_seconds=config.server.event_upload_interval_seconds
        )
        heartbeat = HeartbeatLoop(
            client, storage, sys_info, event_uploader, state,
            default_interval=config.server.heartbeat_interval_seconds,
        )
        executor = CommandExecutor(client, scheduler, distributor, state)
        media_player = MediaPlayer(config)

        async def on_new_schedule(items: list[PlaylistItem]) -> None:
            rotator.update_playlist(items)
            state.current_schedule_date = items[0].asset_id if items else None
            # New schedule → new assets may need downloading
            state.resync_distributions.set()

        await asyncio.gather(
            _run_forever(
                "schedule_fetcher",
                lambda: scheduler.run_daily_loop(on_new_schedule, state.resync_schedule),
            ),
            _run_forever(
                "distributor",
                lambda: distributor.run_sync_loop(state.resync_distributions),
            ),
            _run_forever(
                "media_player",
                lambda: media_player.run_playback_loop(rotator, event_uploader, state),
            ),
            _run_forever(
                "event_uploader",
                event_uploader.run_upload_loop,
            ),
            _run_forever(
                "heartbeat",
                heartbeat.run,
            ),
            _run_forever(
                "command_executor",
                executor.run,
            ),
        )


async def _run_forever(
    name: str,
    coro_fn: Callable[[], Awaitable[None]],
    *,
    restart_delay: float = 5.0,
) -> None:
    """Restart a loop coroutine if it crashes, logging the error."""
    log = get_logger("auramar.main")
    while True:
        try:
            await coro_fn()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.error("loop crashed, restarting", loop=name, error=str(exc), delay=restart_delay)
            await asyncio.sleep(restart_delay)


def main() -> None:
    args = _parse_args()

    if args.selfcheck:
        try:
            load_config()
            print("selfcheck: OK")
            sys.exit(0)
        except Exception as exc:
            print(f"selfcheck: FAILED — {exc}", file=sys.stderr)
            sys.exit(1)

    asyncio.run(_boot())


if __name__ == "__main__":
    main()
