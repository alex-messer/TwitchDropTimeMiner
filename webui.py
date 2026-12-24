"""The user interface shown as a web page in its own window."""
from __future__ import annotations

import sys
import asyncio
import logging
from collections import ChainMap
from inspect import signature
from typing import Any, TYPE_CHECKING

from yarl import URL

from tray import TrayIcon
from cache import ImageCache
from translate import _
from autostart import Autostart
from dialogs import show_error
from followers import FollowerTracker
from window_process import WindowProcess
from notifications import Event, InvalidWebhook, notify, parse_notifications
from web_server import CommandError, WebServer
from utils import find_access_token, json_save, webopen
from constants import (
    CALL,
    HAS_OWN_DATA_DIR,
    OUTPUT_FORMATTER,
    SNAPSHOT_PATH,
    WEB_PATH,
    WINDOW_TITLE,
    URLType,
    State,
    PriorityMode,
)
from web_state import (
    SCHEMA_VERSION,
    Store,
    campaign_images,
    campaign_item,
    channel_item,
    current_drop_item,
    follower_item,
    image_id,
    load_snapshot,
    settings_item,
    unmask_notifications,
    unmask_proxy,
)

if TYPE_CHECKING:
    from pathlib import Path

    from utils import Game
    from twitch import Twitch
    from channel import Channel
    from followers import FollowedChannel
    from constants import JsonType
    from inventory import DropsCampaign, TimedDrop
    from notifications import NotificationSettings


logger = logging.getLogger("TwitchDrops")
# updates are collected for this long before they're sent out together, in seconds
UPDATE_DELAY = 0.05
# --color-background-body of the light and the dark theme, see frontend/src/tokens.css
BACKGROUNDS = {"light": "#f7f7f8", "dark": "#0e0e10"}
# what the window needs, shown to the user if it can't be opened
WINDOW_COMPONENTS = {
    "win32": (
        "Microsoft Edge WebView2 Runtime\n"
        "https://developer.microsoft.com/microsoft-edge/webview2/"
    ),
    "linux": "GTK 3, WebKitGTK 4.1, PyGObject",
    "darwin": "WebKit (macOS)",
}
BOOL_SETTINGS = frozenset((
    "web_dark_mode",
    "auto_restart",
    "autostart_tray",
    "tray_notifications",
    "autoclaim_points",
    "extend_streaks",
    "enable_badges_emotes",
    "available_drops_check",
))


class _LogHandler(logging.Handler):
    def __init__(self, ui: WebUI) -> None:
        # NOTE: debug messages include request headers, and with them the access token
        super().__init__(CALL)
        self._ui = ui
        self.setFormatter(OUTPUT_FORMATTER)

    def emit(self, record: logging.LogRecord) -> None:
        self._ui.print(self.format(record))


class _Status:
    def __init__(self, store: Store) -> None:
        self._store = store
        self.update("")

    def update(self, text: str) -> None:
        self._store.set("status", text)


class _Websockets:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._entries: dict[int, JsonType] = {}

    def update(self, idx: int, status: str | None = None, topics: int | None = None) -> None:
        entry = self._entries.setdefault(idx, {"id": str(idx), "status": "", "topics": 0})
        if status is not None:
            entry["status"] = status
        if topics is not None:
            entry["topics"] = topics
        self._store.put("websockets", dict(entry))

    def translate(self) -> None:
        for idx, entry in self._entries.items():
            self.update(idx, _.renew(entry["status"]))

    def remove(self, idx: int) -> None:
        self._entries.pop(idx, None)
        self._store.remove("websockets", str(idx))


class _Login:
    def __init__(self, ui: WebUI) -> None:
        self._ui = ui
        self._state: JsonType = {
            "status": "", "user_id": None, "can_logout": False, "url": None
        }
        self._access_token: asyncio.Future[str] | None = None
        self.update(_("gui", "login", "logged_out"), None)

    def _change(self, **changes: Any) -> None:
        self._state = {**self._state, **changes}
        self._ui.store.set("login", self._state)

    def translate(self) -> None:
        self._change(status=_.renew(self._state["status"]))

    def update(self, status: str, user_id: int | None) -> None:
        self._change(status=status, user_id=user_id, url=None)

    async def ask_access_token(self, page_url: URL) -> str:
        self._access_token = asyncio.get_running_loop().create_future()
        self._change(status=_("gui", "login", "required"), user_id=None, url=str(page_url))
        self._ui.grab_attention(sound=False)
        try:
            return await self._ui.twitch.coro_unless_closed(self._access_token)
        finally:
            self._access_token = None
            self._change(url=None)

    def submit(self, *, address: str) -> None:
        if self._access_token is None or self._access_token.done():
            raise CommandError("There's no login in progress")
        access_token = find_access_token(address) if isinstance(address, str) else None
        if access_token is None:
            raise CommandError(_("gui", "web", "invalid_login"))
        self._access_token.set_result(access_token)

    def set_can_logout(self, can_logout: bool) -> None:
        self._change(can_logout=can_logout)


class _Progress:
    def __init__(self, ui: WebUI) -> None:
        self._ui = ui

    def update_time(self) -> None:
        # the interface counts the seconds on its own
        self._ui.update_drop(silent=True)


def _add_logo(images: dict[str, str], channel: Channel | FollowedChannel) -> None:
    if channel.logo_url is not None:
        images[image_id(channel.logo_url)] = channel.logo_url


class _Channels:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._known: set[str] = set()
        self.images: dict[str, str] = {}
        self.clear()
        self.clear_watching()

    def display(self, channel: Channel, *, add: bool = False) -> None:
        if add:
            self._known.add(channel.iid)
        if channel.iid in self._known:
            _add_logo(self.images, channel)
            self._store.put("channels", channel_item(channel))

    def remove(self, channel: Channel) -> None:
        self._known.discard(channel.iid)
        self._store.remove("channels", channel.iid)

    def clear(self) -> None:
        self._known.clear()
        self.images.clear()
        self._store.clear("channels")
        self._store.set("selected", None)

    def set_watching(self, channel: Channel) -> None:
        self._store.set("watching", channel.iid)

    def clear_watching(self) -> None:
        self._store.set("watching", None)


class _Inventory:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._campaigns: list[DropsCampaign] = []
        self.images: dict[str, str] = {}
        store.set("stale", False)
        if (snapshot := load_snapshot(SNAPSHOT_PATH)) is not None:
            self.images.update(snapshot["images"])
            for item in snapshot["campaigns"]:
                store.put("campaigns", item)
            store.set("stale", True)

    async def add_campaign(self, campaign: DropsCampaign) -> None:
        self._campaigns.append(campaign)
        self.images.update(campaign_images(campaign))
        self._store.put("campaigns", campaign_item(campaign))
        # let the rest of the application run between the campaigns
        await asyncio.sleep(0)

    def update_drop(self, drop: TimedDrop) -> None:
        self._store.put("campaigns", campaign_item(drop.campaign))

    def refresh(self) -> None:
        for campaign in self._campaigns:
            self._store.put("campaigns", campaign_item(campaign))

    def clear(self) -> None:
        self._campaigns.clear()
        self.images.clear()
        self._store.clear("campaigns")
        self._store.set("stale", False)

    def save(self) -> None:
        if self._campaigns:
            json_save(SNAPSHOT_PATH, {
                "schema": SCHEMA_VERSION,
                "images": self.images,
                "campaigns": self._store.items("campaigns"),
            })


class _Followers:
    """Shows the state of the FollowerTracker."""

    def __init__(self, store: Store) -> None:
        self._store = store
        self.images: dict[str, str] = {}
        self.set_status("")

    def set_status(self, text: str) -> None:
        self._store.set("followers_status", text)

    def show_channel(self, channel: FollowedChannel) -> None:
        _add_logo(self.images, channel)
        self._store.put("followers", follower_item(channel))

    def remove_channel(self, login: str) -> None:
        self._store.remove("followers", login)


class _Tray(TrayIcon):
    def __init__(self, ui: WebUI) -> None:
        super().__init__(
            ui.twitch.settings, on_show=ui.show_window, on_quit=ui.twitch.request_close
        )
        self._store = ui.store
        self._store.set("icon", self._icon_state)

    def change_icon(self, state: str) -> None:
        super().change_icon(state)
        self._store.set("icon", state)


class WebUI:
    def __init__(self, twitch: Twitch) -> None:
        self.twitch = twitch
        self._tasks: set[asyncio.Task[Any]] = set()
        self._start_task: asyncio.Task[None] | None = None
        self._flush_scheduled = False
        self.store = Store(self._schedule_flush)
        self._games: set[str] = set()
        self._cache = ImageCache(twitch)
        self._autostart = Autostart(twitch.settings)
        self._server = WebServer(
            WEB_PATH,
            get_state=self.store.full,
            get_image=self._get_image,
            run_command=self.run_command,
            get_theme=self._get_theme,
        )
        self._window = WindowProcess(
            on_closed=twitch.request_close,
            on_crashed=self._on_window_crashed,
            on_failed=self._on_window_failed,
        )
        self._window_error: str | None = None
        self.status = _Status(self.store)
        self.websockets = _Websockets(self.store)
        self.login = _Login(self)
        self.progress = _Progress(self)
        self.channels = _Channels(self.store)
        self.inv = _Inventory(self.store)
        self.tray = _Tray(self)
        followers = _Followers(self.store)
        self._followers = FollowerTracker(twitch, followers)
        self._images = ChainMap(self.inv.images, self.channels.images, followers.images)
        self.store.set("title", WINDOW_TITLE)
        self.store.set("texts", _.translation)
        self.store.set("languages", list(_.languages))
        self.store.set("can_minimize", TrayIcon.SUPPORTED)
        # the autostart entry is shared, and starts the application without its own folder
        self.store.set("can_autostart", not HAS_OWN_DATA_DIR)
        self.store.set("games", [])
        self.store.set("notification_test", "")
        self.clear_drop()
        self._update_settings()
        self._handler = _LogHandler(self)
        logger.addHandler(self._handler)

    # background work

    def _create_task(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (exc := task.exception()) is not None:
            logger.error("Exception in the web interface", exc_info=exc)

    def _schedule_flush(self) -> None:
        if not self._flush_scheduled:
            self._flush_scheduled = True
            asyncio.get_running_loop().call_later(UPDATE_DELAY, self._flush)

    def _flush(self) -> None:
        self._flush_scheduled = False
        self._create_task(self._server.broadcast(self.store.take_updates()))

    async def _get_image(self, image_id: str) -> Path | None:
        url = self._images.get(image_id)
        if url is None:
            return None
        return await self._cache.get_path(URLType(url))

    # window

    async def _start(self) -> None:
        try:
            await self._server.start()
        except OSError:
            # nobody could see or stop the application without its interface
            self.twitch.request_close()
            raise
        self._followers.start()
        if self.twitch.settings.tray and self.tray.SUPPORTED:
            self.tray.show()
        else:
            await self._open_window()

    def _get_theme(self) -> str:
        return "dark" if self.twitch.settings.web_dark_mode else "light"

    async def _open_window(self) -> None:
        self.tray.hide()
        await self._window.open({
            "url": self._server.new_url(),
            "title": WINDOW_TITLE,
            "width": 1180,
            "height": 780,
            "background": BACKGROUNDS[self._get_theme()],
        })

    def _on_window_crashed(self) -> None:
        # the mining continues, and the icon opens a new window
        if self.tray.SUPPORTED:
            self.tray.show()
        else:
            self._on_window_failed("")

    def _on_window_failed(self, details: str) -> None:
        # nobody could see or stop the application without its window
        message = _("gui", "web", "window_failed").format(
            component=WINDOW_COMPONENTS.get(sys.platform, "WebKit")
        )
        # the rest is the traceback, which is in the log
        reason = details.rpartition("\n")[2]
        self._window_error = f"{message}\n\n{reason}".strip()
        self.twitch.request_close()

    def show_window(self) -> None:
        if self._window.is_open:
            self._window.focus()
        else:
            self._create_task(self._open_window())

    async def _minimize(self) -> None:
        self.tray.show()
        await self._window.close()

    # what the miner calls

    def start(self) -> None:
        # NOTE: this is called again after every restart of the miner
        if self._start_task is None:
            self._start_task = self._create_task(self._start())

    def stop(self) -> None:
        self._followers.stop()

    async def wait_until_dismissed(self) -> None:
        await self.twitch.close_requested.wait()
        await self._window.close()
        await self._server.stop()

    def close_window(self) -> None:
        self.tray.stop()
        logger.removeHandler(self._handler)
        if self._window_error is not None:
            # NOTE: this waits for the user, so everything else has to be stopped already
            show_error(WINDOW_TITLE, self._window_error)

    def print(self, message: str) -> None:
        self.store.log(message)

    def save(self, *, force: bool = False) -> None:
        self._cache.save(force=force)
        self.inv.save()

    def set_games(self, games: set[Game]) -> None:
        self._games.update(game.name for game in games)
        self.store.set("games", sorted(self._games))

    def update_drop(self, *, silent: bool = False) -> None:
        countdown = self.twitch.countdown
        drop = countdown.drop
        item = None
        if drop is not None:
            item = current_drop_item(drop, countdown.seconds, countdown.is_running)
        self.store.set("drop", item, silent=silent)

    def display_drop(self, drop: TimedDrop) -> None:
        self.update_drop()
        self.tray.update_title(drop)

    def clear_drop(self) -> None:
        self.update_drop()
        self.tray.update_title(None)

    def grab_attention(self, *, sound: bool = True) -> None:
        # before the start there's no window yet, and it's going to show up on its own
        if self._start_task is not None and self._start_task.done():
            self.show_window()

    # what the user does

    def run_command(self, name: str, args: JsonType) -> None:
        command = {
            "switch_channel": self._switch_channel,
            "reload": self._reload,
            "refresh_followers": self._refresh_followers,
            "set_setting": self._set_setting,
            "open_url": self._open_url,
            "test_notification": self._request_test_notification,
            "minimize": self._request_minimize,
            "login": self.login.submit,
            "logout": self._logout,
            "quit": self._quit,
        }.get(name)
        if command is None:
            raise CommandError(f"Unknown command: {name}")
        try:
            arguments = signature(command).bind(**args)
        except TypeError as exc:
            raise CommandError(f"Wrong arguments: {exc}") from exc
        command(*arguments.args, **arguments.kwargs)

    def _switch_channel(self, *, id: str | None) -> None:
        channel_id: int | None = None
        if id is not None:
            channel_id = next((key for key in self.twitch.channels if str(key) == id), None)
            if channel_id is None:
                raise CommandError("Unknown channel")
        self.twitch.select_channel(channel_id)
        self.store.set("selected", id)
        self.twitch.change_state(State.CHANNEL_SWITCH)

    def _reload(self) -> None:
        self.twitch.change_state(State.INVENTORY_FETCH)

    def _refresh_followers(self) -> None:
        self._followers.request_refresh()

    def _open_url(self, *, url: str) -> None:
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            raise CommandError("Only websites can be opened")
        webopen(url)

    def _request_test_notification(self) -> None:
        self._create_task(self._test_notification())

    async def _test_notification(self) -> None:
        self.store.set("notification_test", _("gui", "notifications", "sending"))
        text = _("gui", "notifications", "test_text")
        is_sent = await notify(self.twitch.settings, Event.TEST, text)
        result = "sent" if is_sent else "not_sent"
        self.store.set("notification_test", _("gui", "notifications", result))

    def _request_minimize(self) -> None:
        if not self.tray.SUPPORTED:
            raise CommandError("There's no tray on this system")
        self._create_task(self._minimize())

    def _logout(self) -> None:
        self._create_task(self.twitch.logout())

    def _quit(self) -> None:
        self.twitch.request_close()

    def _update_settings(self) -> None:
        self.store.set(
            "settings",
            settings_item(self.twitch.settings, autostart=self._autostart.is_enabled()),
        )

    def _set_setting(self, *, key: str, value: object) -> None:
        settings = self.twitch.settings
        if not isinstance(key, str):
            raise CommandError("Invalid setting")
        if key in BOOL_SETTINGS and isinstance(value, bool):
            setattr(settings, key, value)
            if key == "autostart_tray" and self._autostart.is_enabled():
                # the setting is a part of the command that's started
                self._autostart.set_enabled(True)
            elif key == "enable_badges_emotes":
                # this decides which of the campaigns can be mined
                self.inv.refresh()
        elif key == "autostart" and isinstance(value, bool):
            self._autostart.set_enabled(value)
        elif key == "language" and value in _.languages:
            self._set_language(str(value))
        elif key == "priority_mode" and value in (mode.name.lower() for mode in PriorityMode):
            settings.priority_mode = PriorityMode[str(value).upper()]
        elif key == "proxy" and isinstance(value, str):
            previous = settings.proxy
            raw_url = unmask_proxy(value.strip(), previous)
            if not settings.set_proxy(raw_url) and raw_url:
                settings.proxy = previous
                raise CommandError(_("gui", "web", "invalid_proxy"))
        elif key == "notifications":
            settings.notifications = self._parse_notifications(value)
        elif key in ("priority", "exclude") and is_game_list(value):
            # keep the order, but without duplicates
            games = list(dict.fromkeys(value))
            setattr(settings, key, games if key == "priority" else set(games))
        else:
            raise CommandError(f"Invalid setting: {key}")
        self._update_settings()

    def _set_language(self, language: str) -> None:
        _.set_language(language)
        self.twitch.settings.language = language
        self.store.set("texts", _.translation)
        # these are shown already, and don't have to change again anytime soon
        for section in ("status", "followers_status", "notification_test"):
            self.store.set(section, _.renew(self.store.get(section)))
        self.websockets.translate()
        self.login.translate()
        self.tray.update_menu()

    def _parse_notifications(self, value: object) -> NotificationSettings:
        try:
            config = parse_notifications(value)
        except InvalidWebhook as exc:
            raise CommandError(_("gui", "notifications", "invalid_webhook")) from exc
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        return unmask_notifications(config, self.twitch.settings.notifications)


def is_game_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(game, str) and game for game in value)
