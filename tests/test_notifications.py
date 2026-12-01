"""
Tests for notifications.py. No external network: senders are replaced by recorders, or the
webhook goes to a local aiohttp server / a closed local port.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from aiohttp import web

import notifications
from notifications import (
    notify, notify_soon, send_webhook, EVENT_DROP_CLAIMED, EVENT_FATAL_ERROR
)
from settings import default_settings


def _twitch(**cfg):
    return SimpleNamespace(settings=SimpleNamespace(
        notifications={**default_settings["notifications"], **cfg}
    ))


@pytest.fixture
def recorder(monkeypatch):
    calls = {"webhook": [], "email": []}

    async def fake_webhook(url, event, message):
        calls["webhook"].append((url, event, message))

    async def fake_email(cfg, event, message):
        calls["email"].append((cfg["smtp_to"], event, message))

    monkeypatch.setattr(notifications, "send_webhook", fake_webhook)
    monkeypatch.setattr(notifications, "send_email", fake_email)
    monkeypatch.delenv("TDM_WEBHOOK_URL", raising=False)
    return calls


def test_defaults_send_nothing(recorder):
    asyncio.run(notify(_twitch(), EVENT_DROP_CLAIMED, "drop"))
    asyncio.run(notify(_twitch(), EVENT_FATAL_ERROR, "boom"))
    assert recorder == {"webhook": [], "email": []}


def test_destination_without_listed_event_sends_nothing(recorder):
    twitch = _twitch(webhook_url="https://hook.invalid", smtp_host="h", smtp_to="a@b")
    asyncio.run(notify(twitch, EVENT_DROP_CLAIMED, "drop"))
    assert recorder == {"webhook": [], "email": []}


def test_only_listed_events_fire(recorder):
    twitch = _twitch(
        webhook_url="https://hook.invalid", webhook_events=[EVENT_DROP_CLAIMED],
        smtp_host="h", smtp_to="a@b", email_events=[EVENT_FATAL_ERROR],
    )
    asyncio.run(notify(twitch, EVENT_DROP_CLAIMED, "drop"))
    asyncio.run(notify(twitch, EVENT_FATAL_ERROR, "boom"))
    assert recorder["webhook"] == [("https://hook.invalid", EVENT_DROP_CLAIMED, "drop")]
    assert recorder["email"] == [("a@b", EVENT_FATAL_ERROR, "boom")]


def test_email_needs_host(recorder):
    asyncio.run(notify(_twitch(smtp_to="a@b", email_events=[EVENT_FATAL_ERROR]), EVENT_FATAL_ERROR, "x"))
    assert recorder["email"] == []


def test_env_webhook_url(recorder, monkeypatch):
    monkeypatch.setenv("TDM_WEBHOOK_URL", "https://env.invalid")
    asyncio.run(notify(_twitch(webhook_events=[EVENT_DROP_CLAIMED]), EVENT_DROP_CLAIMED, "drop"))
    assert recorder["webhook"][0][0] == "https://env.invalid"


def test_broken_settings_do_not_raise():
    asyncio.run(notify(SimpleNamespace(settings=SimpleNamespace()), EVENT_FATAL_ERROR, "x"))


def test_notify_is_bounded_by_timeout(monkeypatch):
    async def hang(url, event, message):
        await asyncio.sleep(60)

    monkeypatch.setattr(notifications, "send_webhook", hang)
    monkeypatch.setattr(notifications, "NOTIFY_TIMEOUT", 0.1)
    twitch = _twitch(webhook_url="https://hook.invalid", webhook_events=[EVENT_FATAL_ERROR])

    async def run():
        await asyncio.wait_for(notify(twitch, EVENT_FATAL_ERROR, "x"), 5)
    asyncio.run(run())  # returns quietly instead of hanging 60s


def test_notify_soon_does_not_block_caller(monkeypatch):
    async def slow(url, event, message):
        await asyncio.sleep(0.2)
        state["sent"] = True

    state = {"sent": False}
    monkeypatch.setattr(notifications, "send_webhook", slow)
    twitch = _twitch(webhook_url="https://hook.invalid", webhook_events=[EVENT_DROP_CLAIMED])

    async def run():
        notify_soon(twitch, EVENT_DROP_CLAIMED, "drop")
        assert state["sent"] is False  # caller continues immediately
        assert len(notifications._background) == 1  # reference kept until done
        await asyncio.gather(*notifications._background)
        assert state["sent"] is True
        await asyncio.sleep(0)
        assert not notifications._background
    asyncio.run(run())


def test_send_webhook_posts_discord_and_slack_fields():
    received = []

    async def handler(request):
        received.append(await request.json())
        return web.Response(status=204)

    async def run():
        app = web.Application()
        app.router.add_post("/hook", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            await send_webhook(f"http://127.0.0.1:{port}/hook", EVENT_FATAL_ERROR, "x" * 5000)
        finally:
            await runner.cleanup()
    asyncio.run(run())
    body = received[0]
    assert body["content"] == body["text"]
    assert body["content"].startswith(f"[{EVENT_FATAL_ERROR}] ")
    assert len(body["content"]) <= 2000  # Discord limit
    assert body["event"] == EVENT_FATAL_ERROR


def test_send_webhook_swallows_connection_errors():
    # nothing listens on port 9; must log, not raise
    asyncio.run(send_webhook("http://127.0.0.1:9/hook", EVENT_DROP_CLAIMED, "drop"))
