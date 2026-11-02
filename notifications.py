"""
Opt-in external notifications (webhook and email) for key miner events.

Everything here is off by default: nothing is sent unless the user configured a
destination and enabled the event in the `notifications` settings block. Secrets
(webhook URL, SMTP password) may also be supplied through environment variables so
they never have to live in settings.json:

    TDM_WEBHOOK_URL       overrides notifications.webhook_url
    TDM_SMTP_PASSWORD     overrides notifications.smtp_password

Failures are logged and swallowed - a broken webhook or mail server must never
interrupt mining.
"""
from __future__ import annotations

import os
import asyncio
import logging
import smtplib
from email.message import EmailMessage
from typing import TYPE_CHECKING, Any, Mapping

import aiohttp

if TYPE_CHECKING:
    from twitch import Twitch


logger = logging.getLogger("TwitchDrops")

EVENT_DROP_CLAIMED = "claimed_drop"
EVENT_FATAL_ERROR = "fatal_error"
KNOWN_EVENTS: frozenset[str] = frozenset({EVENT_DROP_CLAIMED, EVENT_FATAL_ERROR})

WEBHOOK_TIMEOUT = aiohttp.ClientTimeout(total=15)
ENV_WEBHOOK_URL = "TDM_WEBHOOK_URL"
ENV_SMTP_PASSWORD = "TDM_SMTP_PASSWORD"


async def send_webhook(url: str, event: str, message: str) -> None:
    """
    POST a JSON body to a Discord/Slack-style incoming webhook. The `content` field is
    the one both Discord and Slack read; generic receivers get it as well.
    Never raises.
    """
    try:
        payload = {"content": f"[{event}] {message}", "event": event, "message": message}
        async with aiohttp.ClientSession(timeout=WEBHOOK_TIMEOUT) as session:
            async with session.post(url, json=payload) as response:
                if response.status >= 400:
                    logger.error(f"Webhook notification for '{event}' failed: HTTP {response.status}")
                else:
                    logger.debug(f"Webhook notification for '{event}' sent")
    except Exception as e:
        logger.error(f"Webhook notification for '{event}' failed: {e!r}")


def _send_email_blocking(smtp: Mapping[str, Any], subject: str, body: str) -> None:
    host = str(smtp.get("smtp_host") or "")
    port = int(smtp.get("smtp_port") or 587)
    user = str(smtp.get("smtp_user") or "")
    password = os.environ.get(ENV_SMTP_PASSWORD) or str(smtp.get("smtp_password") or "")
    from_addr = str(smtp.get("smtp_from") or user)
    to_addr = str(smtp.get("smtp_to") or "")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=15) as server:
        server.starttls()
        if user:
            server.login(user, password)
        server.send_message(msg)


async def send_email(smtp: Mapping[str, Any], event: str, message: str) -> None:
    """
    Send a plain-text email via stdlib smtplib, run in a worker thread because smtplib
    is blocking. Never raises.
    """
    try:
        subject = f"TwitchDropsMiner: {event}"
        await asyncio.to_thread(_send_email_blocking, smtp, subject, message)
        logger.debug(f"Email notification for '{event}' sent")
    except Exception as e:
        logger.error(f"Email notification for '{event}' failed: {e!r}")


def _event_set(value: Any) -> set[str]:
    # sets are serialized as JSON lists, so accept either form
    if isinstance(value, (set, frozenset, list, tuple)):
        return {str(v) for v in value}
    return set()


async def notify(twitch: Twitch, event: str, message: str) -> None:
    """
    Dispatch `event` to every enabled channel (webhook and/or email) that opted into it.
    Channels run concurrently; each one's failure is logged independently.
    """
    if event not in KNOWN_EVENTS:
        logger.error(f"Unknown notification event: {event}")
        return
    try:
        cfg = twitch.settings.notifications
    except Exception:
        return
    if not isinstance(cfg, Mapping):
        return

    tasks: list[Any] = []

    webhook_url = os.environ.get(ENV_WEBHOOK_URL) or str(cfg.get("webhook_url") or "")
    if webhook_url and event in _event_set(cfg.get("webhook_events")):
        tasks.append(send_webhook(webhook_url, event, message))

    smtp_ready = bool(cfg.get("smtp_host")) and bool(cfg.get("smtp_to"))
    if smtp_ready and event in _event_set(cfg.get("email_events")):
        tasks.append(send_email(cfg, event, message))

    if not tasks:
        return
    # each coroutine already swallows its own exceptions; return_exceptions is a backstop
    await asyncio.gather(*tasks, return_exceptions=True)
