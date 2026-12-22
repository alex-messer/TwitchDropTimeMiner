from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections import abc

    from inventory import TimedDrop


class MinuteCountdown:
    """
    Counts down the seconds of the minute that's currently being mined.

    Twitch reports the progress once per minute. When the countdown is almost done and there
    was no report, the miner asks for the progress on its own.
    """
    ALMOST_DONE_SECONDS = 10

    def __init__(self, on_change: abc.Callable[[], None]) -> None:
        self._on_change = on_change
        self._task: asyncio.Task[None] | None = None
        self.drop: TimedDrop | None = None
        self.seconds: int = 0

    @property
    def is_running(self) -> bool:
        return self._task is not None

    @property
    def almost_done(self) -> bool:
        return not self.is_running or self.seconds <= self.ALMOST_DONE_SECONDS

    def remaining(self, minutes: int) -> int:
        """
        Converts the remaining minutes to seconds, with the current minute being counted down.
        """
        if self.seconds < 60 and minutes > 0:
            minutes -= 1
        return minutes * 60 + self.seconds % 60

    def show(
        self, drop: TimedDrop | None, *, countdown: bool = True, subone: bool = False
    ) -> None:
        self.stop()
        self.drop = drop
        if drop is None or (subone and not countdown):
            # subone displays the remaining time with the current minute already subtracted,
            # because the first watch payload returns with a time update that does the same
            self._set(0)
            return
        self._set(60)
        # NOTE: At 0 drop minutes there's nothing to count down, and the seconds have to stay
        # at 60, to avoid subtracting a minute from the campaign minutes.
        if countdown and drop.remaining_minutes > 0:
            self._task = asyncio.create_task(self._run())

    def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    def _set(self, seconds: int) -> None:
        self.seconds = seconds
        self._on_change()

    async def _run(self) -> None:
        while self.seconds > 0:
            await asyncio.sleep(1)
            self._set(self.seconds - 1)
        self._task = None
