"""
Prototype: watches a channel for every available campaign at once, and measures what Twitch counts.

    python tools/parallel_watch.py [--minutes N]

It uses the login of the miner, which must not run at the same time. The cookies.jar file is
expected next to the packaged prototype, or in the folder of the source code. TDM_DATA_DIR selects
another folder.
See docs/parallel-campaigns.md.
"""
from __future__ import annotations

import sys
import asyncio
import logging
import argparse
import traceback
from enum import Enum
from time import monotonic
from asyncio import sleep
from pathlib import Path
from contextlib import suppress
from collections import Counter
from types import SimpleNamespace
from typing import NamedTuple, TYPE_CHECKING

ROOT = Path(__file__).resolve().parent.parent
IS_FROZEN = hasattr(sys, "_MEIPASS")
if __name__ == "__main__" and not IS_FROZEN:
    sys.path.insert(0, str(ROOT))
    # the paths of the application are based on this
    sys.argv[0] = str(ROOT / "main.py")

from twitch import Twitch  # noqa: E402
from settings import Settings  # noqa: E402
from exceptions import LoginException, WatchError  # noqa: E402
from utils import limit_time, lock_file  # noqa: E402
from headless import HeadlessGUIManager, attach_headless_stdout  # noqa: E402
from constants import (  # noqa: E402
    COOKIES_PATH, LOCK_PATH, OUTPUT_FORMATTER, WATCH_INTERVAL, WATCH_TIMEOUT
)

if TYPE_CHECKING:
    from collections import abc

    from utils import Game
    from channel import Channel
    from inventory import DropsCampaign

    Plan = dict[Channel, list[DropsCampaign]]

# With this many channels counted at a time, it can't be only one of them plus some inaccuracy
PARALLEL_FACTOR = 1.5


class Verdict(Enum):
    PARALLEL = "Twitch counts several channels at once."
    ONE_CHANNEL = "Twitch counts only one channel at a time."
    INCONCLUSIVE = "No verdict: this needs live channels and open drops of at least two games."


class GameResult(NamedTuple):
    game: Game
    possible: float  # minutes that would count, if Twitch counted every channel
    counted: int


def make_plan(campaigns: abc.Iterable[DropsCampaign], channels: abc.Iterable[Channel]) -> Plan:
    """
    Selects as few channels as possible, so that every campaign has one it progresses on.
    """
    earnable: Plan = {
        channel: [campaign for campaign in campaigns if campaign.can_earn(channel)]
        for channel in channels
        if channel.online and channel.drops_enabled
    }
    plan: Plan = {}
    missing = {campaign.id for campaign in campaigns}

    def gain(channel: Channel) -> int:
        return sum(campaign.id in missing for campaign in earnable[channel])

    while earnable and gain(best := max(earnable, key=gain)):
        plan[best] = earnable.pop(best)
        missing.difference_update(campaign.id for campaign in plan[best])
    return plan


async def find_channels(twitch: Twitch, campaigns: list[DropsCampaign]) -> set[Channel]:
    channels = {channel for campaign in campaigns for channel in campaign.allowed_channels}
    await twitch.bulk_check_online(channels)
    for game in {campaign.game for campaign in campaigns if not campaign.allowed_channels}:
        channels.update(await twitch.get_live_streams(game, drops_enabled=True))
    return channels


async def watch_once(channel: Channel) -> bool:
    try:
        return await limit_time(channel.send_watch(), WATCH_TIMEOUT)
    except (asyncio.TimeoutError, WatchError):
        return False


async def watch_all(channels: abc.Collection[Channel], minutes: float) -> dict[Channel, float]:
    """
    Watches all channels at once. Returns for how many minutes that worked for each of them.
    """
    interval = WATCH_INTERVAL.total_seconds()
    rounds = 0
    succeeded: Counter[Channel] = Counter()
    end = monotonic() + minutes * 60
    while (started := monotonic()) < end:
        results = await asyncio.gather(*map(watch_once, channels))
        rounds += 1
        succeeded.update(channel for channel, success in zip(channels, results) if success)
        now = monotonic()
        await sleep(max(min(started + interval, end) - now, 0))
    return {channel: minutes * succeeded[channel] / rounds for channel in channels}


def compare(
    plan: Plan, watched: dict[Channel, float], minutes_after: dict[str, int]
) -> list[GameResult]:
    """
    Compares by game, because a channel has only one: minutes of two games need two channels.
    """
    possible: Counter[Game] = Counter()
    counted: Counter[Game] = Counter()
    for channel, campaigns in plan.items():
        for campaign in campaigns:
            game = campaign.game
            if game.is_special():
                # progresses on the channels of every other game too
                continue
            for drop in campaign.drops:
                if drop.can_earn():
                    before = drop.real_current_minutes
                    # NOTE: the campaign may have ended in the meantime
                    gained = minutes_after.get(drop.id, before) - before
                    possible[game] = max(
                        possible[game], min(watched[channel], drop.required_minutes - before)
                    )
                    counted[game] = max(counted[game], gained)
    return [GameResult(game, possible[game], counted[game]) for game in possible]


def judge(results: list[GameResult], minutes: float) -> Verdict:
    limit = minutes * PARALLEL_FACTOR
    counted = sum(result.counted for result in results)
    if counted >= limit:
        return Verdict.PARALLEL
    if not counted or sum(result.possible for result in results) < limit:
        return Verdict.INCONCLUSIVE
    return Verdict.ONE_CHANNEL


def print_plan(plan: Plan, campaigns: list[DropsCampaign]) -> None:
    print(f"\n{len(campaigns)} open campaigns, {len(plan)} channels to watch:")
    for channel, covered in plan.items():
        names = ", ".join(f"{campaign.game} / {campaign.name}" for campaign in covered)
        print(f"  {channel.name}: {names}")
    planned = {campaign.id for covered in plan.values() for campaign in covered}
    for campaign in campaigns:
        if campaign.id not in planned:
            print(f"  No live channel: {campaign.game} / {campaign.name}")


async def run(twitch: Twitch, minutes: float) -> Verdict:
    await twitch.fetch_inventory()
    exclude = twitch.settings.exclude
    campaigns = [c for c in twitch.inventory if c.can_earn() and c.game.name not in exclude]
    plan = make_plan(campaigns, await find_channels(twitch, campaigns))
    print_plan(plan, campaigns)
    if not plan:
        return Verdict.INCONCLUSIVE
    print(f"\nWatching all of them for {minutes:g} minutes...", flush=True)
    watched = await watch_all(plan, minutes)
    # NOTE: this creates new campaigns, the ones of the plan keep the minutes from before
    await twitch.fetch_inventory()
    minutes_after = {drop.id: drop.real_current_minutes for drop in twitch._drops.values()}
    results = compare(plan, watched, minutes_after)
    print("\nCounted / possible minutes:")
    for result in results:
        print(f"  {result.game}: {result.counted} / {result.possible:.0f}")
    counted = sum(result.counted for result in results)
    print(f"{counted} minutes counted in {minutes:g} minutes")
    return judge(results, minutes)


async def main(minutes: float) -> int:
    attach_headless_stdout(logging.getLogger("TwitchDrops"), sys.stdout, OUTPUT_FORMATTER)
    args = SimpleNamespace(headless=True, dump=False, log=False, tray=False)
    twitch = Twitch(Settings(args), HeadlessGUIManager)
    try:
        verdict = await run(twitch, minutes)
    except LoginException as exc:
        print(f"{exc}\nExpected login: {COOKIES_PATH}")
        return 1
    finally:
        await twitch.shutdown()
    print(f"\n{verdict.value}")
    return 0


def start() -> int:
    parser = argparse.ArgumentParser(
        prog=Path(sys.executable if IS_FROZEN else __file__).name,
        description="Watches a channel for every campaign at once.",
    )
    parser.add_argument("--minutes", type=float, default=15, help="how long to watch")
    minutes = parser.parse_args().minutes
    if not minutes >= 5:
        parser.error("Twitch counts whole minutes, at least 5 of them are needed")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not COOKIES_PATH.exists():
        print(f"There's no login, this file is missing: {COOKIES_PATH}")
        return 1
    success, file = lock_file(LOCK_PATH)
    with file:
        if not success:
            print("The miner is running. Close it first, or both of them watch at once.")
            return 3
        try:
            return asyncio.run(main(minutes))
        except KeyboardInterrupt:
            return 130


if __name__ == "__main__":
    try:
        sys.exit(start())
    except Exception:
        # NOTE: has to be shown before the pause below
        traceback.print_exc()
        sys.exit(1)
    finally:
        if IS_FROZEN:
            # the console closes with the process, if it was started with a double click
            with suppress(EOFError, KeyboardInterrupt):
                input("\nPress Enter to close")
