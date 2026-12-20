"""Tests for replay verification."""

import pytest
from app.services.replay import replay_check


@pytest.mark.asyncio
async def test_replay_confirms_consistent_finding():
    """A finding that reproduces every replay is confirmed."""

    async def check():
        return True

    status = await replay_check(check, max_replays=2)
    assert status == "confirmed"


@pytest.mark.asyncio
async def test_replay_unconfirmed_never_reproduces():
    """A finding that never reproduces is unconfirmed."""

    async def check():
        return False

    status = await replay_check(check, max_replays=2)
    assert status == "unconfirmed"


@pytest.mark.asyncio
async def test_replay_flaky_inconsistent():
    """A finding that reproduces inconsistently is flaky."""

    call_count = 0

    async def check():
        nonlocal call_count
        call_count += 1
        return call_count == 1  # True first time, False second

    status = await replay_check(check, max_replays=2)
    assert status == "flaky"


@pytest.mark.asyncio
async def test_replay_exception_is_unconfirmed():
    """A check that raises exceptions is unconfirmed."""

    async def check():
        raise RuntimeError("boom")

    status = await replay_check(check, max_replays=2)
    assert status == "unconfirmed"
