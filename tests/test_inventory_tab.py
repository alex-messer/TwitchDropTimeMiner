"""InventoryOverview, with the widgets mocked out so that no display is needed."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import gui


def make_campaign(name: str) -> MagicMock:
    now = datetime.now(timezone.utc)
    campaign = MagicMock(
        starts_at=now, ends_at=now + timedelta(days=1), allowed_channels=[], image_url=name, required_minutes=60
    )
    campaign.name = name
    benefit = SimpleNamespace(name="Reward", image_url=f"{name}-reward")
    campaign.drops = [
        MagicMock(id=f"{name}-drop", campaign=campaign, benefits=[benefit], is_claimed=True)
    ]
    return campaign


@pytest.fixture
def inventory(monkeypatch):
    for name in ("tk", "ttk", "IntVar", "MouseOverLabel", "LinkLabel"):
        monkeypatch.setattr(gui, name, MagicMock(name=name))
    # every label has to be a separate object
    gui.ttk.Label.side_effect = lambda *args, **kwargs: MagicMock(name="Label")
    manager = MagicMock(name="manager")
    manager.tabs.current_tab.return_value = 1
    return gui.InventoryOverview(manager, MagicMock(name="master"))


def test_campaigns_are_added_without_waiting_for_images(inventory):
    async def main():
        release = asyncio.Event()

        async def get(url, size):
            await release.wait()
            return f"image of {url}"

        inventory._cache.get = get
        inventory._load_image = MagicMock(wraps=inventory._load_image)
        campaigns = [make_campaign("first"), make_campaign("second")]
        for campaign in campaigns:
            await asyncio.wait_for(inventory.add_campaign(campaign), 1)
        assert list(inventory._campaigns) == campaigns
        assert len(inventory._image_tasks) == 4
        inventory._cache.save.assert_not_called()

        release.set()
        await asyncio.gather(*inventory._image_tasks)
        await asyncio.sleep(0)
        for call in inventory._load_image.call_args_list:
            label, url, _ = call.args
            label.config.assert_called_with(image=f"image of {url}")
        inventory._cache.save.assert_called_once()

    asyncio.run(main())


def test_clear_stops_loading_images(inventory):
    async def main():
        async def get(url, size):
            await asyncio.sleep(30)

        inventory._cache.get = get
        await inventory.add_campaign(make_campaign("first"))
        tasks = list(inventory._image_tasks)
        inventory.clear()
        await asyncio.wait(tasks, timeout=1)
        assert all(task.cancelled() for task in tasks)
        assert not inventory._campaigns

    asyncio.run(main())


def test_failed_image_does_not_affect_others(inventory, caplog):
    async def main():
        async def get(url, size):
            if url == "first":
                raise RuntimeError("nope")
            return "image"

        inventory._cache.get = get
        await inventory.add_campaign(make_campaign("first"))
        await asyncio.wait(list(inventory._image_tasks))
        await asyncio.sleep(0)

    asyncio.run(main())
    assert not inventory._image_tasks
    assert "Exception while loading an image" in caplog.text
    inventory._cache.save.assert_called_once()
