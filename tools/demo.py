"""
Runs the web interface with made up data, without a Twitch account and without any requests.

    python tools/demo.py [--campaigns N] [--language NAME] [--state NAME] [--window]

It prints the address to open. Nothing is read from or written to the real settings and cache.
"""
from __future__ import annotations

import io
import sys
import random
import asyncio
import argparse
import tempfile
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from typing import Any
from collections.abc import Iterable

ROOT = Path(__file__).resolve().parent.parent
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    # the paths of the application are based on this
    sys.argv[0] = str(ROOT / "main.py")

from PIL import Image, ImageDraw  # noqa: E402

import cache  # noqa: E402
import webui  # noqa: E402
import settings as settings_module  # noqa: E402
from utils import Game  # noqa: E402
from translate import _  # noqa: E402
from channel import Channel  # noqa: E402
from inventory import DropsCampaign  # noqa: E402
from constants import ClientType  # noqa: E402
from countdown import MinuteCountdown  # noqa: E402

GAMES = (
    "Nebula Frontier", "Rusted Harbor", "Clockwork Siege", "Tales of the Ninth Moon",
    "Deep Vein Miner", "Skyward Drift", "Ashen Kingdoms Online", "Pixel Outlaws",
)
REWARDS = (
    "Aurora Weapon Skin", "500 Gems", "Explorer's Backpack", "Season Pass Boost",
    "Golden Pickaxe", "Rare Loot Crate", "Winter Banner", "Founder's Emblem",
)
STATES = ("mining", "empty", "login", "stale")


def _iso(stamp: datetime) -> str:
    return stamp.strftime("%Y-%m-%dT%H:%M:%SZ")


def game_data(index: int) -> dict[str, Any]:
    number = index % len(GAMES)
    return {
        "id": str(1000 + number),
        "name": GAMES[number],
        "boxArtURL": f"https://demo.invalid/box/{number}-285x380.jpg",
    }


def campaign_data(index: int) -> dict[str, Any]:
    """Every fifth campaign is upcoming, expired, finished or not linked."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    kind = index % 8
    starts_at = now + timedelta(days=2) if kind == 4 else now - timedelta(days=5 + kind)
    ends_at = now - timedelta(days=1) if kind == 6 else now + timedelta(days=3 + kind, hours=7)
    drops = []
    for number in range(1 + index % 4):
        required = 60 * (number + 1)
        watched = {0: 38 if number == 0 else 0, 3: required}.get(kind, 0)
        drops.append({
            "id": f"drop-{index}-{number}",
            "name": f"Drop {number + 1}",
            "benefitEdges": [{"benefit": {
                "id": f"benefit-{index}-{number}",
                "name": REWARDS[(index + number) % len(REWARDS)],
                "distributionType": "DIRECT_ENTITLEMENT",
                "imageAssetURL": f"https://demo.invalid/reward/{(index + number) % 40}.png",
            }}],
            "startAt": _iso(starts_at),
            "endAt": _iso(ends_at),
            "self": {
                "dropInstanceID": None,
                "isClaimed": watched >= required,
                "currentMinutesWatched": watched,
            },
            "preconditionDrops": None,
            "requiredMinutesWatched": required,
        })
    names = [f"streamer_{index}_{number}" for number in range((index % 3) * 4)]
    return {
        "id": f"campaign-{index}",
        "name": f"{GAMES[index % len(GAMES)]} Season {index // len(GAMES) + 1}",
        "game": game_data(index),
        "self": {"isAccountConnected": kind != 5},
        "accountLinkURL": "https://www.twitch.tv/drops/campaigns",
        "startAt": _iso(starts_at),
        "endAt": _iso(ends_at),
        "status": "EXPIRED" if kind == 6 else "ACTIVE",
        "allow": {
            "isEnabled": True,
            "channels": [{"id": str(index * 100 + i), "name": n} for i, n in enumerate(names)],
        },
        "timeBasedDrops": drops,
    }


def draw_image(url: str) -> bytes:
    generator = random.Random(url)
    is_box = "/box/" in url
    size = (285, 380) if is_box else (160, 160)
    colors = [tuple(generator.randrange(30, 220) for _ in range(3)) for _ in range(3)]
    image = Image.new("RGB", size, colors[0])
    draw = ImageDraw.Draw(image)
    width, height = size
    draw.polygon([(0, height), (width, height // 3), (width, height)], fill=colors[1])
    radius = width // 4
    center = (width // 2, height // 2)
    draw.ellipse(
        [center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius],
        fill=colors[2],
    )
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


class DemoTwitch:
    """Offers what the interface uses from the real client."""

    def __init__(self, settings: settings_module.Settings) -> None:
        self.settings = settings
        self.channels: dict[int, Channel] = {}
        self.close_requested = asyncio.Event()
        self.points_stats: dict[int, Any] = {}
        self.states: list[Any] = []
        self.logged_out = False
        self._client_type = ClientType.WEB
        self.countdown = MinuteCountdown(lambda: self.gui.progress.update_time())
        self._selected_channel_id: int | None = None
        self.gui: webui.WebUI = webui.WebUI(self)  # type: ignore[arg-type]

    def make_channel(self, index: int, *, online: bool = True) -> Channel:
        channel = Channel(
            self,  # type: ignore[arg-type]
            id=5000 + index,
            login=f"channel_{index}",
            display_name=f"Streamer{index}",
            acl_based=index % 3 == 0,
        )
        channel.logo_url = f"https://demo.invalid/logo/{index}.png"
        if online:
            channel._stream = SimpleNamespace(  # type: ignore[assignment]
                viewers=max(12000 - index * 37, 3),
                game=Game(game_data(index // 5)),
                drops_enabled=index % 4 != 3,
                title="Drops are on! Come and say hello",
            )
        self.channels[channel.id] = channel
        return channel

    def make_campaign(self, index: int) -> DropsCampaign:
        return DropsCampaign(self, campaign_data(index), {})  # type: ignore[arg-type]

    async def fetch_image(self, url: str) -> bytes:
        return draw_image(str(url))

    async def get_followed_live_channels(self) -> list[Channel]:
        return [channel for channel in self.channels.values() if channel.online][:12]

    async def get_logo_urls(self, channel_ids: Iterable[int]) -> dict[int, str]:
        return {channel_id: self.channels[channel_id].logo_url for channel_id in channel_ids}

    async def get_points_context(self, login: str) -> tuple[int, None]:
        return random.Random(login).randrange(100, 90000), None

    def select_channel(self, channel_id: int | None) -> None:
        self._selected_channel_id = channel_id

    def change_state(self, state: Any) -> None:
        self.states.append(state)
        self.gui.print(f"Requested: {state.name}")
        if self._selected_channel_id in self.channels:
            self.gui.channels.set_watching(self.channels[self._selected_channel_id])

    async def coro_unless_closed(self, coro: Any) -> Any:
        return await coro

    def request_close(self) -> None:
        self.close_requested.set()

    async def logout(self) -> None:
        self.logged_out = True


def use_folder(folder: Path) -> None:
    cache.CACHE_PATH = folder / "cache"
    cache.CACHE_DB = folder / "cache" / "mapping.json"
    webui.SNAPSHOT_PATH = folder / "state.json"
    settings_module.SETTINGS_PATH = folder / "settings.json"


def make_settings(**args: Any) -> settings_module.Settings:
    defaults = {"tray": False, "headless": False, "logging_level": 0}
    parsed_args = SimpleNamespace(**{**defaults, **args})
    return settings_module.Settings(parsed_args)  # type: ignore[arg-type]


async def fill(twitch: DemoTwitch, state: str, campaigns: int, channels: int) -> None:
    ui = twitch.gui
    ui.print("The demo has started")
    if state == "login":
        ui.status.update(_("gui", "login", "required"))
        # this waits for the user, while the demo has to go on
        twitch.login = asyncio.create_task(
            ui.login.ask_access_token(webui.URL("https://www.twitch.tv/login"))
        )
        return
    ui.login.update(_("gui", "login", "logged_in"), 12345678)
    ui.login.set_can_logout(True)
    if state == "empty":
        ui.status.update(_("gui", "status", "idle"))
        ui.tray.change_icon("idle")
        return
    twitch.settings.priority = list(GAMES[:4])
    twitch.settings.exclude = {GAMES[7]}
    ui._update_settings()
    items = [twitch.make_campaign(index) for index in range(campaigns)]
    ui.set_games({item.game for item in items})
    for item in items:
        await ui.inv.add_campaign(item)
    for index in range(channels):
        twitch.make_channel(index, online=index % 6 != 5).display(add=True)
    for index in range(8):
        ui.websockets.update(index, status=_("gui", "websocket", "connected"), topics=50 - index)
    watched = next(iter(twitch.channels.values()))
    ui.channels.set_watching(watched)
    ui.status.update(_("status", "watching").format(channel=watched.name))
    ui.tray.change_icon("active")
    for number in range(1, 5):
        text = _("status", "claimed_points").format(points=50 * number, channel=watched.name)
        ui.print(text)
    drop = next(iter(items[0].drops))
    twitch.countdown.show(drop)
    ui.display_drop(drop)
    if state == "stale":
        ui.store.set("stale", True)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaigns", type=int, default=40)
    parser.add_argument("--channels", type=int, default=100)
    parser.add_argument("--language", default="English")
    parser.add_argument("--state", choices=STATES, default="mining")
    parser.add_argument("--window", action="store_true", help="open the real window")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        use_folder(Path(folder))
        settings = make_settings()
        settings.language = args.language
        _.set_language(args.language)
        twitch = DemoTwitch(settings)
        ui = twitch.gui
        if args.window:
            ui.start()
            assert ui._start_task is not None
            await ui._start_task
        else:
            await ui._server.start()
        await fill(twitch, args.state, args.campaigns, args.channels)
        if args.window:
            ui.run_command("refresh_followers", {})
        else:
            ui._followers.start()
            # every line on stdin asks for another address, since each works a single time only
            print(ui._server.new_url(), flush=True)
            loop = asyncio.get_running_loop()
            while await loop.run_in_executor(None, sys.stdin.readline):
                print(ui._server.new_url(), flush=True)
            twitch.request_close()
        await ui.wait_until_dismissed()
        ui.stop()
        ui.close_window()


if __name__ == "__main__":
    asyncio.run(main())
