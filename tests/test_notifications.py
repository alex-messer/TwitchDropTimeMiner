"""Webhook and email notifications, sent to local servers only."""
from __future__ import annotations

import json
import asyncio
import smtplib
from types import SimpleNamespace

import pytest
from aiohttp import web
from yarl import URL

import notifications
from notifications import Event, notify, notify_soon, parse_notifications
from settings import default_settings
from utils import json_load, json_save

DEFAULTS = default_settings["notifications"]
WEBHOOK = {"webhook_events": ["claimed_drop"]}
EMAIL = {
    "smtp_host": "mail.test", "smtp_user": "me@mail.test", "smtp_password": "secret",
    "smtp_to": "you@mail.test", "email_events": ["fatal_error"],
}


@pytest.fixture(autouse=True)
def _no_environment(monkeypatch):
    monkeypatch.delenv("TDM_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("TDM_SMTP_PASSWORD", raising=False)


def make_settings(**changes):
    return SimpleNamespace(proxy=URL(), notifications={**DEFAULTS, **changes})


@pytest.fixture
def with_webhook():
    """Runs a scenario with a local webhook, and returns what it has received."""
    def runner(scenario, *, status: int = 204, delay: float = 0):
        received = []

        async def handler(request):
            await asyncio.sleep(delay)
            received.append(await request.json())
            return web.Response(status=status, headers={"Location": "/hook"})

        async def main():
            app = web.Application()
            app.router.add_post("/hook", handler)
            runner = web.AppRunner(app)
            await runner.setup()
            await web.TCPSite(runner, "127.0.0.1", 0).start()
            try:
                await scenario(f"http://127.0.0.1:{runner.addresses[0][1]}/hook")
            finally:
                await runner.cleanup()

        asyncio.run(main())
        return received
    return runner


@pytest.fixture
def mailbox(monkeypatch):
    """Replaces the connection to the mail server, and records what it was used for."""
    log = SimpleNamespace(calls=[], messages=[], error=None)

    class Server:
        def __init__(self, host, port, *, timeout, context=None):
            log.calls.append((type(self).__name__, host, port))
            if context is not None:
                log.calls.append(("verified", context.check_hostname))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def starttls(self, *, context):
            log.calls.append(("starttls", context.check_hostname))

        def login(self, user, password):
            if log.error is not None:
                raise log.error
            log.calls.append(("login", user, password))

        def send_message(self, message):
            log.messages.append(message)

    monkeypatch.setattr(smtplib, "SMTP", type("SMTP", (Server,), {}))
    monkeypatch.setattr(smtplib, "SMTP_SSL", type("SMTP_SSL", (Server,), {}))
    return log


def test_nothing_is_sent_by_default(mailbox):
    for event in Event:
        assert asyncio.run(notify(make_settings(), event, "text")) is False
    assert mailbox.messages == []


def test_webhook_receives_the_selected_events_only(with_webhook):
    async def scenario(url):
        settings = make_settings(webhook_url=url, **WEBHOOK)
        assert await notify(settings, Event.CLAIMED_DROP, "Aurora Skin") is True
        assert await notify(settings, Event.FATAL_ERROR, "boom") is False

    [body] = with_webhook(scenario)
    # Discord shows "content", Slack shows "text"
    assert body["content"] == body["text"]
    assert "Aurora Skin" in body["content"]
    assert body["event"] == "claimed_drop"


def test_long_messages_fit_into_the_limit_of_discord(with_webhook):
    async def scenario(url):
        settings = make_settings(webhook_url=url, **WEBHOOK)
        await notify(settings, Event.CLAIMED_DROP, "x" * 5000)

    [body] = with_webhook(scenario)
    assert len(body["content"]) <= 2000


@pytest.mark.parametrize("status", [302, 404, 500])
def test_rejected_webhook_is_reported_without_its_address(with_webhook, caplog, status):
    async def scenario(url):
        assert await notify(
            make_settings(webhook_url=url, **WEBHOOK), Event.CLAIMED_DROP, "text"
        ) is False

    assert len(with_webhook(scenario, status=status)) == 1
    assert str(status) in caplog.text
    # everyone who knows the address can use it
    assert "/hook" not in caplog.text


def test_unreachable_webhook_is_reported(caplog):
    settings = make_settings(webhook_url="http://127.0.0.1:9/hook", **WEBHOOK)
    assert asyncio.run(notify(settings, Event.CLAIMED_DROP, "text")) is False
    assert "Webhook" in caplog.text
    assert "/hook" not in caplog.text


def test_slow_webhook_is_given_up(with_webhook, monkeypatch, caplog):
    monkeypatch.setattr(notifications, "NOTIFY_TIMEOUT", 0.05)

    async def scenario(url):
        settings = make_settings(webhook_url=url, **WEBHOOK)
        assert await notify(settings, Event.CLAIMED_DROP, "text") is False

    with_webhook(scenario, delay=0.3)
    assert "Webhook" in caplog.text


def test_caller_does_not_wait_for_notify_soon(with_webhook):
    async def scenario(url):
        notify_soon(make_settings(webhook_url=url, **WEBHOOK), Event.CLAIMED_DROP, "text")
        tasks = asyncio.all_tasks() - {asyncio.current_task()}
        assert tasks
        await asyncio.wait(tasks, timeout=5)

    assert len(with_webhook(scenario, delay=0.05)) == 1


def test_email_is_encrypted(mailbox):
    assert asyncio.run(notify(make_settings(**EMAIL), Event.FATAL_ERROR, "boom")) is True
    assert mailbox.calls == [
        ("SMTP", "mail.test", 587),
        ("starttls", True),
        ("login", "me@mail.test", "secret"),
    ]
    [message] = mailbox.messages
    assert message["To"] == "you@mail.test"
    assert message["From"] == "me@mail.test"
    assert "boom" in message.get_content()


def test_email_with_implicit_encryption_and_another_sender(mailbox):
    settings = make_settings(**{**EMAIL, "smtp_port": 465, "smtp_from": "miner@mail.test"})
    assert asyncio.run(notify(settings, Event.FATAL_ERROR, "boom")) is True
    assert mailbox.calls[:2] == [("SMTP_SSL", "mail.test", 465), ("verified", True)]
    assert mailbox.messages[0]["From"] == "miner@mail.test"


def test_failed_email_is_reported(mailbox, caplog):
    mailbox.error = smtplib.SMTPAuthenticationError(535, b"wrong password")
    assert asyncio.run(notify(make_settings(**EMAIL), Event.FATAL_ERROR, "boom")) is False
    assert "wrong password" in caplog.text


def test_secrets_can_come_from_the_environment(with_webhook, mailbox, monkeypatch):
    monkeypatch.setenv("TDM_SMTP_PASSWORD", "from-environment")

    async def scenario(url):
        monkeypatch.setenv("TDM_WEBHOOK_URL", url)
        settings = make_settings(**{**EMAIL, "smtp_password": ""})
        assert await notify(settings, Event.TEST, "text") is True

    assert len(with_webhook(scenario)) == 1
    assert ("login", "me@mail.test", "from-environment") in mailbox.calls


def test_test_message_ignores_the_selected_events(with_webhook, mailbox):
    async def scenario(url):
        settings = make_settings(**{**EMAIL, "webhook_url": url, "email_events": []})
        assert await notify(settings, Event.TEST, "text") is True

    assert len(with_webhook(scenario)) == 1
    assert len(mailbox.messages) == 1


# settings

def test_valid_settings_are_normalized():
    raw = {
        **DEFAULTS, **EMAIL, "webhook_url": " https://hook.test/token ",
        "smtp_host": " mail.test ", "smtp_password": " spaces count ",
        "webhook_events": ["fatal_error", "claimed_drop", "fatal_error"],
    }
    parsed = parse_notifications(raw)
    assert parsed["webhook_url"] == "https://hook.test/token"
    assert parsed["smtp_host"] == "mail.test"
    assert parsed["smtp_password"] == " spaces count "
    assert parsed["webhook_events"] == ["fatal_error", "claimed_drop"]
    assert parse_notifications(DEFAULTS) == DEFAULTS


@pytest.mark.parametrize("changes", [
    {"webhook_url": "hook.test"},
    {"webhook_url": "file:///etc/passwd"},
    {"webhook_url": "https://"},
    {"webhook_url": "https://hook.test:port"},
    {"webhook_url": None},
    {"smtp_port": "587"},
    {"smtp_port": True},
    {"smtp_port": 0},
    {"smtp_port": 65536},
    {"smtp_host": 5},
    {"smtp_to": "you@mail.test\nBcc: all@mail.test"},
    {"webhook_events": ["unknown"]},
    {"webhook_events": ["test"]},
    {"email_events": "fatal_error"},
    {"email_events": [["fatal_error"]]},
    {"extra": ""},
])
def test_invalid_settings_are_rejected(changes):
    with pytest.raises(ValueError):
        parse_notifications({**DEFAULTS, **changes})


@pytest.mark.parametrize("value", [None, [], "text", {}, {"webhook_url": ""}])
def test_incomplete_settings_are_rejected(value):
    with pytest.raises(ValueError):
        parse_notifications(value)


def test_settings_file_of_older_versions(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"language": "Deutsch"}))
    assert json_load(path, default_settings)["notifications"] == DEFAULTS
    # written by hand, with most of it missing
    path.write_text(json.dumps({"notifications": {"webhook_events": ["claimed_drop"]}}))
    loaded = json_load(path, default_settings)
    assert loaded["notifications"] == {**DEFAULTS, "webhook_events": ["claimed_drop"]}
    json_save(path, loaded)
    assert json_load(path, default_settings) == loaded


def test_messages_name_the_account(with_webhook, monkeypatch):
    monkeypatch.setattr(notifications, "ACCOUNT_NAME", "alt")

    async def scenario(url):
        await notify(make_settings(webhook_url=url, **WEBHOOK), Event.CLAIMED_DROP, "text")

    [body] = with_webhook(scenario)
    assert body["content"].startswith("alt: ")
