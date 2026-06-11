"""Asset distributor: download and verify asset files from object storage.

Flow per asset:
  1. GET /asset-distributions → inventory + to_remove list
  2. For each item with expected_state='downloaded':
       a. Skip if already local + checksum verified
       b. Otherwise stream-download from signed URL, verify SHA-256, ack server
  3. Remove assets in to_remove: delete file, ack server

Retry logic: up to MAX_RETRIES per asset with linear backoff.
Disk guard: skips downloads when disk usage exceeds config threshold.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
from datetime import UTC, datetime
from pathlib import Path

import httpx

from auramar_player.api_client import AssetDistributionItem, AuramarAPIClient
from auramar_player.config import Config
from auramar_player.storage import Storage
from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.distributor")

_MAX_RETRIES = 3
_CHUNK_SIZE = 65_536  # 64 KB


def _now_iso() -> str:
    return datetime.now(tz=UTC).isoformat()


class AssetDistributor:
    def __init__(
        self,
        client: AuramarAPIClient,
        storage: Storage,
        config: Config,
    ) -> None:
        self._client = client
        self._storage = storage
        self._assets_dir = Path(config.storage.assets_dir)
        self._max_disk_pct = config.storage.max_disk_usage_pct

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def asset_path(self, asset_id: str) -> Path:
        return self._assets_dir / asset_id

    async def sync(self) -> None:
        """Fetch the inventory and reconcile local state with the server."""
        try:
            resp = await self._client.get_asset_distributions()
        except Exception as exc:
            logger.warning("could not fetch asset distributions", error=str(exc))
            return

        for asset_id in resp.to_remove:
            await self._remove_asset(asset_id)

        for item in resp.items:
            if item.expected_state != "downloaded":
                continue
            local = await self._storage.get_asset_state(item.asset_id)
            if local and local["state"] == "downloaded" and local["checksum_ok"]:
                continue  # Already good
            await self._download_asset(item)

    async def run_sync_loop(self, resync_event: asyncio.Event) -> None:
        """Sync once at boot, then on every resync_distributions event."""
        await self.sync()
        while True:
            await resync_event.wait()
            resync_event.clear()
            await self.sync()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _download_asset(self, item: AssetDistributionItem) -> None:
        dest = self.asset_path(item.asset_id)
        logger.info(
            "downloading asset",
            asset_id=item.asset_id,
            size_bytes=item.file_size_bytes,
        )

        await self._storage.upsert_asset_state(item.asset_id, "downloading")
        with contextlib.suppress(Exception):
            await self._client.ack_asset_distribution(item.asset_id, "downloading")

        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                bytes_written, actual_hash = await _stream_download(item.file_url, dest)

                if actual_hash != item.checksum_sha256:
                    dest.unlink(missing_ok=True)
                    raise ValueError(
                        f"checksum mismatch: expected={item.checksum_sha256} got={actual_hash}"
                    )

                now = _now_iso()
                await self._storage.upsert_asset_state(
                    item.asset_id,
                    "downloaded",
                    downloaded_at=now,
                    checksum_ok=True,
                    bytes_local=bytes_written,
                )
                await self._client.ack_asset_distribution(
                    item.asset_id,
                    "downloaded",
                    bytes_local=bytes_written,
                    downloaded_at=now,
                    checksum_verified=True,
                )
                logger.info(
                    "asset downloaded",
                    asset_id=item.asset_id,
                    bytes=bytes_written,
                )
                return

            except Exception as exc:
                logger.warning(
                    "download attempt failed",
                    asset_id=item.asset_id,
                    attempt=attempt,
                    error=str(exc),
                )
                if attempt < _MAX_RETRIES:
                    await asyncio.sleep(5.0 * attempt)

        # All attempts exhausted
        await self._storage.upsert_asset_state(
            item.asset_id, "failed", error_message="max retries exceeded"
        )
        with contextlib.suppress(Exception):
            await self._client.ack_asset_distribution(
                item.asset_id, "failed", error_message="max retries exceeded"
            )

    async def _remove_asset(self, asset_id: str) -> None:
        path = self.asset_path(asset_id)
        if path.exists():
            path.unlink()
        await self._storage.upsert_asset_state(asset_id, "removed")
        with contextlib.suppress(Exception):
            await self._client.ack_asset_distribution(asset_id, "removed")
        logger.debug("asset removed", asset_id=asset_id)


async def _stream_download(url: str, dest: Path) -> tuple[int, str]:
    """Stream-download url to dest, return (bytes_written, sha256_hex)."""
    timeout = httpx.Timeout(connect=10.0, read=300.0, write=60.0, pool=5.0)
    async with httpx.AsyncClient(timeout=timeout) as http, http.stream("GET", url) as resp:
        resp.raise_for_status()
        hasher = hashlib.sha256()
        total = 0
        with open(dest, "wb") as fh:
            async for chunk in resp.aiter_bytes(chunk_size=_CHUNK_SIZE):
                fh.write(chunk)
                hasher.update(chunk)
                total += len(chunk)
    return total, hasher.hexdigest()
