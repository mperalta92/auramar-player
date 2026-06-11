from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta


class Clock(ABC):
    """Abstract clock — swap with FakeClock in tests to control time."""

    @abstractmethod
    def now(self) -> datetime: ...

    @abstractmethod
    def now_iso(self) -> str: ...


class SystemClock(Clock):
    def now(self) -> datetime:
        return datetime.now(tz=UTC)

    def now_iso(self) -> str:
        return self.now().isoformat()


class FakeClock(Clock):
    """Fixed clock for deterministic tests."""

    def __init__(self, fixed: datetime) -> None:
        self._fixed = fixed

    def now(self) -> datetime:
        return self._fixed

    def now_iso(self) -> str:
        return self._fixed.isoformat()

    def advance(self, seconds: float) -> None:
        self._fixed = self._fixed + timedelta(seconds=seconds)
