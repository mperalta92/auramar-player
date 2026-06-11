"""Command executor: drains the command queue and dispatches each kind.

Commands arrive piggyback in heartbeat responses and are queued by HeartbeatLoop.
Each command is acked to the server (ok / failed / skipped) after execution.
"""

from __future__ import annotations

import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

from auramar_player.api_client import AuramarAPIClient, Command
from auramar_player.distributor import AssetDistributor
from auramar_player.scheduler import ScheduleFetcher
from auramar_player.state import PlayerState
from auramar_player.update_manager import UpdateManager
from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.commands")


class CommandExecutor:
    def __init__(
        self,
        client: AuramarAPIClient,
        scheduler: ScheduleFetcher,
        distributor: AssetDistributor,
        state: PlayerState,
    ) -> None:
        self._client = client
        self._scheduler = scheduler
        self._distributor = distributor
        self._state = state

    async def run(self) -> None:
        while True:
            command = await self._state.command_queue.get()
            await self._handle(command)

    async def _handle(self, command: Command) -> None:
        logger.info("executing command", kind=command.kind, id=command.id)
        now = datetime.now(tz=UTC).isoformat()
        try:
            result, notes = await self._dispatch(command)
        except Exception as exc:
            logger.error("command failed", kind=command.kind, error=str(exc))
            result, notes = "failed", str(exc)

        try:
            await self._client.ack_command(
                command.id,
                result,
                executed_at=now,
                notes=notes,
                error_message=notes if result == "failed" else "",
            )
        except Exception as exc:
            logger.warning("could not ack command", id=command.id, error=str(exc))

    async def _dispatch(self, command: Command) -> tuple[str, str]:
        match command.kind:
            case "resync_schedule":
                # Signal the daily loop to re-fetch immediately
                self._state.resync_schedule.set()
                return "ok", ""

            case "resync_distributions":
                self._state.resync_distributions.set()
                return "ok", ""

            case "restart_player":
                reason = str(command.payload.get("reason", "remote command"))
                logger.info("restarting player", reason=reason)
                sys.exit(0)

            case "wipe_cache":
                await self._wipe_cache()
                return "ok", ""

            case "update_software":
                version = str(command.payload.get("version", ""))
                download_url = str(command.payload.get("download_url", ""))
                if not version or not download_url:
                    return "failed", "missing version or download_url in payload"
                mgr = UpdateManager()
                await mgr.run_update(version, download_url)
                return "ok", f"updated to {version}"

            case _:
                logger.warning("unknown command kind", kind=command.kind)
                return "skipped", f"unknown kind: {command.kind}"

    async def _wipe_cache(self) -> None:
        """Delete all local asset files and trigger a full re-download."""
        assets_dir = Path(self._distributor.asset_path("x")).parent
        if assets_dir.exists():
            shutil.rmtree(assets_dir)
            assets_dir.mkdir(parents=True, exist_ok=True)
        # Signal distributor to re-sync
        self._state.resync_distributions.set()
        logger.info("cache wiped")
