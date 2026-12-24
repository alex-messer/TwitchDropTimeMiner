from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from autostart import Autostart
from constants import LOGGING_LEVELS


@pytest.mark.skipif(sys.platform != "linux", reason="uses the Linux autostart file")
def test_autostart_file_is_created_and_removed(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    settings = SimpleNamespace(logging_level=LOGGING_LEVELS[2], autostart_tray=True)
    autostart = Autostart(settings)
    assert not autostart.is_enabled()
    # the folder doesn't exist on a fresh system
    autostart.set_enabled(True)
    assert autostart.is_enabled()
    content = (tmp_path / ".config/autostart/TwitchDropsMiner.desktop").read_text()
    assert "-vv --tray" in content
    # the entry has to start a Python that exists
    shell, _, command = shlex.split(content.partition("Exec=")[2])
    python, main_path, *flags = shlex.split(command)
    assert shell == "sh"
    assert os.access(python, os.X_OK)
    assert Path(main_path).name == "main.py" and Path(main_path).is_file()
    assert flags == ["-vv", "--tray"]
    autostart.set_enabled(False)
    assert not autostart.is_enabled()


@pytest.mark.parametrize("files, expected", [
    (["python.exe", "pythonw.exe"], "pythonw.exe"),
    (["python.exe"], "python.exe"),
])
def test_windows_starts_without_a_console_if_possible(tmp_path, monkeypatch, files, expected):
    for name in files:
        tmp_path.joinpath(name).touch()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    settings = SimpleNamespace(logging_level=LOGGING_LEVELS[0], autostart_tray=False)
    command = Autostart(settings)._get_autostart_path()
    assert command.startswith(f'"{tmp_path / expected}" ')


@pytest.mark.skipif(sys.platform != "win32", reason="uses the Windows registry")
def test_windows_registry_entry_is_created_and_removed(monkeypatch):
    import winreg

    # keeps the entry of an installed miner out of this
    monkeypatch.setattr(Autostart, "NAME", "TwitchDropsMinerTest")
    settings = SimpleNamespace(logging_level=LOGGING_LEVELS[2], autostart_tray=True)
    autostart = Autostart(settings)
    try:
        # there's nothing to remove yet
        autostart.set_enabled(False)
        assert not autostart.is_enabled()
        autostart.set_enabled(True)
        assert autostart.is_enabled()
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            access=winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE,
        ) as key:
            command, value_type = winreg.QueryValueEx(key, Autostart.NAME)
            assert value_type == winreg.REG_SZ
            assert command.endswith('main.py" -vv --tray')
            # an application in another folder isn't this one
            winreg.SetValueEx(key, Autostart.NAME, 0, winreg.REG_SZ, r'"C:\other\main.py"')
            assert not autostart.is_enabled()
            autostart.set_enabled(False)
            with pytest.raises(FileNotFoundError):
                winreg.QueryValueEx(key, Autostart.NAME)
    finally:
        autostart.set_enabled(False)


@pytest.mark.skipif(sys.platform != "win32", reason="uses the Windows registry")
def test_windows_autostart_works_without_any_other_entries(monkeypatch):
    import winreg

    # a new user may not have the key yet
    monkeypatch.setattr(Autostart, "REGISTRY_KEY", r"Software\TwitchDropsMinerTest")
    settings = SimpleNamespace(logging_level=LOGGING_LEVELS[0], autostart_tray=False)
    autostart = Autostart(settings)
    assert not autostart.is_enabled()
    try:
        autostart.set_enabled(True)
        assert autostart.is_enabled()
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, Autostart.REGISTRY_KEY)
