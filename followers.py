from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from dataclasses import dataclass
from typing import Protocol, TYPE_CHECKING

from translate import _

if TYPE_CHECKING:
    from twitch import Twitch
    from channel import Channel


logger = logging.getLogger("TwitchDrops")


@dataclass
class FollowedChannel:
    """A followed channel that's currently live, with its channel points."""
    id: int
    login: str
    name: str
    url: str
    game: str
    viewers: int | None
    title: str
    # None until the logo is loaded
    logo_url: str | None = None
    # None until the points are loaded
    points: int | None = None
    # points gained or lost by the last change, None if nothing changed yet
    change: int | None = None
    # points gained since the application was started
    earned: int = 0
    claimed: int = 0
    streak: int = 0
    # True if the last refresh brought new values
    changed: bool = False


class FollowerView(Protocol):
    def set_status(self, text: str) -> None: ...

    def show_channel(self, channel: FollowedChannel) -> None: ...

    def remove_channel(self, login: str) -> None: ...


class FollowerTracker:
    """Keeps the list of the followed channels that are currently live up to date."""
    REFRESH_INTERVAL = 60  # seconds between auto-refreshes
    REFRESH_TIMEOUT = 45  # seconds before a single refresh is given up on
    MAX_PARALLEL = 3  # points requests running at once

    def __init__(self, twitch: Twitch, view: FollowerView) -> None:
        self._twitch = twitch
        self._view = view
        self._refresh_task: asyncio.Task[None] | None = None
        self._auto_refresh_task: asyncio.Task[None] | None = None
        self._baseline_points: dict[str, int] = {}
        self._logo_urls: dict[int, str] = {}
        self.channels: dict[str, FollowedChannel] = {}

    def start(self) -> None:
        self._auto_refresh_task = asyncio.create_task(self._auto_refresh())

    def stop(self) -> None:
        for task in (self._auto_refresh_task, self._refresh_task):
            if task is not None:
                task.cancel()

    def request_refresh(self) -> None:
        if self._refresh_task is None or self._refresh_task.done():
            self._refresh_task = asyncio.create_task(self.refresh())

    async def _auto_refresh(self) -> None:
        while True:
            self.request_refresh()
            await asyncio.sleep(self.REFRESH_INTERVAL)

    async def refresh(self) -> None:
        self._view.set_status(_("gui", "followers", "loading"))
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.REFRESH_TIMEOUT
        try:
            # NOTE: asyncio.timeout and TimeoutError being the same as asyncio.TimeoutError
            # are both Python 3.11+, while 3.10 has to be supported too
            channels = await asyncio.wait_for(
                self._twitch.get_followed_live_channels(), self.REFRESH_TIMEOUT
            )
        except asyncio.TimeoutError:
            self._view.set_status("Refresh timed out, retrying...")
            return
        except Exception as exc:
            self._view.set_status(str(exc) or "Error")
            return
        # show the channels right away, their logos and points are filled in as they arrive
        self._update_channels(channels)
        if not channels:
            self._view.set_status(_("gui", "followers", "no_live"))
            return
        # NOTE: The GQL rate limit is shared with the miner,
        # so requesting everything at once would make it wait for all of the channels here
        semaphore = asyncio.Semaphore(self.MAX_PARALLEL)

        async def load_points(channel: Channel) -> None:
            async with semaphore:
                points = await self._get_points(channel)
            if points is not None:
                self._update_points(channel, points)

        tasks = [asyncio.create_task(load_points(channel)) for channel in channels]
        tasks.append(asyncio.create_task(self._load_logos()))
        try:
            done, pending = await asyncio.wait(tasks, timeout=max(deadline - loop.time(), 0))
        finally:
            for task in tasks:
                task.cancel()
        errors = [exc for task in done if (exc := task.exception()) is not None]
        if errors:
            self._view.set_status(str(errors[0]) or "Error")
        elif pending:
            self._view.set_status("Refresh timed out, retrying...")
        else:
            now = datetime.now().strftime("%H:%M:%S")
            self._view.set_status(_("gui", "followers", "last_updated").format(time=now))

    async def _load_logos(self) -> None:
        missing = [channel.id for channel in self.channels.values() if channel.logo_url is None]
        if not missing:
            return
        try:
            self._logo_urls.update(await self._twitch.get_logo_urls(missing))
        except Exception as exc:
            # they're only decoration, and the next refresh tries it again
            logger.info(f"Logos can't be loaded: {exc!r}")
            return
        for channel in self.channels.values():
            if channel.logo_url is None:
                channel.logo_url = self._logo_urls.get(channel.id)
                self._view.show_channel(channel)

    async def _get_points(self, channel: Channel) -> int | None:
        if self._twitch.settings.autoclaim_points:
            stats = self._twitch.points_stats.get(channel.id)
            if stats is not None and stats.balance > 0:
                return stats.balance
        balance, _claim_id = await self._twitch.get_points_context(channel._login)
        return balance

    def _update_channels(self, channels: list[Channel]) -> None:
        for login in self.channels.keys() - {channel._login for channel in channels}:
            del self.channels[login]
            self._view.remove_channel(login)
        for channel in channels:
            login = channel._login
            followed = FollowedChannel(
                id=channel.id,
                login=login,
                name=channel.name,
                url=str(channel.url),
                game=str(channel.game or ""),
                viewers=channel.viewers,
                title=channel._stream.title if channel._stream is not None else "",
                logo_url=self._logo_urls.get(channel.id),
            )
            if (previous := self.channels.get(login)) is not None:
                for name in ("points", "change", "earned", "claimed", "streak", "changed"):
                    setattr(followed, name, getattr(previous, name))
            self.channels[login] = followed
            self._view.show_channel(followed)

    def _update_points(self, channel: Channel, points: int) -> None:
        followed = self.channels[channel._login]
        stats = self._twitch.points_stats.get(channel.id)
        claimed = stats.claimed if stats is not None else 0
        streak = stats.streak_points if stats is not None else 0
        previous = (followed.points, followed.claimed, followed.streak)
        followed.changed = (
            followed.points is not None and previous != (points, claimed, streak)
        )
        if followed.changed and followed.points is not None:
            followed.change = points - followed.points
        followed.points = points
        followed.claimed = claimed
        followed.streak = streak
        followed.earned = points - self._baseline_points.setdefault(followed.login, points)
        self._view.show_channel(followed)
