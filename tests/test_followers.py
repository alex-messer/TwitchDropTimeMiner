"""FollowerTab._refresh, exercised without creating any Tk widgets."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gui import FollowerTab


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


@pytest.fixture
def tab():
    """A FollowerTab with its state set up, but with mocks in place of the widgets."""
    tab = FollowerTab.__new__(FollowerTab)
    twitch = MagicMock(name="twitch", points_stats={})
    twitch.settings.autoclaim_points = False
    tab._manager = SimpleNamespace(_twitch=twitch)
    tab._status_label = MagicMock(name="status_label")
    tab._table = MagicMock(name="table")
    tab._table.exists.return_value = False
    tab._table.get_children.return_value = ()
    tab._baseline_points = {}
    tab._prev_values = {}
    tab._last_change = {}
    tab._urls = {}
    tab._sort_column = None
    tab._sort_reverse = False
    return tab


def status_text(tab: FollowerTab) -> str:
    return tab._status_label.config.call_args.kwargs["text"]


def test_refresh_lists_live_channels_with_points(tab):
    points = {"alice": 1500, "bob": 0}

    async def get_channels():
        return [make_channel(1, "alice"), make_channel(2, "bob")]

    async def get_points_context(login):
        return points[login], None

    tab._manager._twitch.get_followed_live_channels = get_channels
    tab._manager._twitch.get_points_context = get_points_context
    asyncio.run(tab._refresh())

    rows = {
        call.kwargs["iid"]: call.kwargs["values"] for call in tab._table.insert.call_args_list
    }
    assert rows["alice"][:5] == ("Alice", "Some Game", "1,234", "Stream title", "1,500")
    assert rows["bob"][4] == ""
    assert status_text(tab).startswith("Updated: ")


def test_refresh_reports_timeout(tab):
    async def get_channels():
        await asyncio.sleep(30)

    tab._REFRESH_TIMEOUT = 0.01
    tab._manager._twitch.get_followed_live_channels = get_channels
    asyncio.run(tab._refresh())

    assert status_text(tab) == "Refresh timed out, retrying..."
    tab._table.insert.assert_not_called()


def test_refresh_shows_api_error(tab):
    async def get_channels():
        raise Exception("Twitch API 401: nope")

    tab._manager._twitch.get_followed_live_channels = get_channels
    asyncio.run(tab._refresh())

    assert status_text(tab) == "Twitch API 401: nope"
    tab._table.insert.assert_not_called()
