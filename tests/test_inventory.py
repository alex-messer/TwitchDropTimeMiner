"""Claiming the drops, without any network access."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

import inventory
import twitch as twitch_module
from inventory import DropsCampaign
from notifications import Event
from tools.demo import campaign_data
from twitch import Twitch


@pytest.mark.parametrize("claimed", [True, False])
def test_claimed_drop_sends_a_notification(monkeypatch, claimed):
    notify_soon = MagicMock(name="notify_soon")
    monkeypatch.setattr(inventory, "notify_soon", notify_soon)

    async def scenario():
        twitch = MagicMock(name="twitch")
        twitch.gql_request = AsyncMock(return_value={"data": {"claimDropRewards": {
            "status": "ELIGIBLE_FOR_ALL" if claimed else "REJECTED"
        }}})
        campaign = DropsCampaign(twitch, campaign_data(0), {})
        drop = next(iter(campaign.drops))
        drop.claim_id = "claim"
        assert await drop.claim() is claimed
        return twitch, drop

    twitch, drop = asyncio.run(scenario())
    if not claimed:
        assert not notify_soon.called
        return
    settings, event, message = notify_soon.call_args.args
    assert settings is twitch.settings
    assert event is Event.CLAIMED_DROP
    assert "Nebula Frontier" in message and drop.rewards_text() in message


@pytest.mark.parametrize("restarted", [False, True])
def test_drop_listed_again_is_claimed_without_another_message(
    monkeypatch, caplog, tmp_path, restarted
):
    notify_soon = MagicMock(name="notify_soon")
    monkeypatch.setattr(inventory, "notify_soon", notify_soon)
    monkeypatch.setattr(twitch_module, "CLAIMED_PATH", tmp_path / "claimed.json", raising=False)
    ui = MagicMock(name="ui")

    async def scenario():
        twitch = Twitch(MagicMock(name="settings"), lambda twitch: ui)
        statuses = iter(("ELIGIBLE_FOR_ALL", "DROP_INSTANCE_ALREADY_CLAIMED"))
        request = AsyncMock(
            side_effect=lambda op: {"data": {"claimDropRewards": {"status": next(statuses)}}}
        )
        # every reload of the inventory creates the drops again
        for _ in range(2):
            if restarted:
                twitch = Twitch(MagicMock(name="settings"), lambda twitch: ui)
            twitch.gql_request = request
            campaign = DropsCampaign(twitch, campaign_data(0), {})
            drop = next(iter(campaign.drops))
            drop.claim_id = "claim"
            assert await drop.claim() is True
            assert drop.is_claimed
        return request

    assert asyncio.run(scenario()).await_count == 2
    notify_soon.assert_called_once()
    ui.tray.notify.assert_called_once()
    ui.print.assert_called_once()
    assert "DROP_INSTANCE_ALREADY_CLAIMED" in caplog.text


def test_claims_are_forgotten_once_twitch_stops_listing_them(monkeypatch, tmp_path):
    monkeypatch.setattr(twitch_module, "CLAIMED_PATH", tmp_path / "claimed.json", raising=False)

    async def scenario():
        return Twitch(MagicMock(name="settings"), lambda twitch: MagicMock(name="ui"))

    twitch = asyncio.run(scenario())
    assert twitch.remember_claim("old")
    twitch._drops = {"drop": MagicMock(claim_id="listed")}
    assert twitch.remember_claim("listed")
    assert twitch.remember_claim("new")
    assert asyncio.run(scenario()).claimed_ids == {"listed", "new"}


@pytest.mark.parametrize("content", ["", "[]", "{}", '{"ids": 5}'])
def test_unusable_list_of_claims_is_ignored(monkeypatch, tmp_path, content):
    path = tmp_path / "claimed.json"
    path.write_text(content)
    monkeypatch.setattr(twitch_module, "CLAIMED_PATH", path, raising=False)

    async def scenario():
        return Twitch(MagicMock(name="settings"), lambda twitch: MagicMock(name="ui"))

    assert asyncio.run(scenario()).claimed_ids == set()


def campaign_with_minutes(*minutes: int) -> DropsCampaign:
    """The drops of campaign 7 need 60, 120, 180 and 240 minutes."""
    campaign = DropsCampaign(MagicMock(name="twitch"), campaign_data(7), {})
    for drop, current in zip(campaign.drops, minutes, strict=True):
        drop.real_current_minutes = current
    return campaign


def test_unchanged_progress_restarts_the_countdown():
    campaign = campaign_with_minutes(10, 10, 10, 10)
    drop = next(iter(campaign.drops))
    drop.update_minutes(10)
    assert [d.real_current_minutes for d in campaign.drops] == [10, 10, 10, 10]
    campaign._twitch.display_drop.assert_called_once()


@pytest.mark.parametrize("new_minutes, expected", [
    (31, [31, 11, 1, 180]),
    (10, [10, 0, 0, 159]),
    (-5, [0, 0, 0, 149]),
    (99, [60, 40, 30, 209]),
])
def test_progress_stays_within_the_minutes_of_each_drop(new_minutes, expected):
    campaign = campaign_with_minutes(30, 10, 0, 179)
    next(iter(campaign.drops)).update_minutes(new_minutes)
    assert [d.real_current_minutes for d in campaign.drops] == expected
