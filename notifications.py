"""
Opt-in external notifications (webhook and email) for key miner events.

Off by default: nothing is sent unless a destination is configured and the event is listed
in the `notifications` settings block. Secrets may come from the environment instead of
settings.json (handy for Docker):

    TDM_WEBHOOK_URL       overrides notifications.webhook_url
    TDM_SMTP_PASSWORD     overrides notifications.smtp_password

Failures are logged and swallowed - a broken webhook or mail server must never stop mining.
"""
from __future__ import annotations

import os
import asyncio
import logging
import smtplib
from email.message import EmailMessage
from typing import TYPE_CHECKING, Any

import aiohttp

if TYPE_CHECKING:
    from twitch import Twitch
    from settings import NotificationsSettings


logger = logging.getLogger("TwitchDrops")

EVENT_DROP_CLAIMED = "claimed_drop"
EVENT_FATAL_ERROR = "fatal_error"

SEND_TIMEOUT = 15  # seconds, per channel
NOTIFY_TIMEOUT = 30  # seconds, upper bound for one notify() call
WEBHOOK_MAX_CHARS = 1900  # Discord rejects "content" over 2000 characters
ENV_WEBHOOK_URL = "TDM_WEBHOOK_URL"
ENV_SMTP_PASSWORD = "TDM_SMTP_PASSWORD"

# strong references to fire-and-forget tasks, so they aren't garbage collected mid-flight
_background: set[asyncio.Task[None]] = set()


async def send_webhook(url: str, event: str, message: str) -> None:
    """
    POST JSON to a Discord ("content") / Slack ("text") / generic incoming webhook.
    Never raises.
    """
    text = f"[{event}] {message}"[:WEBHOOK_MAX_CHARS]
    payload = {"content": text, "text": text, "event": event, "message": message}
    try:
        timeout = aiohttp.ClientTimeout(total=SEND_TIMEOUT)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload) as response:
                if response.status >= 400:
                    logger.error(f"Webhook notification '{event}' failed: HTTP {response.status}")
    except Exception as exc:
        logger.error(f"Webhook notification '{event}' failed: {exc!r}")


def _send_email_blocking(cfg: NotificationsSettings, event: str, message: str) -> None:
    user = cfg["smtp_user"]
    password = os.environ.get(ENV_SMTP_PASSWORD) or cfg["smtp_password"]
    msg = EmailMessage()
    msg["Subject"] = f"TwitchDropsMiner: {event}"
    msg["From"] = cfg["smtp_from"] or user
    msg["To"] = cfg["smtp_to"]
    msg.set_content(message)
    port = cfg["smtp_port"]
    if port == 465:  # implicit TLS
        server: smtplib.SMTP = smtplib.SMTP_SSL(cfg["smtp_host"], port, timeout=SEND_TIMEOUT)
    else:
        server = smtplib.SMTP(cfg["smtp_host"], port, timeout=SEND_TIMEOUT)
    with server:
        if port != 465:
            server.starttls()  # never send credentials in plain text
        if user:
            server.login(user, password)
        server.send_message(msg)


async def send_email(cfg: NotificationsSettings, event: str, message: str) -> None:
    """
    Plain-text email via stdlib smtplib, in a worker thread (smtplib blocks). Never raises.
    """
    try:
        await asyncio.to_thread(_send_email_blocking, cfg, event, message)
    except Exception as exc:
        logger.error(f"Email notification '{event}' failed: {exc!r}")


async def notify(twitch: Twitch, event: str, message: str) -> None:
    """
    Send `event` to every configured channel that lists it, concurrently.
    Bounded by NOTIFY_TIMEOUT. Never raises.
    """
    try:
        cfg: NotificationsSettings = twitch.settings.notifications
        coros: list[Any] = []
        webhook_url = os.environ.get(ENV_WEBHOOK_URL) or cfg["webhook_url"]
        if webhook_url and event in cfg["webhook_events"]:
            coros.append(send_webhook(webhook_url, event, message))
        if cfg["smtp_host"] and cfg["smtp_to"] and event in cfg["email_events"]:
            coros.append(send_email(cfg, event, message))
        if coros:
            await asyncio.wait_for(asyncio.gather(*coros), NOTIFY_TIMEOUT)
    except asyncio.TimeoutError:
        logger.error(f"Notification '{event}' timed out after {NOTIFY_TIMEOUT}s")
    except Exception as exc:
        logger.error(f"Notification '{event}' failed: {exc!r}")


def notify_soon(twitch: Twitch, event: str, message: str) -> None:
    """
    Fire-and-forget notify(), for hot paths (drop claiming) that must not wait on I/O.
    """
    task = asyncio.create_task(notify(twitch, event, message))
    _background.add(task)
    task.add_done_callback(_background.discard)
