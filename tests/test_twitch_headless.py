"""Twitch.__init__ picks the GUI implementation from the headless launch flag."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from gui import GUIManager, HeadlessGUIManager
from twitch import Twitch


@pytest.fixture
def settings():
    return MagicMock(name="settings", headless=True)


def test_headless_setting_selects_headless_gui(settings):
    client = Twitch(settings)
    assert isinstance(client.gui, HeadlessGUIManager)
    assert not isinstance(client.gui, GUIManager)
