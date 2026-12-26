"""What happens after the miner has crashed, without any network access."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import twitch as twitch_module
from constants import MAX_RESTARTS, State
from notifications import Event
from twitch import Twitch
from utils import task_wrapper


@pytest.fixture
def run(monkeypatch):
    """Runs a scenario with a client, which has to be created inside of the event loop."""
    monkeypatch.setattr(twitch_module, "RESTART_DELAY", 0)

    def runner(scenario, *, auto_restart: bool = True):
        async def main():
            settings = MagicMock(
                name="settings", proxy=None, dump=False, auto_restart=auto_restart
            )
            client = Twitch(settings, lambda twitch: MagicMock(name="ui"))
            client.shutdown = AsyncMock()
            await asyncio.wait_for(scenario(client), 5)
        asyncio.run(main())
    return runner


def sessions(client, *results):
    """Every start of the miner ends with the next result, and the last one is repeated."""
    remaining = list(results)
    client._run = AsyncMock(
        side_effect=lambda: _end(remaining.pop(0) if len(remaining) > 1 else remaining[0])
    )
    return client._run


def _end(result):
    if result is not None:
        raise result


def test_crash_ends_the_miner_by_default(run):
    async def scenario(client):
        started = sessions(client, RuntimeError("boom"))
        with pytest.raises(RuntimeError, match="boom"):
            await client.run()
        assert started.await_count == 1

    run(scenario, auto_restart=False)


def test_miner_restarts_after_a_crash(run):
    async def scenario(client):
        started = sessions(client, RuntimeError("boom"), None)
        await client.run()
        assert started.await_count == 2
        # everything of the crashed session has to be stopped before the next one
        assert client.shutdown.await_count == 1

    run(scenario)


def test_endless_crashes_end_the_miner(run):
    async def scenario(client):
        started = sessions(client, RuntimeError("boom"))
        with pytest.raises(RuntimeError, match="boom"):
            await client.run()
        assert started.await_count == 1 + MAX_RESTARTS

    run(scenario)


def test_old_restarts_do_not_count(run, monkeypatch):
    async def scenario(client):
        now = 0.0

        def clock():
            nonlocal now
            now += twitch_module.RESTART_WINDOW.total_seconds()
            return now

        monkeypatch.setattr(twitch_module, "time", clock)
        started = sessions(client, *[RuntimeError("boom")] * (MAX_RESTARTS + 3), None)
        await client.run()
        assert started.await_count == MAX_RESTARTS + 4

    run(scenario)


def test_closing_while_the_websocket_can_not_connect(run):
    async def scenario(client):
        client.get_auth = AsyncMock(return_value=MagicMock(user_id=1))
        client.websocket.start = AsyncMock(side_effect=asyncio.Event().wait)
        running = asyncio.create_task(client.run())
        while not client.websocket.start.await_count:
            await asyncio.sleep(0)
        client.request_close()
        await asyncio.wait_for(running, 1)

    run(scenario)


def test_closing_while_waiting_for_the_restart(run, monkeypatch):
    monkeypatch.setattr(twitch_module, "RESTART_DELAY", 3600)

    async def scenario(client):
        started = sessions(client, RuntimeError("boom"))
        running = asyncio.create_task(client.run())
        await asyncio.sleep(0.05)
        client.request_close()
        await running
        assert started.await_count == 1

    # the default delay is long enough to notice a wait that can't be ended
    run(scenario)


def crash_in_background(client, crashes: int):
    """
    Runs the real main loop, with a critical task that dies a number of times.
    Afterwards, the user closes the application.
    """
    client.get_auth = AsyncMock(return_value=SimpleNamespace(user_id=1))
    client.websocket = MagicMock(start=AsyncMock())
    client.fetch_inventory = AsyncMock()
    client._watchtime_loop = AsyncMock()
    starts = 0

    @task_wrapper(critical=True)
    async def watch_loop(twitch):
        nonlocal starts
        starts += 1
        await asyncio.sleep(0)
        if starts <= crashes:
            raise RuntimeError("background")
        twitch.request_close()

    client._watch_loop = lambda: watch_loop(client)
    return lambda: starts


def test_crash_of_a_background_task_is_a_crash(run):
    async def scenario(client):
        crash_in_background(client, 1)
        with pytest.raises(RuntimeError, match="background"):
            await client.run()
        assert not client.close_requested.is_set()

    run(scenario, auto_restart=False)


def test_miner_restarts_after_a_crash_of_a_background_task(run):
    async def scenario(client):
        get_starts = crash_in_background(client, 2)
        await client.run()
        assert get_starts() == 3
        assert client.close_requested.is_set()
        assert client._state is State.EXIT

    run(scenario)


def test_crashed_websocket_can_be_stopped(run):
    # a restart isn't possible otherwise, because it has to stop everything first
    async def scenario(client):
        client.wait_until_login = AsyncMock(side_effect=RuntimeError("websocket"))
        client.websocket.add_topics([MagicMock(name="topic")])
        client.websocket.websockets[0].start_nowait()
        await asyncio.sleep(0.01)
        assert isinstance(client._failure, RuntimeError)
        await client.websocket.stop(clear_topics=True)

    run(scenario)


@pytest.mark.parametrize("error, auto_restart, count", [
    (RuntimeError("boom"), False, 1),
    (RuntimeError("boom"), True, 1 + MAX_RESTARTS),
])
def test_every_crash_sends_a_notification(run, monkeypatch, error, auto_restart, count):
    notify = AsyncMock()
    monkeypatch.setattr(twitch_module, "notify", notify)

    async def scenario(client):
        sessions(client, error)
        with pytest.raises(type(error)):
            await client.run()

    run(scenario, auto_restart=auto_restart)
    assert notify.await_count == count
    settings, event, message = notify.await_args.args
    assert event is Event.FATAL_ERROR
    assert str(error) in message


def test_regular_exit_sends_no_notification(run, monkeypatch):
    notify = AsyncMock()
    monkeypatch.setattr(twitch_module, "notify", notify)

    async def scenario(client):
        sessions(client, None)
        await client.run()

    run(scenario)
    assert not notify.called
