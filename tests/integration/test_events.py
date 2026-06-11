"""Integration tests for EventUploader."""

from __future__ import annotations

from pathlib import Path

import pytest
import respx
from httpx import Response

from auramar_player.api_client import AuramarAPIClient
from auramar_player.events import EventUploader
from auramar_player.storage import Storage

BASE = "https://test.auramar.cl/v1"
PLAYER_ID = "test-player-uuid-0000"
EVENTS_URL = f"{BASE}/players/{PLAYER_ID}/playback-events"


@pytest.fixture
async def ctx(tmp_path: Path):  # type: ignore[no-untyped-def]
    storage = Storage(str(tmp_path / "state.db"))
    await storage.open()
    async with AuramarAPIClient(BASE, PLAYER_ID, "0.1.0") as client:
        client.set_api_key("ak_test")
        uploader = EventUploader(client, storage, upload_interval_seconds=30)
        yield uploader, storage
    await storage.close()


async def test_record_buffers_event(ctx: tuple) -> None:  # type: ignore[type-arg]
    uploader, storage = ctx
    await uploader.record(
        client_event_id="evt-001",
        ad_order_id="order-1",
        asset_id="asset-1",
        started_at="2026-05-15T10:00:00Z",
        ended_at="2026-05-15T10:00:15Z",
        duration_played_seconds=15.0,
        completed=True,
    )
    assert await storage.pending_event_count() == 1


@respx.mock
async def test_flush_uploads_and_marks_uploaded(ctx: tuple) -> None:  # type: ignore[type-arg]
    uploader, storage = ctx

    for i in range(3):
        await uploader.record(
            client_event_id=f"evt-{i:03d}",
            ad_order_id="order-1",
            asset_id="asset-1",
            started_at="2026-05-15T10:00:00Z",
            ended_at="2026-05-15T10:00:15Z",
            duration_played_seconds=15.0,
            completed=True,
        )

    respx.post(EVENTS_URL).mock(
        return_value=Response(202, json={"accepted": 3, "duplicates": [], "rejected": []})
    )

    await uploader.flush_all()
    assert await storage.pending_event_count() == 0


@respx.mock
async def test_flush_leaves_events_on_server_error(ctx: tuple) -> None:  # type: ignore[type-arg]
    uploader, storage = ctx

    await uploader.record(
        client_event_id="evt-fail",
        ad_order_id="order-1",
        asset_id="asset-1",
        started_at="2026-05-15T10:00:00Z",
        ended_at="2026-05-15T10:00:15Z",
        duration_played_seconds=15.0,
        completed=True,
    )

    respx.post(EVENTS_URL).mock(
        return_value=Response(500, json={"error": {"code": "err", "message": "down"}})
    )

    await uploader._flush()  # type: ignore[attr-defined]
    # Event should still be pending for retry
    assert await storage.pending_event_count() == 1


@respx.mock
async def test_eager_flush_on_threshold(ctx: tuple) -> None:  # type: ignore[type-arg]
    uploader, storage = ctx

    respx.post(EVENTS_URL).mock(
        return_value=Response(202, json={"accepted": 20, "duplicates": [], "rejected": []})
    )

    # Record 20 events — should trigger eager flush
    for i in range(20):
        await uploader.record(
            client_event_id=f"eager-{i:03d}",
            ad_order_id="order-1",
            asset_id="asset-1",
            started_at="2026-05-15T10:00:00Z",
            ended_at="2026-05-15T10:00:15Z",
            duration_played_seconds=15.0,
            completed=True,
        )

    assert await storage.pending_event_count() == 0
