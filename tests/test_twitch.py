"""The parts of Twitch that handle the decisions of the user, without any network access."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

import twitch as twitch_module
from twitch import Twitch
from constants import State
from exceptions import ExitRequest


@pytest.fixture
def run():
    """Runs a scenario with a client, which has to be created inside of the event loop."""
    def runner(scenario):
        async def main():
            settings = MagicMock(name="settings", proxy=None)
            return await scenario(Twitch(settings, lambda twitch: MagicMock(name="ui")))
        return asyncio.run(main())
    return runner


def test_selected_channel_has_to_be_tracked(run):
    async def scenario(client):
        channel = SimpleNamespace(id=1)
        client.channels[1] = channel
        assert client.selected_channel is None
        client.select_channel(1)
        assert client.selected_channel is channel
        client.select_channel(2)
        assert client.selected_channel is None
        client.select_channel(1)
        client.select_channel(None)
        assert client.selected_channel is None

    run(scenario)


def test_close_is_not_a_user_request(run):
    async def scenario(client):
        client.close()
        assert client._state is State.EXIT
        assert not client.close_requested.is_set()

    run(scenario)


def test_request_close_cancels_waiting(run):
    async def scenario(client):
        waiting = asyncio.create_task(client.coro_unless_closed(asyncio.sleep(3600)))
        await asyncio.sleep(0)
        client.request_close()
        with pytest.raises(ExitRequest):
            await asyncio.wait_for(waiting, 1)
        assert client._state is State.EXIT

    run(scenario)


def test_coro_unless_closed_returns_the_result(run):
    async def scenario(client):
        assert await client.coro_unless_closed(asyncio.sleep(0, 42)) == 42

    run(scenario)


def test_failed_requests_wait_before_the_next_attempt(run):
    # an interface that needs no dismissing (--headless) must not turn this into a busy loop
    async def scenario(client):
        attempts = 0

        async def request(*args, **kwargs):
            nonlocal attempts
            attempts += 1
            raise aiohttp.ClientConnectionError()

        async def dismissed():
            pass

        client.gui.wait_until_dismissed = dismissed
        client._session = SimpleNamespace(
            closed=False, timeout=aiohttp.ClientTimeout(total=1), request=request
        )

        async def send():
            async with client.request("GET", "https://example.test"):
                pass

        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(send(), 0.3)
        assert 1 <= attempts < 5

    run(scenario)


def test_drop_is_counted_down_and_displayed(run):
    async def scenario(client):
        drop = SimpleNamespace(remaining_minutes=5)
        client.display_drop(drop)
        assert client.countdown.drop is drop and not client.countdown.almost_done
        client.gui.display_drop.assert_called_once_with(drop)
        client.stop_watching()
        assert client.countdown.drop is None and client.countdown.almost_done
        client.gui.clear_drop.assert_called_once()

    run(scenario)


def test_cancelled_gql_request_is_sent_again(run, monkeypatch):
    answers = [{"errors": [{"message": "request cancelled"}]}, {"data": {"ok": True}}]
    monkeypatch.setattr(twitch_module, "ExponentialBackoff", lambda **kwargs: iter([0, 0]))

    async def scenario(client):
        @asynccontextmanager
        async def request(method, url, **kwargs):
            yield SimpleNamespace(json=AsyncMock(return_value=answers.pop(0)))

        client.get_auth = AsyncMock(return_value=MagicMock(name="auth_state"))
        client.request = request
        assert await client.gql_request(MagicMock(name="operation")) == {"data": {"ok": True}}

    run(scenario)
    assert not answers
