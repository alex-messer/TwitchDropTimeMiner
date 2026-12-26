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
from tools.demo import campaign_data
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


def test_reload_forgets_campaigns_that_are_gone(run):
    async def scenario(client):
        client._campaigns["gone"] = MagicMock(name="campaign")
        client.gql_request = AsyncMock(side_effect=[
            {"data": {"currentUser": {"inventory": {
                "dropCampaignsInProgress": None, "gameEventDrops": [],
            }}}},
            {"data": {"currentUser": {"dropCampaigns": None}}},
        ])
        await client.fetch_inventory()
        assert client._campaigns == {}
        client._mnt_task.cancel()

    run(scenario)


def test_number_of_campaigns_is_reported_once(run):
    async def scenario(client):
        campaigns = [campaign_data(number) for number in range(3)]
        client.gql_request = AsyncMock(side_effect=[
            {"data": {"currentUser": {"inventory": {
                "dropCampaignsInProgress": campaigns, "gameEventDrops": [],
            }}}},
            {"data": {"currentUser": {"dropCampaigns": None}}},
        ])
        client.gui.inv.add_campaign = AsyncMock()
        await client.fetch_inventory()
        client._mnt_task.cancel()
        assert client.gui.inv.add_campaign.await_count == 3
        return [call.args[0] for call in client.gui.status.update.call_args_list]

    assert [text for text in run(scenario) if "3" in text] == [
        "Adding campaigns to inventory... (3)"
    ]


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


def broken_server(client):
    """Every address with "broken" in it answers with an error, all others work."""
    requested = []

    async def request(method, url, **kwargs):
        requested.append(str(url))
        status = 503 if "broken" in str(url) else 204 if method == "POST" else 200
        return MagicMock(
            status=status, read=AsyncMock(), text=AsyncMock(return_value="https://cdn.test/1.ts")
        )

    client._session = SimpleNamespace(
        closed=False, timeout=aiohttp.ClientTimeout(total=1), request=request
    )
    return requested


def test_broken_channel_does_not_hold_up_the_streaks_of_others(run, monkeypatch, caplog):
    monkeypatch.setattr(twitch_module, "STREAK_INTERVAL", twitch_module.timedelta(0))
    monkeypatch.setattr(twitch_module, "WATCH_TIMEOUT", 0.05)

    async def scenario(client):
        requested = broken_server(client)
        channels = [live_channel(client, 1, "broken"), live_channel(client, 2, "working")]
        for channel in channels:
            channel._stream._stream_url = f"https://cdn.test/{channel._login}.m3u8"
            channel._spade_url = f"https://spade.test/{channel._login}"
        client.get_followed_live_channels = AsyncMock(return_value=channels)
        task = asyncio.create_task(client._watchtime_loop())
        while "https://spade.test/working" not in requested:
            await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.wait([task])
        assert "https://cdn.test/working.m3u8" in requested

    with caplog.at_level(1, logger="TwitchDrops"):
        run(scenario)
    assert "Playlist watch failed for broken" in caplog.text


def test_broken_stream_does_not_hold_up_the_watching(run, monkeypatch):
    monkeypatch.setattr(twitch_module, "WATCH_TIMEOUT", 0.05)

    async def scenario(client):
        broken_server(client)
        channel = live_channel(client)
        channel._stream._stream_url = "https://cdn.test/broken.m3u8"
        client.watch(channel)
        failed = asyncio.Event()
        client._get_current_drop = AsyncMock(side_effect=lambda channel: failed.set())
        monkeypatch.setattr(twitch_module, "time", itertools.count(step=100).__next__)
        task = asyncio.create_task(client._watch_loop())
        await failed.wait()
        await asyncio.sleep(0)
        assert not task.done(), task.exception()
        # it's tried again, since the server may recover
        assert client.watching_channel.get_with_default(None) is channel
        task.cancel()

    run(scenario)


def test_watching_stops_even_if_a_signal_was_just_sent(run, monkeypatch):
    async def scenario(client):
        async def send_watch(channel):
            # the signal is done already, but the loop doesn't know about it yet
            asyncio.get_running_loop().call_soon(task.cancel)
            return True

        monkeypatch.setattr(Channel, "send_watch", send_watch)
        client.watch(live_channel(client))
        task = asyncio.create_task(client._watch_loop())
        done, pending = await asyncio.wait([task], timeout=1)
        task.cancel()
        assert done

    run(scenario)


def test_canceled_waiting_leaves_nothing_behind(run):
    async def scenario(client):
        before = len(asyncio.all_tasks())
        waiting = asyncio.create_task(client.coro_unless_closed(asyncio.sleep(3600)))
        await asyncio.sleep(0)
        waiting.cancel()
        await asyncio.wait([waiting])
        await asyncio.sleep(0)
        assert len(asyncio.all_tasks()) == before

    run(scenario)


@pytest.mark.parametrize("context", [
    GQLException("failed"),
    [{"data": {"community": None}}],
])
def test_points_are_unknown_after_an_error(run, monkeypatch, context):
    monkeypatch.setattr(twitch_module, "STREAK_INTERVAL", twitch_module.timedelta(0))

    async def scenario(client):
        client.settings.extend_streaks = False
        client.settings.autoclaim_points = True
        client.gql_request = AsyncMock(side_effect=context)
        assert await client.get_points_context("someone") == (None, None)
        # the last known balance stays
        client.points_stats[1] = twitch_module.ChannelPointsStats(balance=5000)
        client.get_points_context = AsyncMock(return_value=(None, None))
        client.get_followed_live_channels = AsyncMock(return_value=[live_channel(client)])
        task = asyncio.create_task(client._watchtime_loop())
        while client.get_points_context.await_count < 2:
            await asyncio.sleep(0)
        assert client.points_stats[1].balance == 5000
        task.cancel()

    run(scenario)


def test_channels_know_their_logo(run):
    def user(channel_id, stream):
        return {"data": {"user": {
            "id": str(channel_id), "displayName": "Someone",
            "profileImageURL": f"https://logo.test/{channel_id}",
            "broadcastSettings": {"game": None, "title": ""}, "stream": stream,
        }}}

    async def scenario(client):
        stream = {"id": "1", "viewersCount": 1}
        online, offline = (Channel(client, id=i, login=f"channel{i}") for i in (1, 2))
        client.gql_request = AsyncMock(return_value=[user(1, stream), user(2, None)])
        await client.bulk_check_online([online, offline])
        assert online.online and not offline.online
        assert online.logo_url == "https://logo.test/1"
        assert offline.logo_url == "https://logo.test/2"

        channel = Channel(client, id=3, login="channel3")
        client.gql_request = AsyncMock(return_value=user(3, stream))
        await channel.get_stream()
        assert channel.logo_url == "https://logo.test/3"

        client.gql_request = AsyncMock(return_value={"data": {"game": {"streams": {"edges": [
            {"node": {**stream, "game": None, "title": "", "broadcaster": {
                "id": "4", "login": "channel4", "displayName": "Channel4",
                "profileImageURL": "https://logo.test/4",
            }}},
        ]}}}})
        channel, = await client.get_live_streams(MagicMock(slug="game"))
        assert channel.logo_url == "https://logo.test/4"

    run(scenario)


def test_logos_of_many_channels(run):
    async def scenario(client):
        requests = []

        @asynccontextmanager
        async def request(method, url, *, params, headers):
            ids = [value for _name, value in params]
            requests.append(len(ids))
            users = [{"id": i, "profile_image_url": f"https://logo.test/{i}"} for i in ids]
            yield SimpleNamespace(status=200, json=AsyncMock(return_value={"data": users}))

        client.request = request
        assert await client.get_logo_urls([]) == {}
        logos = await client.get_logo_urls(range(150))
        assert requests == [100, 50]
        assert len(logos) == 150
        assert logos[7] == "https://logo.test/7"

    run(scenario)


def test_followed_channels_of_all_pages(run):
    async def scenario(client):
        def page(channel_id, cursor):
            return {
                "data": [{
                    "id": "9", "user_id": str(channel_id), "user_login": f"channel{channel_id}",
                    "user_name": f"Channel{channel_id}", "game_id": "5", "game_name": "Game",
                    "viewer_count": 3, "title": "Title",
                }],
                "pagination": {"cursor": cursor} if cursor else {},
            }

        pages = {None: page(1, "next"), "next": page(2, "")}

        @asynccontextmanager
        async def request(method, url, *, params, headers):
            body = pages[params.get("after")]
            yield SimpleNamespace(status=200, json=AsyncMock(return_value=body))

        client.request = request
        channels = await client.get_followed_live_channels()
        assert [(c.id, c.name, str(c.game), c.viewers) for c in channels] == [
            (1, "Channel1", "Game", 3), (2, "Channel2", "Game", 3)
        ]

        @asynccontextmanager
        async def refused(*args, **kwargs):
            body = {"message": "Missing scope: user:read:follows"}
            yield SimpleNamespace(status=401, json=AsyncMock(return_value=body))

        client.request = refused
        with pytest.raises(Exception, match="log out and log in again"):
            await client.get_followed_live_channels()

    run(scenario)


def test_streaks_use_the_followed_channels_that_were_just_loaded(run):
    async def scenario(client):
        client._helix_request = AsyncMock(return_value={"data": []})

        async def loads(**kwargs):
            before = client._helix_request.await_count
            await client.get_followed_live_channels(**kwargs)
            return client._helix_request.await_count > before

        assert await loads(max_age=60)
        assert not await loads(max_age=60)
        # the Followers page always gets the current ones
        assert await loads()
        assert await loads(max_age=0)
        # another account follows other channels
        client.get_auth.return_value.user_id = 2
        assert await loads(max_age=60)
        assert not await loads(max_age=60)
        # a list that couldn't be loaded isn't kept
        client._helix_request.side_effect = GQLException("failed")
        with pytest.raises(GQLException):
            await client.get_followed_live_channels()
        client._helix_request.side_effect = None
        assert not await loads(max_age=60)

    run(scenario)


def test_streaks_and_followers_page_load_the_channels_once(run, monkeypatch):
    monkeypatch.setattr(twitch_module, "STREAK_INTERVAL", twitch_module.timedelta(seconds=0.1))

    async def scenario(client):
        client._helix_request = AsyncMock(return_value={"data": [{
            "id": "9", "user_id": "1", "user_login": "someone", "user_name": "Someone",
        }]})
        watched = asyncio.Event()

        async def send_watch(channel):
            watched.set()
            return True

        monkeypatch.setattr(Channel, "_send_watch_playlist", send_watch)
        monkeypatch.setattr(Channel, "_send_watch_spade", send_watch)
        task = asyncio.create_task(client._watchtime_loop())
        await asyncio.sleep(0.05)
        await client.get_followed_live_channels()
        await watched.wait()
        task.cancel()
        assert client._helix_request.await_count == 1

    run(scenario)
