from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from autostart import Autostart
from constants import LOGGING_LEVELS


@pytest.mark.skipif(sys.platform != "linux", reason="uses the Linux autostart file")
def test_autostart_file_is_created_and_removed(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    settings = SimpleNamespace(logging_level=LOGGING_LEVELS[2], autostart_tray=True, new_ui=True)
    autostart = Autostart(settings)
    assert not autostart.is_enabled()
    # the folder doesn't exist on a fresh system
    autostart.set_enabled(True)
    assert autostart.is_enabled()
    content = (tmp_path / ".config/autostart/TwitchDropsMiner.desktop").read_text()
    assert "-vv --new-ui --tray" in content
    autostart.set_enabled(False)
    assert not autostart.is_enabled()
