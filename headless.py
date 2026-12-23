"""The user interface of --headless: every status update becomes a log line."""
from __future__ import annotations

import logging
from typing import TextIO, TYPE_CHECKING

from exceptions import LoginException

if TYPE_CHECKING:
    from yarl import URL

    from utils import Game
    from twitch import Twitch
    from channel import Channel
    from inventory import DropsCampaign, TimedDrop


logger = logging.getLogger("TwitchDrops")

# Headless status lines go through their own child logger, so main.py can show them on
# stdout at INFO without raising the "TwitchDrops" logger level (which would also change
# what the --log file records). Records propagate to the parent's handlers regardless of
# the parent's level, so the stdout/file handlers on "TwitchDrops" still receive them.
status_logger = logging.getLogger("TwitchDrops.headless")


def attach_headless_stdout(
    target: logging.Logger, stream: TextIO | None, formatter: logging.Formatter
) -> None:
    """
    Makes headless status visible on `stream` (normally sys.stdout) without changing the
    verbosity of `target`. Status lines are INFO-level records on status_logger, which
    propagates to handlers on its ancestors regardless of their level, so the handler
    goes on `target` and still receives them when `target` itself is set higher.
    """
    status_logger.setLevel(logging.INFO)
    if stream is None:
        # windowed builds have no stdout; nothing to attach to
        return
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    target.addHandler(handler)


class _HeadlessStatus:
    def update(self, text: str) -> None:
        status_logger.info(f"Status: {text}")


class _HeadlessWebsocketStatus:
    def update(self, idx: int, status: str | None = None, topics: int | None = None) -> None:
        if status is not None:
            status_logger.info(f"Websocket[{idx}]: {status}")
        elif topics is not None:
            logger.debug(f"Websocket[{idx}]: {topics} topics")

    def remove(self, idx: int) -> None:
        pass


class _HeadlessLoginForm:
    async def ask_access_token(self, page_url: URL) -> str:
        raise LoginException(
            "Logging in needs a window. Log in without --headless first, "
            "then copy the cookies.jar file to this application."
        )

    def update(self, status: str, user_id: int | None) -> None:
        status_logger.info(f"Login: {status}" + (f" (user_id={user_id})" if user_id else ""))

    def set_can_logout(self, can_logout: bool) -> None:
        pass


class _HeadlessProgress:
    def update_time(self) -> None:
        pass


class _HeadlessChannelList:
    def clear(self) -> None:
        pass

    def clear_watching(self) -> None:
        pass

    def set_watching(self, channel: Channel) -> None:
        status_logger.info(f"Now watching: {channel.name}")

    def display(self, channel: Channel, *, add: bool = False) -> None:
        pass

    def remove(self, channel: Channel) -> None:
        pass


class _HeadlessInventoryOverview:
    def clear(self) -> None:
        pass

    async def add_campaign(self, campaign: DropsCampaign) -> None:
        pass

    def update_drop(self, drop: TimedDrop) -> None:
        pass


class _HeadlessTrayIcon:
    def change_icon(self, state: str) -> None:
        status_logger.info(f"State: {state}")

    def notify(self, message: str, title: str | None = None) -> None:
        status_logger.info(f"{title + ': ' if title else ''}{message}".replace('\n', ' '))


class HeadlessGUIManager:
    def __init__(self, twitch: Twitch) -> None:
        self.status = _HeadlessStatus()
        self.websockets = _HeadlessWebsocketStatus()
        self.login = _HeadlessLoginForm()
        self.progress = _HeadlessProgress()
        self.channels = _HeadlessChannelList()
        self.inv = _HeadlessInventoryOverview()
        self.tray = _HeadlessTrayIcon()
        status_logger.info("Running in headless mode - no GUI window will be created")

    async def wait_until_dismissed(self) -> None:
        # Headless has no window to keep open for a human to read a crash traceback in -
        # return immediately so an external supervisor/watchdog can restart the process
        # on exit instead of it hanging forever waiting for a window nobody can close.
        return
    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def close_window(self) -> None:
        status_logger.info("Headless run shut down")

    def save(self, *, force: bool = False) -> None:
        pass

    def grab_attention(self, *, sound: bool = True) -> None:
        pass

    def set_games(self, games: set[Game]) -> None:
        pass

    def display_drop(self, drop: TimedDrop) -> None:
        pass

    def clear_drop(self) -> None:
        pass

    def print(self, message: str) -> None:
        status_logger.info(message)
