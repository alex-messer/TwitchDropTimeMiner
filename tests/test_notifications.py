"""
Tests for the opt-in webhook/email notifications (notifications.py).

No real network I/O: send_webhook/send_email are replaced by recorders, and the
webhook failure test points aiohttp at an unroutable local port.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

import notifications
from notifications import notify, send_webhook, EVENT_DROP_CLAIMED, EVENT_FATAL_ERROR


def _twitch(**cfg):
    base = {
        "webhook_url": "",
        "webhook_events": set(),
        "smtp_host": "",
        "smtp_port": 587,
        "smtp_user": "",
        "smtp_password": "",
        "smtp_from": "",
        "smtp_to": "",
        "email_events": set(),
    }
    base.update(cfg)
    return SimpleNamespace(settings=SimpleNamespace(notifications=base))


@pytest.fixture
def recorder(monkeypatch):
    calls = {"webhook": [], "email": []}

    async def fake_webhook(url, event, message):
        calls["webhook"].append((url, event, message))

    async def fake_email(smtp, event, message):
        calls["email"].append((smtp, event, message))

    monkeypatch.setattr(notifications, "send_webhook", fake_webhook)
    monkeypatch.setattr(notifications, "send_email", fake_email)
    monkeypatch.delenv("TDM_WEBHOOK_URL", raising=False)
    return calls


def test_defaults_send_nothing(recorder):
    asyncio.run(notify(_twitch(), EVENT_DROP_CLAIMED, "drop"))
    asyncio.run(notify(_twitch(), EVENT_FATAL_ERROR, "boom"))
    assert recorder == {"webhook": [], "email": []}


def test_url_without_opted_in_event_sends_nothing(recorder):
    twitch = _twitch(webhook_url="https://example.invalid/hook", smtp_host="h", smtp_to="a@b")
    asyncio.run(notify(twitch, EVENT_DROP_CLAIMED, "drop"))
    assert recorder == {"webhook": [], "email": []}


def test_webhook_fires_only_for_enabled_events(recorder):
    twitch = _twitch(
        webhook_url="https://example.invalid/hook",
        webhook_events=[EVENT_DROP_CLAIMED],  # lists are accepted (JSON round-trip)
    )
    asyncio.run(notify(twitch, EVENT_DROP_CLAIMED, "drop"))
    asyncio.run(notify(twitch, EVENT_FATAL_ERROR, "boom"))
    assert recorder["webhook"] == [("https://example.invalid/hook", EVENT_DROP_CLAIMED, "drop")]
    assert recorder["email"] == []


def test_email_requires_host_recipient_and_event(recorder):
    no_host = _twitch(smtp_to="a@b", email_events={EVENT_FATAL_ERROR})
    asyncio.run(notify(no_host, EVENT_FATAL_ERROR, "boom"))
    assert recorder["email"] == []

    ready = _twitch(smtp_host="smtp.example.invalid", smtp_to="a@b", email_events={EVENT_FATAL_ERROR})
    asyncio.run(notify(ready, EVENT_FATAL_ERROR, "boom"))
    assert len(recorder["email"]) == 1


def test_env_webhook_url_enables_webhook(recorder, monkeypatch):
    monkeypatch.setenv("TDM_WEBHOOK_URL", "https://env.invalid/hook")
    twitch = _twitch(webhook_events={EVENT_DROP_CLAIMED})
    asyncio.run(notify(twitch, EVENT_DROP_CLAIMED, "drop"))
    assert recorder["webhook"][0][0] == "https://env.invalid/hook"


def test_unknown_event_is_rejected(recorder):
    twitch = _twitch(webhook_url="https://example.invalid/hook", webhook_events={"nope"})
    asyncio.run(notify(twitch, "nope", "x"))
    assert recorder == {"webhook": [], "email": []}


def test_failing_webhook_does_not_raise_or_block_email(monkeypatch):
    seen = {"email": 0}

    async def failing_webhook(url, event, message):
        # the real send_webhook swallows its errors; simulate a leaked one to check gather
        raise RuntimeError("boom")

    async def fake_email(smtp, event, message):
        seen["email"] += 1

    monkeypatch.setattr(notifications, "send_webhook", failing_webhook)
    monkeypatch.setattr(notifications, "send_email", fake_email)
    twitch = _twitch(
        webhook_url="https://example.invalid/hook",
        webhook_events={EVENT_FATAL_ERROR},
        smtp_host="h",
        smtp_to="a@b",
        email_events={EVENT_FATAL_ERROR},
    )
    asyncio.run(notify(twitch, EVENT_FATAL_ERROR, "boom"))
    assert seen["email"] == 1


def test_send_webhook_swallows_connection_errors():
    # port 9 on localhost is closed; the request must fail quietly
    asyncio.run(send_webhook("http://127.0.0.1:9/hook", EVENT_DROP_CLAIMED, "drop"))
