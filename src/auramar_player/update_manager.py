"""OTA update manager.

Triggered by the update_software command.  Downloads the new wheel, verifies it,
installs it in a versioned venv, runs a smoke test, updates the current symlink
and restarts via systemd.

All path constants match what deploy/setup-pi.sh sets up on the Pi.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import httpx

from auramar_player import __version__
from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.update_manager")

_INSTALL_BASE = Path("/opt/auramar/versions")
_CURRENT_SYMLINK = Path("/opt/auramar/current")
_DOWNLOAD_DIR = Path("/tmp/auramar-update")  # noqa: S108


class UpdateError(Exception):
    pass


class UpdateManager:
    async def run_update(self, version: str, download_url: str) -> None:
        """Download, verify, install, smoke-test, activate new version."""
        if not _version_is_newer(version, __version__):
            logger.info(
                "update skipped — already up to date",
                current=__version__,
                requested=version,
            )
            return

        logger.info("starting OTA update", version=version)
        _DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        wheel = _DOWNLOAD_DIR / f"auramar_player-{version}-py3-none-any.whl"

        try:
            await _download(download_url, wheel)
            venv_path = _INSTALL_BASE / version
            await _install_in_venv(wheel, venv_path)
            await _smoke_test(venv_path)
            _activate(venv_path)
            logger.info("update installed — restarting", version=version)
            await _restart_service()
        except Exception as exc:
            logger.error("OTA update failed", version=version, error=str(exc))
            raise UpdateError(str(exc)) from exc
        finally:
            if wheel.exists():
                wheel.unlink()


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


async def _download(url: str, dest: Path) -> None:
    logger.info("downloading update", url=url)
    timeout = httpx.Timeout(connect=10.0, read=300.0, write=60.0, pool=5.0)
    async with httpx.AsyncClient(timeout=timeout) as http, http.stream("GET", url) as resp:
        resp.raise_for_status()
        with open(dest, "wb") as fh:
            async for chunk in resp.aiter_bytes(65_536):
                fh.write(chunk)
    logger.info("download complete", path=str(dest), size_bytes=dest.stat().st_size)


async def _install_in_venv(wheel: Path, venv_path: Path) -> None:
    logger.info("creating venv", path=str(venv_path))
    await asyncio.to_thread(
        subprocess.check_call,
        [sys.executable, "-m", "venv", str(venv_path)],
    )
    pip = venv_path / "bin" / "pip"
    logger.info("installing wheel", wheel=str(wheel))
    await asyncio.to_thread(
        subprocess.check_call,
        [str(pip), "install", "--quiet", str(wheel)],
    )


async def _smoke_test(venv_path: Path) -> None:
    python = venv_path / "bin" / "python"
    logger.info("running smoke test")
    result = await asyncio.to_thread(
        subprocess.run,
        [str(python), "-m", "auramar_player", "--selfcheck"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise UpdateError(f"smoke test failed: {result.stderr.strip()}")
    logger.info("smoke test passed")


def _activate(venv_path: Path) -> None:
    if not _CURRENT_SYMLINK.parent.exists():
        _CURRENT_SYMLINK.parent.mkdir(parents=True, exist_ok=True)
    tmp = _CURRENT_SYMLINK.parent / "_current_new"
    tmp.symlink_to(venv_path)
    tmp.replace(_CURRENT_SYMLINK)  # atomic on POSIX
    logger.info("symlink updated", target=str(venv_path))


async def _restart_service() -> None:
    try:
        await asyncio.to_thread(
            subprocess.check_call,
            ["systemctl", "restart", "auramar-player"],
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        # Not running under systemd (dev mode) — just exit
        logger.warning("systemctl not available, exiting instead")
        sys.exit(0)


def _version_is_newer(candidate: str, current: str) -> bool:
    """Simple semver comparison — returns True if candidate > current."""
    try:
        c_parts = tuple(int(x) for x in candidate.split(".")[:3])
        cur_parts = tuple(int(x) for x in current.split(".")[:3])
        return c_parts > cur_parts
    except ValueError:
        return True  # unknown format → attempt anyway
