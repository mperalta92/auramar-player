"""First-boot provisioning: exchange provisioning_code → api_key.

Called once per physical player.  After success the api_key is persisted to
storage so subsequent boots skip this step entirely.
"""

from __future__ import annotations

import socket

from auramar_player.api_client import AuramarAPIClient, AuthError, ConflictError
from auramar_player.config import Config
from auramar_player.storage import Storage
from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.provisioning")

_API_KEY_STATE_KEY = "api_key"


async def load_api_key(storage: Storage) -> str | None:
    """Return the persisted api_key, or None if not yet provisioned."""
    return await storage.get_player_state(_API_KEY_STATE_KEY)


async def ensure_provisioned(
    config: Config,
    storage: Storage,
    client: AuramarAPIClient,
) -> str:
    """Return the api_key, running provisioning if necessary.

    Flow:
      1. Check storage for an existing api_key — happy path on reboots.
      2. Fall back to config (env / toml) for the api_key — handles manual injection.
      3. If still empty, run the provisioning exchange using provisioning_code.
      4. Persist the new api_key to storage and update the client.

    Raises:
        RuntimeError: if neither api_key nor provisioning_code is available.
        ConflictError: if the provisioning_code was already consumed (409).
        AuthError: if the server rejects the provisioning request.
    """
    # 1. Persisted key from previous boot
    stored_key = await load_api_key(storage)
    if stored_key:
        logger.info("api_key loaded from storage")
        client.set_api_key(stored_key)
        return stored_key

    # 2. Key injected via config / env (e.g. for dev or manual re-keying)
    if config.player.api_key:
        logger.info("api_key loaded from config")
        await storage.set_player_state(_API_KEY_STATE_KEY, config.player.api_key)
        client.set_api_key(config.player.api_key)
        return config.player.api_key

    # 3. First boot: exchange provisioning_code
    if not config.player.provisioning_code:
        raise RuntimeError(
            "No api_key or provisioning_code found.  "
            "Set AURAMAR_PLAYER_API_KEY or AURAMAR_PLAYER_PROVISIONING_CODE."
        )

    logger.info("provisioning player", player_id=config.player.id)
    try:
        result = await client.provision(
            config.player.provisioning_code,
            hardware_version=_detect_hardware(),
        )
    except ConflictError:
        logger.error(
            "provisioning_code already consumed — player cannot self-provision. "
            "Requires manual intervention (re-provisioning from the staff panel)."
        )
        raise
    except AuthError:
        logger.error("provisioning rejected by server — check player_id and provisioning_code")
        raise

    logger.info(
        "provisioned",
        building_id=result.building_id,
        elevator_label=result.elevator_label,
        timezone=result.timezone,
    )

    # 4. Persist and activate the new key
    await storage.set_player_state(_API_KEY_STATE_KEY, result.api_key)
    client.set_api_key(result.api_key)
    return result.api_key


def _detect_hardware() -> str | None:
    """Best-effort hardware version string for the provision payload."""
    try:
        with open("/proc/device-tree/model") as f:
            model = f.read().strip().rstrip("\x00")
            if "Raspberry Pi 4" in model:
                return "rpi4"
            return model[:32]
    except OSError:
        return None


def _detect_hostname() -> str:
    return socket.gethostname()
