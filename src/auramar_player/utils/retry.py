from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.retry")

T = TypeVar("T")


class RetryExhausted(Exception):
    """Raised when all retry attempts are consumed."""


async def retry_with_backoff(
    fn: Callable[[], Awaitable[T]],
    *,
    base_delay: float = 1.0,
    factor: float = 2.0,
    max_delay: float = 600.0,
    max_attempts: int | None = None,
    jitter: float = 0.1,
    retry_on: type[Exception] | tuple[type[Exception], ...] = Exception,
) -> T:
    """Retry an async callable with exponential backoff and jitter.

    Args:
        fn: Async callable to retry.
        base_delay: Initial delay in seconds.
        factor: Multiplier applied to delay on each failure.
        max_delay: Cap on the delay between retries.
        max_attempts: Stop after this many total attempts (None = infinite).
        jitter: Fractional random noise added to delay (±jitter * delay).
        retry_on: Exception type(s) that trigger a retry; others propagate immediately.
    """
    attempt = 0
    while True:
        try:
            return await fn()
        except retry_on as exc:
            attempt += 1
            if max_attempts is not None and attempt >= max_attempts:
                raise RetryExhausted(f"Gave up after {attempt} attempt(s)") from exc

            raw_delay = min(base_delay * (factor ** (attempt - 1)), max_delay)
            noise = raw_delay * random.uniform(-jitter, jitter)
            delay = max(0.0, raw_delay + noise)

            logger.debug(
                "retry scheduled",
                attempt=attempt,
                delay_s=round(delay, 2),
                exc=str(exc),
            )
            await asyncio.sleep(delay)
