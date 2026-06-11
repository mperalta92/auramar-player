from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _set_required_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure tests don't accidentally read /etc/auramar/config.toml."""
    monkeypatch.setenv("AURAMAR_CONFIG_PATH", "/nonexistent/path.toml")
    monkeypatch.setenv("AURAMAR_PLAYER_ID", "test-player-uuid-0000")
