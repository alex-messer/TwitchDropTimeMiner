"""Starting the application together with the system."""
from __future__ import annotations

import os
import sys
import shlex
import plistlib
from pathlib import Path
from contextlib import suppress
from textwrap import dedent
from typing import TYPE_CHECKING

from constants import SELF_PATH, IS_PACKAGED, LOGGING_LEVELS

if sys.platform == "win32":
    import winreg

if TYPE_CHECKING:
    from settings import Settings


class Autostart:
    NAME: str = "TwitchDropsMiner"
    REGISTRY_KEY: str = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _get_self_path(self) -> str:
        # NOTE: we need double quotes in case the path contains spaces
        return f'"{SELF_PATH.resolve()!s}"'

    @staticmethod
    def _get_python_path() -> Path:
        # NOTE: this isn't resolved, because it would lead out of a virtual environment
        python_path = Path(sys.executable)
        if sys.platform == "win32":
            # this one doesn't open a console window
            windowed_path = python_path.with_name("pythonw.exe")
            if windowed_path.exists():
                return windowed_path
        return python_path

    def _get_autostart_path(self) -> str:
        flags: list[str] = []
        # if applicable, include the current logging level as well
        for lvl_idx, lvl_value in LOGGING_LEVELS.items():
            if lvl_value == self._settings.logging_level:
                if lvl_idx > 0:
                    flags.append(f"-{'v' * lvl_idx}")
                break
        if self._settings.autostart_tray:
            flags.append("--tray")
        if not IS_PACKAGED:
            return f"\"{self._get_python_path()!s}\" {self._get_self_path()} {' '.join(flags)}"
        return f"{self._get_self_path()} {' '.join(flags)}"

    def _get_linux_autostart_filepath(self) -> Path:
        autostart_folder: Path = Path("~/.config/autostart").expanduser()
        if (config_home := os.environ.get("XDG_CONFIG_HOME")) is not None:
            config_autostart: Path = Path(config_home, "autostart").expanduser()
            if config_autostart.exists():
                autostart_folder = config_autostart
        return autostart_folder / f"{self.NAME}.desktop"

    def _get_mac_autostart_filepath(self) -> Path:
        return Path(
            Path.home(), f"Library/LaunchAgents/com.devilxd.{self.NAME.lower()}.plist"
        )

    def is_enabled(self) -> bool:
        if sys.platform == "win32":
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER, self.REGISTRY_KEY, access=winreg.KEY_QUERY_VALUE
                ) as key:
                    value, value_type = winreg.QueryValueEx(key, self.NAME)
            except FileNotFoundError:
                return False
            # TODO: Consider deleting the old value to avoid autostart errors
            return value_type == winreg.REG_SZ and self._get_self_path() in value
        elif sys.platform == "linux":
            autostart_file: Path = self._get_linux_autostart_filepath()
            if not autostart_file.exists():
                return False
            with autostart_file.open('r', encoding="utf8") as file:
                # TODO: Consider deleting the old file to avoid autostart errors
                return self._get_self_path() in file.read()
        elif sys.platform == "darwin":
            plist_file = self._get_mac_autostart_filepath()
            if not plist_file.exists():
                return False
            with plist_file.open('r', encoding="utf8") as file:
                return str(SELF_PATH.resolve()) in file.read()
        return False

    def set_enabled(self, enabled: bool) -> None:
        if sys.platform == "win32":
            # NOTE: the key doesn't exist until the first application uses it
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, self.REGISTRY_KEY, access=winreg.KEY_SET_VALUE
            ) as key:
                if enabled:
                    winreg.SetValueEx(
                        key, self.NAME, 0, winreg.REG_SZ, self._get_autostart_path()
                    )
                else:
                    with suppress(FileNotFoundError):
                        winreg.DeleteValue(key, self.NAME)
        elif sys.platform == "linux":
            autostart_file: Path = self._get_linux_autostart_filepath()
            if enabled:
                file_contents: str = dedent(
                    f"""
                    [Desktop Entry]
                    Type=Application
                    Name=Twitch Drops Miner
                    Description=Mine timed drops on Twitch
                    Exec=sh -c '{self._get_autostart_path()}'
                    """
                )
                autostart_file.parent.mkdir(parents=True, exist_ok=True)
                with autostart_file.open('w', encoding="utf8") as file:
                    file.write(file_contents)
            else:
                autostart_file.unlink(missing_ok=True)
        elif sys.platform == "darwin":
            plist_file = self._get_mac_autostart_filepath()

            if enabled:
                command_parts = shlex.split(self._get_autostart_path())
                plist_data = {
                    "Label": f"com.devilxd.{self.NAME.lower()}",
                    "ProgramArguments": command_parts,
                    "RunAtLoad": True,
                }
                plist_file.parent.mkdir(parents=True, exist_ok=True)
                with plist_file.open("wb") as file:
                    plistlib.dump(plist_data, file)
            else:
                plist_file.unlink(missing_ok=True)
