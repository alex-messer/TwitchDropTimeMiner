"""
Messages about important events, sent to a webhook or by email.

Nothing is sent, unless the user has entered a destination and selected the event for it.
Both secrets can come from the environment instead of the settings file: TDM_WEBHOOK_URL and
TDM_SMTP_PASSWORD. A failed notification is only logged, since it must never stop the mining.
"""
from __future__ import annotations

import os
import ssl
import asyncio
import logging
import smtplib
from enum import Enum
from email.message import EmailMessage
from typing import Any, TypedDict, TYPE_CHECKING

import aiohttp
from yarl import URL

from translate import _
from constants import ACCOUNT_NAME

if TYPE_CHECKING:
    from collections import abc

    from settings import Settings


logger = logging.getLogger("TwitchDrops")
SEND_TIMEOUT = 15  # seconds, for a single step
NOTIFY_TIMEOUT = 30  # seconds, for everything
WEBHOOK_LIMIT = 1900  # characters, Discord rejects more than 2000
SMTP_SSL_PORT = 465  # encrypted from the start, all others use STARTTLS


class Event(Enum):
    CLAIMED_DROP = "claimed_drop"
    FATAL_ERROR = "fatal_error"
    # requested by the user, so it can't be selected
    TEST = "test"


class NotificationSettings(TypedDict):
    webhook_url: str
    webhook_events: list[str]
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from: str
    smtp_to: str
    email_events: list[str]


default_notifications: NotificationSettings = {
    "webhook_url": "",
    "webhook_events": [],
    "smtp_host": "",
    "smtp_port": 587,
    "smtp_user": "",
    "smtp_password": "",
    "smtp_from": "",
    "smtp_to": "",
    "email_events": [],
}
SELECTABLE_EVENTS = frozenset((Event.CLAIMED_DROP.value, Event.FATAL_ERROR.value))
# the event loop only keeps weak references to its tasks
_background: set[asyncio.Task[bool]] = set()


class InvalidWebhook(ValueError):
    """
    Raised when the webhook address can't be used.
    """


def parse_notifications(value: object) -> NotificationSettings:
    """
    Checks what the user has entered. Raises ValueError if it can't be used.
    """
    if not isinstance(value, dict) or value.keys() != default_notifications.keys():
        raise ValueError("Unexpected fields")
    webhook_url = _parse_text(value["webhook_url"])
    if webhook_url and not is_website(webhook_url):
        raise InvalidWebhook("Invalid webhook address")
    port = value["smtp_port"]
    if type(port) is not int or not 0 < port < 65536:
        raise ValueError("Invalid port")
    password = value["smtp_password"]
    if not isinstance(password, str):
        raise ValueError("Invalid password")
    return {
        "webhook_url": webhook_url,
        "webhook_events": _parse_events(value["webhook_events"]),
        "smtp_host": _parse_text(value["smtp_host"]),
        "smtp_port": port,
        "smtp_user": _parse_text(value["smtp_user"]),
        "smtp_password": password,
        "smtp_from": _parse_text(value["smtp_from"]),
        "smtp_to": _parse_text(value["smtp_to"]),
        "email_events": _parse_events(value["email_events"]),
    }


def _parse_text(value: object) -> str:
    if not isinstance(value, str) or not value.strip().isprintable():
        raise ValueError("Invalid text")
    return value.strip()


def _parse_events(value: object) -> list[str]:
    if not isinstance(value, list) or not all(
        isinstance(event, str) and event in SELECTABLE_EVENTS for event in value
    ):
        raise ValueError("Invalid events")
    return list(dict.fromkeys(value))


def is_website(address: str) -> bool:
    try:
        url = URL(address)
    except ValueError:
        return False
    return url.scheme in ("https", "http") and bool(url.host)


async def notify(settings: Settings, event: Event, message: str) -> bool:
    """
    Sends the message to every destination the event is selected for.
    Returns True if there was at least one, and all of them have accepted it.
    """
    config = settings.notifications
    title = _("gui", "notifications", event.value)
    if ACCOUNT_NAME:
        title = f"{ACCOUNT_NAME}: {title}"
    sending: list[abc.Awaitable[bool]] = []
    webhook_url = os.environ.get("TDM_WEBHOOK_URL") or config["webhook_url"]
    if webhook_url and _is_selected(event, config["webhook_events"]):
        payload = {
            "event": event.value,
            "message": message,
            # shown by Discord
            "content": (text := f"{title}\n{message}"[:WEBHOOK_LIMIT]),
            # shown by Slack
            "text": text,
        }
        sending.append(_send("Webhook", _post(webhook_url, payload, settings.proxy)))
    if config["smtp_host"] and config["smtp_to"] and _is_selected(event, config["email_events"]):
        sending.append(_send("Email", asyncio.to_thread(_send_email, config, title, message)))
    if event is Event.TEST and not sending:
        logger.error("There's no complete destination for notifications")
    results = await asyncio.gather(*sending)
    return bool(results) and all(results)


def notify_soon(settings: Settings, event: Event, message: str) -> None:
    """
    Same as notify, for callers that can't wait for a slow server.
    """
    task = asyncio.create_task(notify(settings, event, message))
    _background.add(task)
    task.add_done_callback(_background.discard)


def _is_selected(event: Event, selected: list[str]) -> bool:
    return event is Event.TEST or event.value in selected


async def _send(name: str, sending: abc.Awaitable[None]) -> bool:
    try:
        await asyncio.wait_for(sending, NOTIFY_TIMEOUT)
    except Exception as exc:
        logger.error(f"{name} notification failed: {type(exc).__name__}: {exc}")
        return False
    return True


async def _post(url: str, payload: dict[str, Any], proxy: URL) -> None:
    timeout = aiohttp.ClientTimeout(total=SEND_TIMEOUT)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(
            url, json=payload, proxy=proxy or None, allow_redirects=False
        ) as response:
            # NOTE: raise_for_status can't be used, because its message contains the address
            if response.status >= 300:
                raise RuntimeError(f"HTTP status {response.status}")


def _send_email(config: NotificationSettings, title: str, text: str) -> None:
    # NOTE: This runs in a worker thread, to not hold up everything else.
    message = EmailMessage()
    message["Subject"] = f"Twitch Drops Miner: {title}"
    message["From"] = config["smtp_from"] or config["smtp_user"]
    message["To"] = config["smtp_to"]
    message.set_content(text)
    host, port = config["smtp_host"], config["smtp_port"]
    # NOTE: without a context, smtplib doesn't verify the certificate
    context = ssl.create_default_context()
    server: smtplib.SMTP
    if port == SMTP_SSL_PORT:
        server = smtplib.SMTP_SSL(host, port, timeout=SEND_TIMEOUT, context=context)
    else:
        server = smtplib.SMTP(host, port, timeout=SEND_TIMEOUT)
    with server:
        if port != SMTP_SSL_PORT:
            server.starttls(context=context)
        if config["smtp_user"]:
            password = os.environ.get("TDM_SMTP_PASSWORD") or config["smtp_password"]
            server.login(config["smtp_user"], password)
        server.send_message(message)
