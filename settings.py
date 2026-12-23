from __future__ import annotations

from typing import Any, TypedDict, TYPE_CHECKING

from yarl import URL

from utils import json_load, json_save
from constants import SETTINGS_PATH, DEFAULT_LANG, PriorityMode
from notifications import NotificationSettings, default_notifications

if TYPE_CHECKING:
    from main import ParsedArgs


class SettingsFile(TypedDict):
    proxy: URL
    language: str
    auto_restart: bool
    web_dark_mode: bool
    exclude: set[str]
    priority: list[str]
    autostart_tray: bool
    extend_streaks: bool
    autoclaim_points: bool
    connection_quality: int
    tray_notifications: bool
    enable_badges_emotes: bool
    available_drops_check: bool
    priority_mode: PriorityMode
    notifications: NotificationSettings


default_settings: SettingsFile = {
    "proxy": URL(),
    "priority": [],
    "exclude": set(),
    # NOTE: not named dark_mode, because older versions stored that one as disabled by default
    "web_dark_mode": True,
    "auto_restart": False,
    "autostart_tray": False,
    "extend_streaks": True,
    "autoclaim_points": True,
    "connection_quality": 1,
    "language": DEFAULT_LANG,
    "tray_notifications": True,
    "enable_badges_emotes": False,
    "available_drops_check": False,
    "priority_mode": PriorityMode.PRIORITY_ONLY,
    "notifications": default_notifications,
}


class Settings:
    # from args
    log: bool
    tray: bool
    dump: bool
    headless: bool
    # args properties
    debug_ws: int
    debug_gql: int
    logging_level: int
    # from settings file
    proxy: URL
    language: str
    auto_restart: bool
    web_dark_mode: bool
    exclude: set[str]
    priority: list[str]
    autostart_tray: bool
    extend_streaks: bool
    autoclaim_points: bool
    connection_quality: int
    tray_notifications: bool
    enable_badges_emotes: bool
    available_drops_check: bool
    priority_mode: PriorityMode
    notifications: NotificationSettings

    PASSTHROUGH = ("_settings", "_args", "_altered")

    def __init__(self, args: ParsedArgs):
        self._settings: SettingsFile = json_load(SETTINGS_PATH, default_settings)
        self._args: ParsedArgs = args
        self._altered: bool = False

    # default logic of reading settings is to check args first, then the settings file
    def __getattr__(self, name: str, /) -> Any:
        if name in self.PASSTHROUGH:
            # passthrough
            return getattr(super(), name)
        elif hasattr(self._args, name):
            return getattr(self._args, name)
        elif name in self._settings:
            return self._settings[name]  # type: ignore[literal-required]
        return getattr(super(), name)

    def __setattr__(self, name: str, value: Any, /) -> None:
        if name in self.PASSTHROUGH:
            # passthrough
            return super().__setattr__(name, value)
        elif name in self._settings:
            self._settings[name] = value  # type: ignore[literal-required]
            self._altered = True
            return
        raise TypeError(f"{name} is missing a custom setter")

    def __delattr__(self, name: str, /) -> None:
        raise RuntimeError("settings can't be deleted")

    def set_proxy(self, raw_url: str) -> bool:
        """
        Sets the proxy, or removes it if the URL isn't valid.
        """
        try:
            url = URL(raw_url)
            valid = url.host is not None and url.port is not None
        except ValueError:
            valid = False
        self.proxy = url if valid else URL()
        return valid

    def alter(self) -> None:
        self._altered = True

    def save(self, *, force: bool = False) -> None:
        if self._altered or force:
            json_save(SETTINGS_PATH, self._settings, sort=True)
