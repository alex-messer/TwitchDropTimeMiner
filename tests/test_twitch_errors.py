"""What the miner does with incomplete answers of Twitch, without any network access."""
from __future__ import annotations

import asyncio
import itertools
import json
import logging
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

import twitch as twitch_module
from channel import Channel, Stream
from constants import PriorityMode, State
from exceptions import GQLException, ReloadRequest, WatchError
from twitch import Twitch


@pytest.fixture
def run():
    """Runs a scenario with a client, which has to be created inside of the event loop."""
    def runner(scenario):
        async def main():
            settings = MagicMock(
                name="settings", proxy=None, dump=False, available_drops_check=False,
                priority=[], exclude=set(), priority_mode=PriorityMode.ENDING_SOONEST,
                extend_streaks=True, autoclaim_points=False,
            )
            client = Twitch(settings, lambda twitch: MagicMock(name="ui"))
            client.get_auth = AsyncMock(return_value=MagicMock(user_id=1))
            client._auth_state.user_id = 1
            return await asyncio.wait_for(scenario(client), 5)
        return asyncio.run(main())
    return runner


def answer(client, body):
    """Every GQL request gets the same answer."""
    @asynccontextmanager
    async def request(*args, **kwargs):
        # a copy, because the client changes the answers
        yield SimpleNamespace(json=AsyncMock(return_value=json.loads(json.dumps(body))))

    client.request = request


def live_channel(client, channel_id: int = 1, login: str = "someone"):
    channel = Channel(client, id=channel_id, login=login)
    channel._stream = Stream(channel, id=1, game=None, viewers=1, title="")
    return channel


SERVER_ERROR = {
    "data": {"user": {"dropCampaign": {"id": "broken"}}},
    "errors": [{"message": "server error", "path": ["user", "dropCampaign"]}],
}


@pytest.mark.parametrize("broken", [SERVER_ERROR, {"data": {"user": None}}])
def test_campaign_without_details_is_skipped(run, caplog, broken):
    async def scenario(client):
        answer(client, [{"data": {"user": {"dropCampaign": {"id": "good", "more": 1}}}}, broken])
        return await client.fetch_campaigns([("good", {"id": "good"}), ("broken", {"id": "broken"})])

    with caplog.at_level(logging.WARNING, logger="TwitchDrops"):
        assert run(scenario) == {"good": {"id": "good", "more": 1}}
    assert "broken" in caplog.text


def test_inventory_without_any_details_is_empty(run):
    async def scenario(client):
        client.gql_request = AsyncMock(side_effect=[
            {"data": {"currentUser": {"inventory": {
                "dropCampaignsInProgress": None, "gameEventDrops": [],
            }}}},
            {"data": {"currentUser": {"dropCampaigns": [{"id": "broken", "status": "ACTIVE"}]}}},
            [{"data": {"user": {"dropCampaign": None}}}],
        ])
        await client.fetch_inventory()
        assert client.inventory == []
        # it's tried again with the next reload, which is up to this task
        assert not client._mnt_task.done()
        assert client.gql_request.await_count == 3
        client._mnt_task.cancel()

    run(scenario)


def test_unknown_game_has_no_channels(run, caplog):
    async def scenario(client):
        answer(client, {"data": {"game": None}})
        return await client.get_live_streams(SimpleNamespace(slug="unknown-game"))

    with caplog.at_level(logging.WARNING, logger="TwitchDrops"):
        assert run(scenario) == []
    assert "unknown-game" in caplog.text


def test_channel_without_available_drops_is_kept(run):
    async def scenario(client):
        client.settings.available_drops_check = True
        channel = Channel(client, id=1, login="someone")
        client.gql_request = AsyncMock(side_effect=[
            [{"data": {"user": {
                "id": "1", "stream": {"id": "5", "viewersCount": 3},
                "broadcastSettings": {"game": None, "title": ""},
            }}}],
            [{"data": {"channel": None}}],
        ])
        await client.bulk_check_online([channel])
        assert channel.online and not channel.drops_enabled

    run(scenario)
