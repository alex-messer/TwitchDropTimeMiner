"""Watching a channel for every campaign at once, against a made up Twitch."""
from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

from channel import Channel, Stream
from exceptions import WatchError
from inventory import DropsCampaign
from tools import parallel_watch
from tools.demo import campaign_data, game_data


class FakeTwitch:
    """
    Counts the minutes of the first `counted_channels` channels that are watched at once.

    Campaigns 0 and 8 have the same game. Everyone who streams it can be watched for campaign 0,
    but only the channels 800 to 807 for campaign 8.
    """
    def __init__(self, indices, counted_channels, *, broken=(), offline=()):
        self.settings = MagicMock(available_drops_check=False, exclude=set())
        self.gui = MagicMock(name="ui")
        self.now = 0.0
        self.indices = indices
        self.counted_channels = counted_channels
        self.broken, self.offline = broken, offline
        self.minutes: dict[str, float] = {}
        self.round: list[Channel] = []
        self.watched: set[int] = set()
        self.inventory: list[DropsCampaign] = []
        self._drops = {}

    async def fetch_inventory(self):
        data = [campaign_data(index) for index in self.indices]
        for campaign in data:
            for drop in campaign["timeBasedDrops"]:
                own = drop["self"]
                own["currentMinutesWatched"] = min(
                    own["currentMinutesWatched"] + int(self.minutes.get(campaign["id"], 0)),
                    drop["requiredMinutesWatched"],
                )
        self.inventory = [DropsCampaign(self, campaign, {}) for campaign in data]
        self._drops = {drop.id: drop for c in self.inventory for drop in c.drops}

    def _go_live(self, channel, game_index):
        channel._stream = Stream(
            channel, id=channel.id, game=game_data(game_index), viewers=1, title=""
        )

    async def bulk_check_online(self, channels):
        for channel in channels:
            if channel.id not in self.offline:
                self._go_live(channel, channel.id // 100)

    async def get_live_streams(self, game, *, drops_enabled):
        channel = Channel(self, id=90000 + game.id, login=f"live_{game.id}")
        self._go_live(channel, game.id - 1000)
        return [channel]

    async def send_watch(self, channel):
        self.watched.add(channel.id)
        if channel.id in self.broken:
            raise WatchError("no access")
        self.round.append(channel)
        return True

    async def sleep(self, seconds):
        for channel in self.round[:self.counted_channels]:
            for campaign in self.inventory:
                if campaign.can_earn(channel):
                    self.minutes[campaign.id] = self.minutes.get(campaign.id, 0) + seconds / 60
        self.round.clear()
        self.now += seconds


@pytest.fixture
def measure(monkeypatch, capsys):
    def runner(twitch, minutes=15):
        monkeypatch.setattr(Channel, "send_watch", lambda channel: twitch.send_watch(channel))
        monkeypatch.setattr(parallel_watch, "sleep", twitch.sleep)
        monkeypatch.setattr(parallel_watch, "monotonic", lambda: twitch.now)
        verdict = asyncio.run(parallel_watch.run(twitch, minutes))
        return verdict, capsys.readouterr().out
    return runner


def test_every_campaign_progresses_if_twitch_counts_every_channel(measure):
    twitch = FakeTwitch([0, 1, 2, 7], counted_channels=99)
    verdict, output = measure(twitch)
    assert verdict is parallel_watch.Verdict.PARALLEL
    assert len(twitch.watched) == 4
    assert "60 minutes counted in 15 minutes" in output


def test_limit_of_one_channel_is_recognized(measure):
    verdict, output = measure(FakeTwitch([0, 1, 2, 7], counted_channels=1))
    assert verdict is parallel_watch.Verdict.ONE_CHANNEL
    assert "15 minutes counted in 15 minutes" in output


def test_campaigns_of_one_game_share_a_channel(measure):
    twitch = FakeTwitch([0, 8], counted_channels=1)
    verdict, output = measure(twitch)
    # both have progressed by 15 minutes, which says nothing about watching several channels
    assert [int(twitch.minutes[f"campaign-{index}"]) for index in (0, 8)] == [15, 15]
    assert len(twitch.watched) == 1
    assert verdict is parallel_watch.Verdict.INCONCLUSIVE
    assert "15 minutes counted in 15 minutes" in output


@pytest.mark.parametrize("twitch", [
    # nothing was counted at all
    FakeTwitch([0, 1, 2], counted_channels=0),
    # only a single game is left with a working channel
    FakeTwitch([0, 1], counted_channels=99, broken=(100, 101, 102, 103)),
    # no campaigns: one is finished, one isn't linked
    FakeTwitch([3, 5], counted_channels=99),
])
def test_missing_evidence_is_no_verdict(measure, twitch):
    assert measure(twitch)[0] is parallel_watch.Verdict.INCONCLUSIVE


def test_finished_drops_are_no_evidence_for_a_limit(measure):
    # the only drop of campaign 0 needs 22 more minutes, so 30 of 60 minutes can't count
    twitch = FakeTwitch([0], counted_channels=99)
    asyncio.run(twitch.fetch_inventory())
    plan = {MagicMock(name="channel"): twitch.inventory}
    (result,) = parallel_watch.compare(plan, {channel: 60 for channel in plan}, {})
    assert result.possible == 22


def test_campaigns_that_progress_on_every_channel_are_no_evidence():
    twitch = FakeTwitch([0], counted_channels=99)
    asyncio.run(twitch.fetch_inventory())
    twitch.inventory[0].game.id = 509663
    assert parallel_watch.compare({"channel": twitch.inventory}, {"channel": 15}, {}) == []


def test_campaigns_without_a_live_channel_are_reported(measure):
    twitch = FakeTwitch([0, 1, 2], counted_channels=1, offline=(100, 101, 102, 103))
    verdict, output = measure(twitch)
    assert verdict is parallel_watch.Verdict.ONE_CHANNEL
    assert "No live channel: Rusted Harbor" in output


def test_excluded_games_are_left_out(measure):
    twitch = FakeTwitch([0, 1], counted_channels=99)
    twitch.settings.exclude = {"Rusted Harbor"}
    measure(twitch)
    assert not twitch.watched & {100, 101, 102, 103}
