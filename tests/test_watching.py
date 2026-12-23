"""Logging in and sending the watch events, without any network access."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import twitch as twitch_module
from channel import Channel
from constants import ClientType, State
from exceptions import ExitRequest, MinerException
from twitch import Twitch
from utils import find_access_token


SPADE_URL = "https://spade.example.test/track"


@pytest.fixture
def run():
    """Runs a scenario with a client, which has to be created inside of the event loop."""
    def runner(scenario):
        async def main():
            settings = MagicMock(
                name="settings", proxy=None, extend_streaks=True, autoclaim_points=False
            )
            return await scenario(Twitch(settings, lambda twitch: MagicMock(name="ui")))
        return asyncio.run(main())
    return runner


def answer(client, *responses):
    """Answers the requests of the client in order, and returns the list of requested URLs."""
    remaining = list(responses)
    requested = []

    @asynccontextmanager
    async def request(method, url, **kwargs):
        requested.append(str(url))
        status, body = remaining.pop(0)
        yield SimpleNamespace(
            status=status, json=AsyncMock(return_value=body), text=AsyncMock(return_value=body)
        )

    client.request = request
    return requested


def watchable_channel(client, channel_id: int):
    """A channel that qualifies for watching, unless the client rules it out."""
    channel = MagicMock(spec=Channel, id=channel_id, online=True)
    channel.name = f"channel{channel_id}"
    client.channels[channel_id] = channel
    client.inventory = [MagicMock(name="campaign")]
    return channel


async def wait_for(condition):
    async def poll():
        while not condition():
            await asyncio.sleep(0)
    await asyncio.wait_for(poll(), 2)


def test_login_page_belongs_to_a_client_that_gets_campaigns(run):
    async def scenario(client):
        client.gui.login.ask_access_token = AsyncMock(return_value="token")
        assert await client._auth_state._oauth_login() == "token"
        page_url = client.gui.login.ask_access_token.await_args.args[0]
        assert page_url.host == "id.twitch.tv"
        assert page_url.query["client_id"] == ClientType.ANDROID_APP.CLIENT_ID
        assert page_url.query["redirect_uri"] == "https://www.twitch.tv/"
        assert page_url.query["response_type"] == "token"

    run(scenario)


@pytest.mark.parametrize("address, access_token", [
    ("https://www.twitch.tv/#access_token=abc123&scope=user%3Aread&token_type=bearer", "abc123"),
    ("  https://www.twitch.tv/#scope=&access_token=abc123\n", "abc123"),
    ("https://www.twitch.tv/?error=access_denied", None),
    ("https://www.twitch.tv.evil.test/#access_token=abc123", None),
    ("abc123", None),
    ("", None),
])
def test_access_token_is_found_in_the_address(address, access_token):
    assert find_access_token(address) == access_token


@pytest.mark.parametrize("link", [
    'src="https://assets.example.test/config/settings.0123456789abcdef0123456789abcdef.js"',
    'href="https://assets.example.test/config/settings.tachyon.starshot.json"',
])
def test_spade_url_is_found_through_the_settings(run, link):
    async def scenario(client):
        channel = Channel(client, id=1, login="someone")
        requested = answer(
            client, (200, f"<link {link}>"), (200, f'{{"spade_url":"{SPADE_URL}"}}')
        )
        assert await channel.get_spade_url() == SPADE_URL
        assert requested[1] == link.split('"')[1]

    run(scenario)


def test_watch_streaks_continue_every_minute(run, monkeypatch):
    monkeypatch.setattr(twitch_module, "WATCH_INTERVAL", timedelta(0))

    async def scenario(client):
        channel = watchable_channel(client, 1)
        client.get_followed_live_channels = AsyncMock(return_value=[channel])
        task = asyncio.create_task(client._watchtime_loop())
        await wait_for(lambda: task.done() or channel.send_watch.await_count >= 2)
        assert not task.done(), task.exception()
        task.cancel()

    run(scenario)


def test_channel_without_a_spade_url_is_skipped(run):
    async def scenario(client):
        broken, working = watchable_channel(client, 1), watchable_channel(client, 2)
        real = Channel(client, id=1, login="broken")
        real._stream = MagicMock(name="stream")
        broken.send_watch.side_effect = real.send_watch
        answer(client, (200, "<html></html>"))
        client.watch(broken)
        task = asyncio.create_task(client._watch_loop())
        await wait_for(lambda: task.done() or client._state is State.CHANNEL_SWITCH)
        assert not task.done(), task.exception()
        assert client.watching_channel.get_with_default(None) is None
        assert not client.can_watch(broken)
        assert client.can_watch(working)
        task.cancel()

    run(scenario)


def test_exit_while_watching_is_not_a_channel_problem(run):
    async def scenario(client):
        channel = watchable_channel(client, 1)
        channel.send_watch.side_effect = ExitRequest()
        client.watch(channel)
        await asyncio.wait_for(client._watch_loop(), 2)
        assert client.can_watch(channel)

    run(scenario)


def test_other_watching_errors_are_not_hidden(run):
    async def scenario(client):
        channel = watchable_channel(client, 1)
        channel.send_watch.side_effect = MinerException("something else")
        client.watch(channel)
        with pytest.raises(MinerException, match="something else"):
            await asyncio.wait_for(client._watch_loop(), 2)

    run(scenario)
