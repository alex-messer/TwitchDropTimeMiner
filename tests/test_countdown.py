from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import countdown
from countdown import MinuteCountdown


def drop(remaining_minutes: int = 5) -> SimpleNamespace:
    return SimpleNamespace(remaining_minutes=remaining_minutes)


@pytest.fixture
def on_change():
    return MagicMock(name="on_change")


@pytest.fixture
def timer(on_change):
    return MinuteCountdown(on_change)


@pytest.mark.parametrize("shown, kwargs, seconds", [
    (None, {}, 0),
    (drop(), {"countdown": False}, 60),
    (drop(), {"countdown": False, "subone": True}, 0),
    (drop(remaining_minutes=0), {}, 60),
])
def test_seconds_without_counting_down(timer, on_change, shown, kwargs, seconds):
    timer.show(shown, **kwargs)
    assert timer.seconds == seconds
    assert timer.drop is shown
    # nothing is counting down, so there's nothing to wait for
    assert timer.almost_done
    on_change.assert_called()


def test_counts_down_the_whole_minute(timer, on_change, monkeypatch):
    waits = []

    async def sleep(delay, real_sleep=asyncio.sleep):
        waits.append(delay)
        await real_sleep(0)

    monkeypatch.setattr(countdown.asyncio, "sleep", sleep)

    async def main():
        timer.show(drop())
        assert not timer.almost_done
        await timer._task
        assert timer.seconds == 0 and timer.almost_done

    asyncio.run(main())
    assert waits == [1] * 60
    assert on_change.call_count == 61


def test_almost_done_shortly_before_the_end(timer):
    async def main():
        timer.show(drop())
        timer.seconds = timer.ALMOST_DONE_SECONDS + 1
        assert not timer.almost_done
        timer.seconds = timer.ALMOST_DONE_SECONDS
        assert timer.almost_done
        timer.stop()

    asyncio.run(main())


def test_stop_ends_counting_down(timer):
    async def main():
        timer.show(drop())
        task = timer._task
        timer.stop()
        timer.stop()  # stopping twice is harmless
        await asyncio.wait([task])
        assert task.cancelled() and timer.almost_done

    asyncio.run(main())


@pytest.mark.parametrize("seconds, minutes, remaining", [
    (60, 5, 300),  # a full minute isn't subtracted yet
    (59, 5, 299),
    (0, 5, 240),
    (30, 0, 30),
])
def test_remaining_time(timer, seconds, minutes, remaining):
    timer.seconds = seconds
    assert timer.remaining(minutes) == remaining
