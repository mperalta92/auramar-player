"""Shared mutable state passed across async loops.

Created once inside the running event loop so asyncio primitives work correctly.
"""

from __future__ import annotations

import asyncio

from auramar_player.api_client import Command


class PlayerState:
    def __init__(self) -> None:
        self.last_played_asset_id: str | None = None
        self.current_schedule_date: str | None = None

        # On-demand re-sync signals (set by command executor, awaited by each loop)
        self.resync_schedule = asyncio.Event()
        self.resync_distributions = asyncio.Event()

        # Command queue: filled by heartbeat loop, drained by command executor
        self.command_queue: asyncio.Queue[Command] = asyncio.Queue()
