"""Integration tests for ScheduleFetcher against a mocked server."""

from __future__ import annotations

from pathlib import Path

import pytest
import respx
from httpx import Response

from auramar_player.api_client import AuramarAPIClient
from auramar_player.config import (
    Config,
    DisplayConfig,
    LoggingConfig,
    PlayerConfig,
    ServerConfig,
    StorageConfig,
)
from auramar_player.scheduler import ScheduleFetcher
from auramar_player.storage import Storage

BASE = "https://test.auramar.cl/v1"
PLAYER_ID = "test-player-uuid-0000"


def _make_config(tmp_path: Path) -> Config:
    return Config(
        player=PlayerConfig(id=PLAYER_ID, api_key="ak_test"),
        server=ServerConfig(base_url=BASE),
        storage=StorageConfig(sqlite_path=str(tmp_path / "state.db")),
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
        yield ScheduleFetcher(client, storage, config), storage
    await storage.close()


@respx.mock
async def test_fetch_returns_items(ctx: tuple) -> None:  # type: ignore[type-arg]
    fetcher, _ = ctx
    respx.get(f"{BASE}/players/{PLAYER_ID}/schedule").mock(
        return_value=Response(
            200,
            json={
                "player_id": PLAYER_ID,
                "date": "2026-05-15",
                "generated_at": "2026-05-14T03:00:00Z",
                "policy": "round_robin_no_replacement",
                "items": [
                    {"ad_order_id": "o1", "asset_id": "a1", "weight": 1.0},
                    {"ad_order_id": "o2", "asset_id": "a2", "weight": 2.0},
                ],
            },
        )
    )

    items = await fetcher._fetch_with_cache_fallback("2026-05-15")  # type: ignore[attr-defined]
    assert len(items) == 2
    assert items[0].asset_id == "a1"
    assert items[1].weight == 2.0


@respx.mock
async def test_fetch_falls_back_to_cache_on_server_error(ctx: tuple) -> None:  # type: ignore[type-arg]
    fetcher, storage = ctx

    # Seed the cache
    await storage.save_schedule(
        PLAYER_ID,
        "2026-05-15",
        {
            "player_id": PLAYER_ID,
            "date": "2026-05-15",
            "generated_at": "2026-05-14T03:00:00Z",
            "policy": "round_robin_no_replacement",
            "items": [{"ad_order_id": "o1", "asset_id": "cached-asset", "weight": 1.0}],
        },
        "2026-05-14T03:00:00Z",
    )

    # Server returns 500
    respx.get(f"{BASE}/players/{PLAYER_ID}/schedule").mock(
        return_value=Response(500, json={"error": {"code": "server_error", "message": "oops"}})
    )

    items = await fetcher._fetch_with_cache_fallback("2026-05-15")  # type: ignore[attr-defined]
    assert len(items) == 1
    assert items[0].asset_id == "cached-asset"


@respx.mock
async def test_fetch_returns_empty_when_no_cache_and_server_down(ctx: tuple) -> None:  # type: ignore[type-arg]
    fetcher, _ = ctx
    respx.get(f"{BASE}/players/{PLAYER_ID}/schedule").mock(
        return_value=Response(500, json={"error": {"code": "err", "message": "down"}})
    )

    items = await fetcher._fetch_with_cache_fallback("1970-01-01")  # type: ignore[attr-defined]
    assert items == []
