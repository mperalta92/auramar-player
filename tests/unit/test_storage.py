from __future__ import annotations

import pytest

from auramar_player.storage import Storage


@pytest.fixture
async def storage(tmp_path: pytest.TempPathFactory) -> Storage:  # type: ignore[type-arg]
    db = Storage(str(tmp_path / "test.db"))
    await db.open()
    yield db  # type: ignore[misc]
    await db.close()


async def test_player_state_roundtrip(storage: Storage) -> None:
    await storage.set_player_state("api_key", "ak_test123")
    value = await storage.get_player_state("api_key")
    assert value == "ak_test123"


async def test_player_state_missing(storage: Storage) -> None:
    assert await storage.get_player_state("nonexistent") is None


async def test_player_state_update(storage: Storage) -> None:
    await storage.set_player_state("k", "v1")
    await storage.set_player_state("k", "v2")
    assert await storage.get_player_state("k") == "v2"


async def test_schedule_cache_roundtrip(storage: Storage) -> None:
    payload = {
        "player_id": "p1",
        "date": "2026-05-15",
        "items": [{"asset_id": "a1", "weight": 1.0}],
    }
    await storage.save_schedule("p1", "2026-05-15", payload, "2026-05-14T03:00:00Z")

    cached = await storage.get_schedule("p1", "2026-05-15")
    assert cached is not None
    assert cached["date"] == "2026-05-15"
    assert len(cached["items"]) == 1


async def test_schedule_cache_miss(storage: Storage) -> None:
    assert await storage.get_schedule("p1", "1970-01-01") is None


async def test_schedule_cache_upsert(storage: Storage) -> None:
    await storage.save_schedule("p1", "2026-05-15", {"v": 1}, "t1")
    await storage.save_schedule("p1", "2026-05-15", {"v": 2}, "t2")
    cached = await storage.get_schedule("p1", "2026-05-15")
    assert cached is not None
    assert cached["v"] == 2


async def test_asset_state_upsert(storage: Storage) -> None:
    await storage.upsert_asset_state("asset-1", "downloading")
    row = await storage.get_asset_state("asset-1")
    assert row is not None
    assert row["state"] == "downloading"

    await storage.upsert_asset_state(
        "asset-1",
        "downloaded",
        downloaded_at="2026-05-15T10:00:00Z",
        checksum_ok=True,
        bytes_local=1024,
    )
    row = await storage.get_asset_state("asset-1")
    assert row is not None
    assert row["state"] == "downloaded"
    assert row["checksum_ok"] == 1
    assert row["bytes_local"] == 1024


async def test_event_buffer_queue_and_mark(storage: Storage) -> None:
    await storage.buffer_event(
        client_event_id="evt-001",
        ad_order_id="order-1",
        asset_id="asset-1",
        started_at="2026-05-15T10:00:00Z",
        ended_at="2026-05-15T10:00:15Z",
        duration_played_seconds=15.0,
        completed=True,
    )
    await storage.buffer_event(
        client_event_id="evt-002",
        ad_order_id="order-1",
        asset_id="asset-2",
        started_at="2026-05-15T10:00:15Z",
        ended_at="2026-05-15T10:00:30Z",
        duration_played_seconds=15.0,
        completed=True,
    )

    pending = await storage.get_pending_events()
    assert len(pending) == 2
    assert await storage.pending_event_count() == 2

    await storage.mark_events_uploaded(["evt-001"])

    pending = await storage.get_pending_events()
    assert len(pending) == 1
    assert pending[0]["client_event_id"] == "evt-002"
    assert await storage.pending_event_count() == 1


async def test_event_buffer_ignores_duplicate_id(storage: Storage) -> None:
    for _ in range(3):
        await storage.buffer_event(
            client_event_id="evt-dup",
            ad_order_id=None,
            asset_id="asset-1",
            started_at="2026-05-15T10:00:00Z",
            ended_at=None,
            duration_played_seconds=None,
            completed=False,
        )

    assert await storage.pending_event_count() == 1


async def test_downloaded_asset_ids(storage: Storage) -> None:
    await storage.upsert_asset_state("a1", "downloaded", checksum_ok=True)
    await storage.upsert_asset_state("a2", "downloading")
    await storage.upsert_asset_state("a3", "downloaded", checksum_ok=False)

    ids = await storage.get_downloaded_asset_ids()
    assert ids == ["a1"]
