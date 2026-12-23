from __future__ import annotations

import sys
import asyncio
from typing import TYPE_CHECKING

from PIL import Image as Image_module

from translate import _
from utils import resource_path
from exceptions import MinerException

if TYPE_CHECKING:
    import pystray
    from collections import abc

    from settings import Settings
    from inventory import TimedDrop


class TrayIcon:
    TITLE = "Twitch Drops Miner"
    # On macOS, the icon would have to run on the main thread, which is used by asyncio
    SUPPORTED = sys.platform != "darwin"

    def __init__(
        self,
        settings: Settings,
        *,
        on_show: abc.Callable[[], object],
        on_quit: abc.Callable[[], object],
    ) -> None:
        self._settings = settings
        self._on_show = on_show
        self._on_quit = on_quit
        self.icon: pystray.Icon | None = None  # type: ignore[unused-ignore]
        self._icon_images: dict[str, Image_module.Image] = {
            state: Image_module.open(resource_path(f"icons/{state}.ico"))
            for state in ("pickaxe", "active", "idle", "error", "maint")
        }
        self._icon_state: str = "pickaxe"
        self._title: str = self.TITLE

    def __del__(self) -> None:
        self.stop()
        for icon_image in self._icon_images.values():
            icon_image.close()

    def _shorten(self, text: str, by_len: int, min_len: int) -> str:
        if (text_len := len(text)) <= min_len + 3 or by_len <= 0:
            # cannot shorten
            return text
        return text[:-min(by_len + 3, text_len - min_len)] + "..."

    def get_title(self, drop: TimedDrop | None) -> str:
        if drop is None:
            return self.TITLE
        campaign = drop.campaign
        title_parts: list[str] = [
            f"{self.TITLE}\n",
            f"{campaign.game.name}\n",
            drop.rewards_text(),
            f" {drop.progress:.1%} ({campaign.claimed_drops}/{campaign.total_drops})"
        ]
        min_len: int = 30
        max_len: int = 127
        missing_len = len(''.join(title_parts)) - max_len
        if missing_len > 0:
            # try shortening the reward text
            title_parts[2] = self._shorten(title_parts[2], missing_len, min_len)
            missing_len = len(''.join(title_parts)) - max_len
        if missing_len > 0:
            # try shortening the game name
            title_parts[1] = self._shorten(title_parts[1], missing_len, min_len)
            missing_len = len(''.join(title_parts)) - max_len
        if missing_len > 0:
            raise MinerException(f"Title couldn't be shortened: {''.join(title_parts)}")
        return ''.join(title_parts)

    def show(self) -> None:
        if not self.SUPPORTED:
            return
        if self.icon is None:
            self._start()
        else:
            self.icon.visible = True

    def hide(self) -> None:
        if self.icon is not None:
            self.icon.visible = False

    def _start(self):
        # Imported here instead of at the module level, because on Linux importing pystray can
        # require a display, which isn't available when running with --headless on a server.
        import pystray

        loop = asyncio.get_running_loop()

        # we need this because tray icon lives in a separate thread
        def bridge(func):
            return lambda: loop.call_soon_threadsafe(func)

        menu = pystray.Menu(
            pystray.MenuItem(
                lambda item: _("gui", "tray", "show"), bridge(self._on_show), default=True
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda item: _("gui", "tray", "quit"), bridge(self._on_quit)),
        )
        self.icon = pystray.Icon(
            "twitch_miner", self._icon_images[self._icon_state], self._title, menu
        )
        loop.run_in_executor(None, self.icon.run)

    def stop(self):
        if self.icon is not None:
            self.icon.stop()
            self.icon = None

    def notify(
        self, message: str, title: str | None = None, duration: float = 10
    ) -> asyncio.Task[None] | None:
        # do nothing if the user disabled notifications
        if not self._settings.tray_notifications:
            return None
        if self.icon is not None:
            icon = self.icon  # nonlocal scope bind

            async def notifier():
                icon.notify(message, title)
                await asyncio.sleep(duration)
                icon.remove_notification()

            return asyncio.create_task(notifier())
        return None

    def update_title(self, drop: TimedDrop | None):
        self._title = self.get_title(drop)
        if self.icon is not None:
            self.icon.title = self._title

    def update_menu(self) -> None:
        if self.icon is not None:
            self.icon.update_menu()

    def change_icon(self, state: str):
        if state not in self._icon_images:
            raise ValueError("Invalid icon state")
        self._icon_state = state
        if self.icon is not None:
            self.icon.icon = self._icon_images[state]
