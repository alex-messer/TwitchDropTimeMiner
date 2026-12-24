"""FollowerTracker, with a view that only keeps what it's given."""
from __future__ import annotations

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from followers import FollowedChannel, FollowerTracker


def make_channel(channel_id: int, login: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=channel_id,
        _login=login,
        name=login.title(),
        url=f"https://www.twitch.tv/{login}",
        game="Some Game",
        viewers=1234,
        _stream=SimpleNamespace(title="Stream title"),
    )


class FakeView:
    def __init__(self) -> None:
        self.status = ""
        # copies, because the tracker keeps changing its own objects
        self.rows: dict[str, FollowedChannel] = {}

    def set_status(self, text: str) -> None:
        self.status = text

    def show_channel(self, channel: FollowedChannel) -> None:
        self.rows[channel.login] = replace(channel)

    def remove_channel(self, login: str) -> None:
        del self.rows[login]


@pytest.fixture
def twitch():
    twitch = MagicMock(name="twitch", points_stats={})
    twitch.settings.autoclaim_points = False
    twitch.get_logo_urls = AsyncMock(return_value={})
    return twitch


@pytest.fixture
def view():
    return FakeView()


@pytest.fixture
def tracker(twitch, view):
    return FollowerTracker(twitch, view)


def setup_twitch(twitch: MagicMock, logins: list[str], get_points) -> None:
    async def get_channels():
        return [make_channel(i, login) for i, login in enumerate(logins, start=1)]

    async def get_points_context(login):
        return await get_points(login), None

    twitch.get_followed_live_channels = get_channels
    twitch.get_points_context = get_points_context


def test_refresh_lists_live_channels_with_points(twitch, view, tracker):
    async def get_points(login):
        return {"alice": 1500, "bob": 0}[login]

    setup_twitch(twitch, ["alice", "bob"], get_points)
    asyncio.run(tracker.refresh())

    alice = view.rows["alice"]
    assert alice.name == "Alice"
    assert alice.game == "Some Game"
    assert alice.viewers == 1234
    assert alice.title == "Stream title"
    assert alice.points == 1500
    assert view.rows["bob"].points == 0
    assert view.status.startswith("Updated: ")


def test_channels_are_shown_before_their_points(twitch, view, tracker):
    async def scenario():
        release = asyncio.Event()

        async def get_points(login):
            await release.wait()
            return 100

        setup_twitch(twitch, ["alice"], get_points)
        task = asyncio.create_task(tracker.refresh())
        await asyncio.sleep(0.01)
        assert view.rows["alice"].name == "Alice"
        assert view.rows["alice"].points is None
        release.set()
        await task
        assert view.rows["alice"].points == 100

    asyncio.run(scenario())


def test_slow_channel_does_not_hold_back_others(twitch, view, tracker):
    async def get_points(login):
        if login == "slow":
            await asyncio.sleep(30)
        return 100

    tracker.REFRESH_TIMEOUT = 0.1
    setup_twitch(twitch, ["slow", "alice", "bob"], get_points)
    asyncio.run(tracker.refresh())

    assert view.rows["alice"].points == 100
    assert view.rows["bob"].points == 100
    assert view.rows["slow"].points is None
    assert view.status == "Refresh timed out, retrying..."


def test_points_requests_are_limited(twitch, view, tracker):
    running = peak = 0

    async def get_points(login):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0)
        running -= 1
        return 100

    setup_twitch(twitch, [f"channel{i}" for i in range(20)], get_points)
    asyncio.run(tracker.refresh())

    assert peak == tracker.MAX_PARALLEL
    assert all(row.points == 100 for row in view.rows.values())


def test_second_refresh_shows_changes_and_removes_offline_channels(twitch, view, tracker):
    points = {"alice": 100, "bob": 100}

    async def get_points(login):
        return points[login]

    setup_twitch(twitch, ["alice", "bob"], get_points)
    asyncio.run(tracker.refresh())
    points["alice"] = 150
    setup_twitch(twitch, ["alice"], get_points)
    asyncio.run(tracker.refresh())

    assert list(view.rows) == ["alice"]
    assert view.rows["alice"].change == 50
    assert view.rows["alice"].earned == 50
    assert view.rows["alice"].changed


def test_refresh_reports_timeout(twitch, view, tracker):
    async def get_channels():
        await asyncio.sleep(30)

    tracker.REFRESH_TIMEOUT = 0.01
    twitch.get_followed_live_channels = get_channels
    asyncio.run(tracker.refresh())

    assert view.status == "Refresh timed out, retrying..."
    assert not view.rows


def test_refresh_shows_api_error(twitch, view, tracker):
    async def get_channels():
        raise Exception("Twitch API 401: nope")

    twitch.get_followed_live_channels = get_channels
    asyncio.run(tracker.refresh())

    assert view.status == "Twitch API 401: nope"
    assert not view.rows


def test_unknown_points_keep_the_last_ones(twitch, view, tracker):
    points = iter([5000, None, 5010])

    async def get_points(login):
        return next(points)

    setup_twitch(twitch, ["alice"], get_points)
    asyncio.run(tracker.refresh())
    asyncio.run(tracker.refresh())
    assert view.rows["alice"].points == 5000
    assert view.rows["alice"].change is None
    assert view.rows["alice"].earned == 0
    asyncio.run(tracker.refresh())
    assert view.rows["alice"].change == 10
    assert view.rows["alice"].earned == 10


def test_points_are_only_earned_after_they_are_known(twitch, view, tracker):
    points = iter([None, 5000])

    async def get_points(login):
        return next(points)

    setup_twitch(twitch, ["alice"], get_points)
    asyncio.run(tracker.refresh())
    assert view.rows["alice"].points is None
    asyncio.run(tracker.refresh())
    assert view.rows["alice"].points == 5000
    assert view.rows["alice"].earned == 0


def test_logos_are_only_requested_once(twitch, view, tracker):
    async def get_points(login):
        return 100

    setup_twitch(twitch, ["alice", "bob"], get_points)
    twitch.get_logo_urls.return_value = {1: "https://logo.test/alice", 2: "https://logo.test/bob"}
    asyncio.run(tracker.refresh())
    assert view.rows["alice"].logo_url == "https://logo.test/alice"
    assert view.rows["bob"].logo_url == "https://logo.test/bob"
    asyncio.run(tracker.refresh())
    assert view.rows["alice"].logo_url == "https://logo.test/alice"
    assert twitch.get_logo_urls.await_count == 1


def test_missing_logos_do_not_matter_and_are_tried_again(twitch, view, tracker):
    async def get_points(login):
        return 100

    setup_twitch(twitch, ["alice"], get_points)
    twitch.get_logo_urls.side_effect = Exception("Twitch API 500: nope")
    asyncio.run(tracker.refresh())
    assert view.rows["alice"].logo_url is None
    assert view.rows["alice"].points == 100
    assert view.status.startswith("Updated: ")
    twitch.get_logo_urls.side_effect = None
    twitch.get_logo_urls.return_value = {1: "https://logo.test/alice"}
    asyncio.run(tracker.refresh())
    assert view.rows["alice"].logo_url == "https://logo.test/alice"
