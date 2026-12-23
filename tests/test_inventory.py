"""Claiming the drops, without any network access."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

import inventory
from inventory import DropsCampaign
from notifications import Event
from tools.demo import campaign_data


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
