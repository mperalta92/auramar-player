from __future__ import annotations

from pathlib import Path

import pytest

from auramar_player.config import load_config


def test_loads_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AURAMAR_PLAYER_ID", "env-player-id")
    monkeypatch.setenv("AURAMAR_SERVER_BASE_URL", "http://localhost:9000/v1")
    monkeypatch.setenv("AURAMAR_DISPLAY_MODE", "windowed")

    cfg = load_config()

    assert cfg.player.id == "env-player-id"
    assert cfg.server.base_url == "http://localhost:9000/v1"
    assert cfg.display.mode == "windowed"


def test_missing_player_id_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AURAMAR_PLAYER_ID", raising=False)

    with pytest.raises(ValueError, match="player.id is required"):
        load_config()


def test_loads_from_toml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        """
[player]
id = "toml-player-id"
api_key = "ak_test123"

[server]
base_url = "https://api.example.com/v1"
heartbeat_interval_seconds = 30
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("AURAMAR_CONFIG_PATH", str(config_file))
    monkeypatch.delenv("AURAMAR_PLAYER_ID", raising=False)

    cfg = load_config()

    assert cfg.player.id == "toml-player-id"
    assert cfg.player.api_key == "ak_test123"
    assert cfg.server.base_url == "https://api.example.com/v1"
    assert cfg.server.heartbeat_interval_seconds == 30


def test_env_overrides_toml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        """
[player]
id = "toml-player-id"

[server]
base_url = "https://toml.example.com/v1"
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("AURAMAR_CONFIG_PATH", str(config_file))
    monkeypatch.setenv("AURAMAR_PLAYER_ID", "env-overrides")
    monkeypatch.setenv("AURAMAR_SERVER_BASE_URL", "https://env.example.com/v1")

    cfg = load_config()

    assert cfg.player.id == "env-overrides"
    assert cfg.server.base_url == "https://env.example.com/v1"


def test_defaults_without_toml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AURAMAR_PLAYER_ID", "default-test-player")

    cfg = load_config()

    assert cfg.server.heartbeat_interval_seconds == 60
    assert cfg.storage.max_disk_usage_pct == 80
    assert cfg.display.orientation == "portrait"
    assert cfg.logging.level == "INFO"
    assert cfg.logging.journald is False
