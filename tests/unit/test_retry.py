from __future__ import annotations

import pytest

from auramar_player.utils.retry import RetryExhausted, retry_with_backoff


async def test_succeeds_on_first_attempt() -> None:
    calls = 0

    async def ok() -> str:
        nonlocal calls
        calls += 1
        return "done"

    result = await retry_with_backoff(ok, base_delay=0.0)
    assert result == "done"
    assert calls == 1


async def test_retries_until_success() -> None:
    attempts = 0

    async def flaky() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise ValueError("not yet")
        return "ok"

    result = await retry_with_backoff(flaky, base_delay=0.0, max_attempts=5)
    assert result == "ok"
    assert attempts == 3


async def test_raises_after_max_attempts() -> None:
    async def always_fails() -> None:
        raise RuntimeError("boom")

    with pytest.raises(RetryExhausted):
        await retry_with_backoff(always_fails, base_delay=0.0, max_attempts=3)


async def test_non_retryable_exception_propagates_immediately() -> None:
    calls = 0

    async def raises_type_error() -> None:
        nonlocal calls
        calls += 1
        raise TypeError("wrong type")

    with pytest.raises(TypeError):
        await retry_with_backoff(
            raises_type_error,
            base_delay=0.0,
            max_attempts=10,
            retry_on=ValueError,  # only retry ValueError
        )

    assert calls == 1  # didn't retry
