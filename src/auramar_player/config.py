from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

_DEFAULT_CONFIG_PATH = Path("/etc/auramar/config.toml")


@dataclass
class PlayerConfig:
    id: str
    provisioning_code: str = ""
    api_key: str = ""


@dataclass
class ServerConfig:
    base_url: str = "https://api.auramar.cl/v1"
    heartbeat_interval_seconds: int = 60
    event_upload_interval_seconds: int = 30


@dataclass
class StorageConfig:
    assets_dir: str = "/var/lib/auramar/assets"
    sqlite_path: str = "/var/lib/auramar/state.db"
    max_disk_usage_pct: int = 80


@dataclass
class DisplayConfig:
    mode: str = "fullscreen"  # fullscreen | windowed
    orientation: str = "portrait"
    fallback_asset: str = "/etc/auramar/fallback.png"


@dataclass
class LoggingConfig:
    level: str = "INFO"
    journald: bool = False


@dataclass
class Config:
    player: PlayerConfig
    server: ServerConfig = field(default_factory=ServerConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    display: DisplayConfig = field(default_factory=DisplayConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def load_config(config_path: Path | None = None) -> Config:
    """Load config from TOML file and environment variables.

    Precedence: env vars > config.toml > defaults.
    The config file path is resolved from AURAMAR_CONFIG_PATH or defaults to
    /etc/auramar/config.toml (skipped silently if absent in dev).
    """
    path = config_path or Path(os.getenv("AURAMAR_CONFIG_PATH", str(_DEFAULT_CONFIG_PATH)))

    toml: dict[str, dict[str, object]] = {}
    if path.exists():
        with open(path, "rb") as fh:
            toml = tomllib.load(fh)

    p = toml.get("player", {})
    s = toml.get("server", {})
    st = toml.get("storage", {})
    d = toml.get("display", {})
    lg = toml.get("logging", {})

    # player.id is required — check env first, then toml, then fail clearly
    player_id = os.getenv("AURAMAR_PLAYER_ID") or str(p.get("id", ""))
    if not player_id:
        raise ValueError(
            "player.id is required. Set AURAMAR_PLAYER_ID or [player].id in config.toml"
        )

    return Config(
        player=PlayerConfig(
            id=player_id,
            provisioning_code=(
                os.getenv("AURAMAR_PLAYER_PROVISIONING_CODE")
                or str(p.get("provisioning_code", ""))
            ),
            api_key=(
                os.getenv("AURAMAR_PLAYER_API_KEY") or str(p.get("api_key", ""))
            ),
        ),
        server=ServerConfig(
            base_url=(
                os.getenv("AURAMAR_SERVER_BASE_URL") or str(s.get("base_url", "https://api.auramar.cl/v1"))
            ),
            heartbeat_interval_seconds=int(
                os.getenv("AURAMAR_SERVER_HEARTBEAT_INTERVAL_SECONDS")
                or str(s.get("heartbeat_interval_seconds", 60))
            ),
            event_upload_interval_seconds=int(
                os.getenv("AURAMAR_SERVER_EVENT_UPLOAD_INTERVAL_SECONDS")
                or str(s.get("event_upload_interval_seconds", 30))
            ),
        ),
        storage=StorageConfig(
            assets_dir=(
                os.getenv("AURAMAR_STORAGE_ASSETS_DIR")
                or str(st.get("assets_dir", "/var/lib/auramar/assets"))
            ),
            sqlite_path=(
                os.getenv("AURAMAR_STORAGE_SQLITE_PATH")
                or str(st.get("sqlite_path", "/var/lib/auramar/state.db"))
            ),
            max_disk_usage_pct=int(
                os.getenv("AURAMAR_STORAGE_MAX_DISK_USAGE_PCT")
                or str(st.get("max_disk_usage_pct", 80))
            ),
        ),
        display=DisplayConfig(
            mode=(
                os.getenv("AURAMAR_DISPLAY_MODE") or str(d.get("mode", "fullscreen"))
            ),
            orientation=(
                os.getenv("AURAMAR_DISPLAY_ORIENTATION") or str(d.get("orientation", "portrait"))
            ),
            fallback_asset=(
                os.getenv("AURAMAR_DISPLAY_FALLBACK_ASSET")
                or str(d.get("fallback_asset", "/etc/auramar/fallback.png"))
            ),
        ),
        logging=LoggingConfig(
            level=(
                os.getenv("AURAMAR_LOGGING_LEVEL") or str(lg.get("level", "INFO"))
            ),
            journald=_parse_bool(
                os.getenv("AURAMAR_LOGGING_JOURNALD")
                or str(lg.get("journald", False))
            ),
        ),
    )


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in ("1", "true", "yes", "on")
