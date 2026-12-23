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


def test_refused_stream_token_is_a_channel_problem(run):
    async def scenario(client):
        answer(client, {"errors": [{"message": "failed integrity check"}], "data": None})
        with pytest.raises(WatchError, match="failed integrity check"):
            await live_channel(client).send_watch()

    run(scenario)


def test_invalid_login_is_not_a_channel_problem(run):
    async def scenario(client):
        answer(client, {"error": "Unauthorized", "status": 401, "message": "token is invalid"})
        with pytest.raises(GQLException, match="Unauthorized"):
            await live_channel(client).send_watch()

    run(scenario)


@pytest.mark.parametrize("context", [
    {"data": {"currentUser": None}},
    {"data": {"currentUser": {"dropCurrentSession": None}}},
])
def test_missing_progress_does_not_end_the_watching(run, monkeypatch, context):
    async def scenario(client):
        channel = MagicMock(spec=Channel, id=1, online=True, send_watch=AsyncMock())
        channel.name = "someone"
        client.gql_request = AsyncMock(return_value=context)
        slept = asyncio.Event()

        async def watch_sleep(delay):
            slept.set()
            await asyncio.sleep(3600)

        client._watch_sleep = watch_sleep
        monkeypatch.setattr(twitch_module, "time", itertools.count(step=100).__next__)
        client.watch(channel)
        task = asyncio.create_task(client._watch_loop())
        waiting = asyncio.create_task(slept.wait())
        await asyncio.wait([task, waiting], return_when=asyncio.FIRST_COMPLETED)
        assert not task.done(), task.exception()
        client.gql_request.assert_awaited_once()
        task.cancel()

    run(scenario)


def main_loop(client, during_channels_fetch):
    """
    Prepares the real main loop with a single game, and calls the function while its channels
    are being fetched for the first time. Returns the number of inventory fetches.
    """
    game = SimpleNamespace(name="Game", slug="game")
    # the main loop puts games into sets
    game = type("Game", (), vars(game))()
    campaign = MagicMock(
        name="campaign", upcoming=False, drops=[], game=game, ends_at=1, allowed_channels=[]
    )
    campaign.can_earn_within.return_value = True
    client.websocket = MagicMock(start=AsyncMock())
    client._watch_loop = AsyncMock()
    client._watchtime_loop = AsyncMock()
    fetched = []

    async def fetch_inventory():
        fetched.append(1)
        client.inventory[:] = [campaign]

    async def get_live_streams(*args, **kwargs):
        if len(fetched) == 1:
            during_channels_fetch()
        else:
            client.request_close()
        await asyncio.sleep(0)
        return []

    client.fetch_inventory = fetch_inventory
    client.get_live_streams = get_live_streams
    return fetched


@pytest.mark.parametrize("later", [[], [State.CHANNEL_SWITCH], [State.CHANNELS_CLEANUP]])
def test_reload_while_fetching_channels_is_not_lost(run, later):
    async def scenario(client):
        def reload():
            for state in (State.INVENTORY_FETCH, *later):
                client.change_state(state)

        fetched = main_loop(client, reload)
        await client._run()
        assert len(fetched) == 2

    run(scenario)


def test_reload_while_fetching_the_inventory_is_not_lost(run):
    async def scenario(client):
        fetched = main_loop(client, client.request_close)
        fetch_inventory = client.fetch_inventory

        async def fetch_and_reload():
            await fetch_inventory()
            if len(fetched) == 1:
                client.change_state(State.INVENTORY_FETCH)

        client.fetch_inventory = fetch_and_reload
        await client._run()
        assert len(fetched) == 2

    run(scenario)


@pytest.mark.parametrize("later", [[], [State.INVENTORY_FETCH]])
def test_logout_while_fetching_channels_is_not_lost(run, later):
    async def scenario(client):
        def logout():
            for state in (State.RESTART, *later):
                client.change_state(state)

        main_loop(client, logout)
        with pytest.raises(ReloadRequest):
            await client._run()

    run(scenario)


def test_exit_wins_over_everything(run):
    async def scenario(client):
        def close():
            client.request_close()
            for state in State:
                client.change_state(state)

        fetched = main_loop(client, close)
        await client._run()
        assert len(fetched) == 1

    run(scenario)
