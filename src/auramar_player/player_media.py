"""Media player interface wrapping mpv.

In production (Raspberry Pi with libmpv installed) uses python-mpv with hardware
acceleration and fullscreen / portrait mode.

In development (macOS/Linux without libmpv) falls back to StubPlayer which just
sleeps for the asset duration so the rest of the loop logic can run unchanged.

The playback loop:
  1. Ask the Rotator for the next item.
  2. Verify the file exists locally (distributor may still be downloading).
  3. Play it, capture start/end timestamps.
  4. Hand the PlayResult to EventUploader.record().
  5. Repeat.

mpv crash recovery: if mpv fails more than MAX_CRASHES_PER_WINDOW times in
CRASH_WINDOW_SECONDS, re-raise so the outer _run_forever wrapper can restart
the whole process (systemd handles the full restart).
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from auramar_player.config import Config
from auramar_player.events import EventUploader
from auramar_player.rotator import Rotator
from auramar_player.state import PlayerState
from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.player_media")

_MAX_CRASHES_PER_WINDOW = 3
_CRASH_WINDOW_SECONDS = 300
_FALLBACK_SLEEP = 5.0  # seconds to sleep when nothing to play
_MISSING_ASSET_SLEEP = 2.0  # seconds to sleep when the file isn't on disk yet


@dataclass
class PlayResult:
    started_at: str
    ended_at: str
    duration_played_seconds: float
    completed: bool


class MediaPlayer:
    """Plays assets sequentially via mpv (or stub in dev mode)."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._assets_dir = Path(config.storage.assets_dir)
        self._fallback_path = config.display.fallback_asset
        self._fullscreen = config.display.mode == "fullscreen"
        self._player = _make_player(fullscreen=self._fullscreen)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def run_playback_loop(
        self,
        rotator: Rotator,
        event_uploader: EventUploader,
        state: PlayerState,
    ) -> None:
        crash_times: deque[float] = deque()

        while True:
            try:
                await self._play_one(rotator, event_uploader, state)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("playback error", error=str(exc))
                now = asyncio.get_event_loop().time()
                crash_times.append(now)
                # Evict old crashes outside the window
                while crash_times and crash_times[0] < now - _CRASH_WINDOW_SECONDS:
                    crash_times.popleft()
                if len(crash_times) > _MAX_CRASHES_PER_WINDOW:
                    raise RuntimeError(
                        f"mpv crashed {len(crash_times)} times in "
                        f"{_CRASH_WINDOW_SECONDS}s — escalating"
                    ) from exc
                await asyncio.sleep(1.0)

    async def stop(self) -> None:
        await asyncio.to_thread(self._player.stop)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _play_one(
        self,
        rotator: Rotator,
        event_uploader: EventUploader,
        state: PlayerState,
    ) -> None:
        item = rotator.next_item()

        if item is None:
            await self._play_fallback()
            return

        asset_file = self._assets_dir / item.asset_id
        if not asset_file.exists():
            logger.debug("asset not yet on disk, skipping", asset_id=item.asset_id)
            await asyncio.sleep(_MISSING_ASSET_SLEEP)
            return

        result = await self._play_file(str(asset_file))
        state.last_played_asset_id = item.asset_id

        await event_uploader.record(
            client_event_id=str(uuid.uuid4()),
            ad_order_id=item.ad_order_id,
            asset_id=item.asset_id,
            started_at=result.started_at,
            ended_at=result.ended_at,
            duration_played_seconds=result.duration_played_seconds,
            completed=result.completed,
            round_id=rotator.round_id,
        )

    async def _play_file(self, path: str) -> PlayResult:
        started_at = _now_iso()
        logger.debug("playing", path=path)
        duration = await asyncio.to_thread(self._player.play, path)
        ended_at = _now_iso()
        return PlayResult(
            started_at=started_at,
            ended_at=ended_at,
            duration_played_seconds=duration,
            completed=True,
        )

    async def _play_fallback(self) -> None:
        fallback = Path(self._fallback_path)
        if fallback.exists():
            await asyncio.to_thread(self._player.play, str(fallback))
        else:
            await asyncio.sleep(_FALLBACK_SLEEP)


def _now_iso() -> str:
    return datetime.now(tz=UTC).isoformat()


# ------------------------------------------------------------------
# Player backends
# ------------------------------------------------------------------


class _AbstractPlayer:
    def play(self, path: str) -> float:
        """Play path and block until done.  Returns actual duration in seconds."""
        raise NotImplementedError

    def stop(self) -> None:
        pass


class _MpvPlayer(_AbstractPlayer):
    def __init__(self, fullscreen: bool) -> None:
        import mpv  # type: ignore[import-not-found]  # noqa: PLC0415

        self._mpv = mpv.MPV(
            fullscreen=fullscreen,
            vo="gpu" if fullscreen else "x11",
            hwdec="auto",
            log_handler=None,
        )

    def play(self, path: str) -> float:
        self._mpv.play(path)
        self._mpv.wait_for_playback()
        pos = self._mpv.time_pos
        return float(pos) if pos is not None else 0.0

    def stop(self) -> None:
        self._mpv.quit()


class _StubPlayer(_AbstractPlayer):
    """Dev/CI fallback: reads asset duration from filename or sleeps 10s."""

    def play(self, path: str) -> float:
        duration = _guess_duration(path)
        logger.debug("stub player sleeping", path=path, duration_s=duration)
        time.sleep(duration)
        return duration

    def stop(self) -> None:
        pass


def _make_player(*, fullscreen: bool) -> _AbstractPlayer:
    try:
        import mpv  # noqa: F401,PLC0415

        logger.info("mpv available — using real player")
        return _MpvPlayer(fullscreen=fullscreen)
    except (ImportError, OSError):
        logger.warning("mpv not available — using stub player (dev mode)")
        return _StubPlayer()


def _guess_duration(path: str) -> float:
    """Best-effort duration from filename; falls back to 10s."""
    name = Path(path).stem
    for part in reversed(name.split("_")):
        try:
            return float(part.replace("s", ""))
        except ValueError:
            continue
    return 10.0
