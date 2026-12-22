"""FollowerTracker, together with the rows FollowerTab makes out of it, without any Tk widgets."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gui import FollowerTab
from followers import FollowerTracker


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


class FakeTable:
    """Keeps the rows like a Treeview does, without needing a display."""
    def __init__(self):
        self.rows: dict[str, dict[str, str]] = {}
        self.tags: dict[str, tuple[str, ...]] = {}

    def exists(self, iid):
        return iid in self.rows

    def insert(self, parent, index, *, iid):
        self.rows[iid] = {}

    def set(self, iid, column, value=None):
        if value is None:
            return self.rows[iid].get(column, "")
        self.rows[iid][column] = value

    def item(self, iid, *, tags):
        self.tags[iid] = tags

    def get_children(self, parent=""):
        return tuple(self.rows)

    def delete(self, iid):
        del self.rows[iid]


@pytest.fixture
def tab():
    """A FollowerTab with its state set up, but with fakes in place of the widgets."""
    tab = FollowerTab.__new__(FollowerTab)
    twitch = MagicMock(name="twitch", points_stats={})
    twitch.settings.autoclaim_points = False
    tab._manager = SimpleNamespace(_twitch=twitch)
    tab._status_label = MagicMock(name="status_label")
    tab._table = FakeTable()
    tab._tracker = FollowerTracker(twitch, tab)
    tab._urls = {}
    tab._sort_column = None
    tab._sort_reverse = False
    return tab


def setup_twitch(tab: FollowerTab, logins: list[str], get_points) -> None:
    async def get_channels():
        return [make_channel(i, login) for i, login in enumerate(logins, start=1)]

    async def get_points_context(login):
        return await get_points(login), None

    tab._manager._twitch.get_followed_live_channels = get_channels
    tab._manager._twitch.get_points_context = get_points_context


def status_text(tab: FollowerTab) -> str:
    return tab._status_label.config.call_args.kwargs["text"]


def test_refresh_lists_live_channels_with_points(tab):
    async def get_points(login):
        return {"alice": 1500, "bob": 0}[login]

    setup_twitch(tab, ["alice", "bob"], get_points)
    asyncio.run(tab._tracker.refresh())

    alice = tab._table.rows["alice"]
    assert alice["channel"] == "Alice"
    assert alice["game"] == "Some Game"
    assert alice["viewers"] == "1,234"
    assert alice["title"] == "Stream title"
    assert alice["points"] == "1,500"
    assert tab._table.rows["bob"]["points"] == ""
    assert status_text(tab).startswith("Updated: ")


def test_channels_are_shown_before_their_points(tab):
    async def scenario():
        release = asyncio.Event()

        async def get_points(login):
            await release.wait()
            return 100

        setup_twitch(tab, ["alice"], get_points)
        task = asyncio.create_task(tab._tracker.refresh())
        await asyncio.sleep(0.01)
        assert tab._table.rows["alice"]["channel"] == "Alice"
        assert tab._table.rows["alice"]["points"] == ""
        release.set()
        await task
        assert tab._table.rows["alice"]["points"] == "100"

    asyncio.run(scenario())


def test_slow_channel_does_not_hold_back_others(tab):
    async def get_points(login):
        if login == "slow":
            await asyncio.sleep(30)
        return 100

    tab._tracker.REFRESH_TIMEOUT = 0.1
    setup_twitch(tab, ["slow", "alice", "bob"], get_points)
    asyncio.run(tab._tracker.refresh())

    assert tab._table.rows["alice"]["points"] == "100"
    assert tab._table.rows["bob"]["points"] == "100"
    assert tab._table.rows["slow"]["points"] == ""
    assert status_text(tab) == "Refresh timed out, retrying..."


def test_points_requests_are_limited(tab):
    running = peak = 0

    async def get_points(login):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0)
        running -= 1
        return 100

    setup_twitch(tab, [f"channel{i}" for i in range(20)], get_points)
    asyncio.run(tab._tracker.refresh())

    assert peak == tab._tracker.MAX_PARALLEL
    assert all(row["points"] == "100" for row in tab._table.rows.values())


def test_second_refresh_shows_changes_and_removes_offline_channels(tab):
    points = {"alice": 100, "bob": 100}

    async def get_points(login):
        return points[login]

    setup_twitch(tab, ["alice", "bob"], get_points)
    asyncio.run(tab._tracker.refresh())
    points["alice"] = 150
    setup_twitch(tab, ["alice"], get_points)
    asyncio.run(tab._tracker.refresh())

    assert list(tab._table.rows) == ["alice"]
    assert tab._table.rows["alice"]["change"] == "+50"
    assert tab._table.rows["alice"]["earned"] == "+50"
    assert tab._table.tags["alice"] == ("changed",)


def test_refresh_reports_timeout(tab):
    async def get_channels():
        await asyncio.sleep(30)

    tab._tracker.REFRESH_TIMEOUT = 0.01
    tab._manager._twitch.get_followed_live_channels = get_channels
    asyncio.run(tab._tracker.refresh())

    assert status_text(tab) == "Refresh timed out, retrying..."
    assert not tab._table.rows


def test_refresh_shows_api_error(tab):
    async def get_channels():
        raise Exception("Twitch API 401: nope")

    tab._manager._twitch.get_followed_live_channels = get_channels
    asyncio.run(tab._tracker.refresh())

    assert status_text(tab) == "Twitch API 401: nope"
    assert not tab._table.rows
