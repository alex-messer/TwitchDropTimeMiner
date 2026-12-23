"""
The interface between the miner and whatever displays it.

The miner only ever talks to a UserInterface, and never asks it for anything besides showing
the login code. Everything the user decides reaches the miner by calling a method on Twitch.
This module must not import any GUI toolkit.
"""
from __future__ import annotations

from typing import Any, Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from collections import abc

    from yarl import URL

    from utils import Game
    from twitch import Twitch
    from channel import Channel
    from inventory import DropsCampaign, TimedDrop

    UIFactory = abc.Callable[[Twitch], "UserInterface"]


class StatusView(Protocol):
    def update(self, text: str) -> None: ...


class WebsocketView(Protocol):
    def update(self, idx: int, status: str | None = None, topics: int | None = None) -> None: ...

    def remove(self, idx: int) -> None: ...


class LoginView(Protocol):
    def update(self, status: str, user_id: int | None) -> None: ...

    async def ask_access_token(self, page_url: URL) -> str:
        """Lets the user log in on the page, and returns the access token this results in."""
        ...

    def set_can_logout(self, can_logout: bool) -> None: ...


class ProgressView(Protocol):
    def update_time(self) -> None:
        """Called every time Twitch.countdown changes."""


class ChannelView(Protocol):
    def display(self, channel: Channel, *, add: bool = False) -> None: ...

    def remove(self, channel: Channel) -> None: ...

    def clear(self) -> None: ...

    def set_watching(self, channel: Channel) -> None: ...

    def clear_watching(self) -> None: ...


class InventoryView(Protocol):
    async def add_campaign(self, campaign: DropsCampaign) -> None: ...

    def update_drop(self, drop: TimedDrop) -> None: ...

    def clear(self) -> None: ...


class TrayView(Protocol):
    def change_icon(self, state: str) -> None: ...

    def notify(self, message: str, title: str | None = None) -> Any: ...


class UserInterface(Protocol):
    status: StatusView
    websockets: WebsocketView
    login: LoginView
    progress: ProgressView
    channels: ChannelView
    inv: InventoryView
    tray: TrayView

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def print(self, message: str) -> None: ...

    def save(self, *, force: bool = False) -> None: ...

    def set_games(self, games: set[Game]) -> None: ...

    def display_drop(self, drop: TimedDrop) -> None: ...

    def clear_drop(self) -> None: ...

    def grab_attention(self, *, sound: bool = True) -> None: ...

    async def wait_until_dismissed(self) -> None:
        """Returns once the user doesn't need to see the interface of a stopped miner anymore."""

    def close_window(self) -> None: ...
