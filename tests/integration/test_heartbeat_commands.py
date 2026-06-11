"""Integration tests for HeartbeatLoop and CommandExecutor."""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

import pytest
import respx
from httpx import Response

from auramar_player.api_client import AuramarAPIClient, Command
from auramar_player.commands import CommandExecutor
from auramar_player.config import (
    Config,
    DisplayConfig,
    LoggingConfig,
    PlayerConfig,
    ServerConfig,
    StorageConfig,
)
from auramar_player.distributor import AssetDistributor
from auramar_player.events import EventUploader
from auramar_player.heartbeat import HeartbeatLoop
from auramar_player.scheduler import ScheduleFetcher
from auramar_player.state import PlayerState
from auramar_player.storage import Storage
from auramar_player.system_info import SystemInfo

BASE = "https://test.auramar.cl/v1"
PLAYER_ID = "test-player-uuid-0000"
HEARTBEAT_URL = f"{BASE}/players/{PLAYER_ID}/heartbeat"


def _make_config(tmp_path: Path) -> Config:
    return Config(
        player=PlayerConfig(id=PLAYER_ID, api_key="ak_test"),
        server=ServerConfig(base_url=BASE),
        storage=StorageConfig(
            sqlite_path=str(tmp_path / "state.db"),
            assets_dir=str(tmp_path / "assets"),
        ),
        display=DisplayConfig(),
        logging=LoggingConfig(),
    )


@pytest.fixture
async def ctx(tmp_path: Path):  # type: ignore[no-untyped-def]
    config = _make_config(tmp_path)
    storage = Storage(config.storage.sqlite_path)
    await storage.open()
    async with AuramarAPIClient(BASE, PLAYER_ID, "0.1.0") as client:
        client.set_api_key("ak_test")
        state = PlayerState()
        sys_info = SystemInfo(config.storage.assets_dir)
        event_uploader = EventUploader(client, storage)
        heartbeat = HeartbeatLoop(
            client, storage, sys_info, event_uploader, state, default_interval=60
        )
        scheduler = ScheduleFetcher(client, storage, config)
        distributor = AssetDistributor(client, storage, config)
        executor = CommandExecutor(client, scheduler, distributor, state)
        yield heartbeat, executor, state, storage
    await storage.close()


@respx.mock
async def test_heartbeat_populates_command_queue(ctx: tuple) -> None:  # type: ignore[type-arg]
    heartbeat, _, state, _ = ctx

    respx.post(HEARTBEAT_URL).mock(
        return_value=Response(
            200,
            json={
                "received_at": "2026-05-15T10:00:00Z",
                "next_heartbeat_in_seconds": 60,
                "commands": [
                    {
                        "id": "cmd-001",
                        "kind": "resync_schedule",
                        "issued_at": "2026-05-15T09:59:00Z",
                        "payload": {},
                    }
                ],
            },
        )
    )

    await heartbeat._send()  # type: ignore[attr-defined]
    assert state.command_queue.qsize() == 1
    cmd = state.command_queue.get_nowait()
    assert cmd.kind == "resync_schedule"
    assert cmd.id == "cmd-001"


@respx.mock
async def test_heartbeat_adjusts_interval(ctx: tuple) -> None:  # type: ignore[type-arg]
    heartbeat, _, _, _ = ctx

    respx.post(HEARTBEAT_URL).mock(
        return_value=Response(
            200,
            json={
                "received_at": "2026-05-15T10:00:00Z",
                "next_heartbeat_in_seconds": 15,
                "commands": [],
            },
        )
    )

    await heartbeat._send()  # type: ignore[attr-defined]
    assert heartbeat._interval == 15  # type: ignore[attr-defined]


@respx.mock
async def test_command_resync_schedule_sets_event(ctx: tuple) -> None:  # type: ignore[type-arg]
    _, executor, state, _ = ctx

    respx.post(f"{BASE}/players/{PLAYER_ID}/commands/cmd-resync/ack").mock(
        return_value=Response(204)
    )

    state.command_queue.put_nowait(Command(id="cmd-resync", kind="resync_schedule", issued_at=""))

    # Run executor for one tick
    task = asyncio.create_task(executor.run())
    await asyncio.sleep(0.05)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task

    assert state.resync_schedule.is_set()


@respx.mock
async def test_command_resync_distributions_sets_event(ctx: tuple) -> None:  # type: ignore[type-arg]
    _, executor, state, _ = ctx

    respx.post(f"{BASE}/players/{PLAYER_ID}/commands/cmd-dist/ack").mock(
        return_value=Response(204)
    )

    state.command_queue.put_nowait(
        Command(id="cmd-dist", kind="resync_distributions", issued_at="")
    )

    task = asyncio.create_task(executor.run())
    await asyncio.sleep(0.05)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task

    assert state.resync_distributions.is_set()


@respx.mock
async def test_unknown_command_is_skipped(ctx: tuple) -> None:  # type: ignore[type-arg]
    _, executor, state, _ = ctx

    respx.post(f"{BASE}/players/{PLAYER_ID}/commands/cmd-unk/ack").mock(
        return_value=Response(204)
    )

    state.command_queue.put_nowait(Command(id="cmd-unk", kind="fly_to_moon", issued_at=""))

    task = asyncio.create_task(executor.run())
    await asyncio.sleep(0.05)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    # No assertion — just verifies no exception was raised
