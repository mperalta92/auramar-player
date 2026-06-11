"""System telemetry for the heartbeat payload.

All calls are synchronous and expected to complete in < 10ms.
Returns None for metrics that cannot be read on the current platform.
"""

from __future__ import annotations

from pathlib import Path

import psutil

from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.system_info")


class SystemInfo:
    def __init__(self, assets_dir: str) -> None:
        self._assets_dir = assets_dir

    def cpu_pct(self) -> float | None:
        try:
            return float(psutil.cpu_percent(interval=0.1))
        except Exception:
            return None

    def mem_pct(self) -> float | None:
        try:
            return float(psutil.virtual_memory().percent)
        except Exception:
            return None

    def disk_pct(self) -> float | None:
        try:
            return float(psutil.disk_usage(self._assets_dir).percent)
        except (Exception, FileNotFoundError):
            try:
                return float(psutil.disk_usage("/").percent)
            except Exception:
                return None

    def temperature_c(self) -> float | None:
        """CPU temperature — reads from sysfs (Pi) or psutil sensors."""
        sysfs = Path("/sys/class/thermal/thermal_zone0/temp")
        if sysfs.exists():
            try:
                return int(sysfs.read_text().strip()) / 1000.0
            except Exception:
                pass
        try:
            sensors = psutil.sensors_temperatures()
            for entries in sensors.values():
                if entries:
                    return float(entries[0].current)
        except (AttributeError, Exception):
            pass
        return None

    def wifi_rssi_dbm(self) -> int | None:
        """Read WiFi RSSI from /proc/net/wireless (Linux/Pi only)."""
        try:
            text = Path("/proc/net/wireless").read_text()
            for line in text.splitlines()[2:]:
                parts = line.split()
                if len(parts) >= 4:
                    return int(float(parts[3].rstrip(".")))
        except Exception:
            pass
        return None

    def network_quality(self) -> str:
        rssi = self.wifi_rssi_dbm()
        if rssi is None:
            return "unknown"
        if rssi >= -60:
            return "good"
        if rssi >= -75:
            return "fair"
        return "poor"
