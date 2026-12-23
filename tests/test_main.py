"""
In-process startup tests of main.py.

main.py runs its startup code under `if __name__ == "__main__"`, so it is executed with
runpy here. The miner's network entry points (Twitch.run/shutdown/save) are stubbed, so the
tests exercise argument parsing, headless logging setup, the wiring of both
interfaces and the exit paths without touching Twitch or opening a window.
"""
from __future__ import annotations

import sys
import logging
import runpy
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import cache
import dialogs
import constants
import settings as settings_module
import twitch as twitch_module
from webui import WebUI
from exceptions import CaptchaRequired
from headless import HeadlessGUIManager, status_logger

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "main.py"


@pytest.fixture(autouse=True)
def _restore_logging():
    """main.py mutates global logging state; put it back after each test."""
    names = ("TwitchDrops", "TwitchDrops.headless", "TwitchDrops.gql", "TwitchDrops.websocket")
    loggers = {name: logging.getLogger(name) for name in names}
    root = logging.getLogger()
    saved = {
        name: (lg.level, list(lg.handlers), lg.propagate) for name, lg in loggers.items()
    }
    saved_root = (root.level, list(root.handlers))
    yield
    for name, lg in loggers.items():
        level, handlers, propagate = saved[name]
        lg.setLevel(level)
        lg.handlers[:] = handlers
        lg.propagate = propagate
    root.setLevel(saved_root[0])
    root.handlers[:] = saved_root[1]


@pytest.fixture
def stub_twitch(monkeypatch):
    """Replace the network-facing parts of Twitch; record what main.py asked for."""
    calls = {"save": 0, "shutdown": 0, "gui_types": []}

    original_init = twitch_module.Twitch.__init__

    def init(self, settings, create_ui):
        original_init(self, settings, create_ui)
        calls["gui_types"].append(type(self.gui))

    async def run(self):
        calls["run"] = True

    async def shutdown(self):
        calls["shutdown"] += 1

    def save(self, *, force: bool = False):
        calls["save"] += 1

    monkeypatch.setattr(twitch_module.Twitch, "__init__", init)
    monkeypatch.setattr(twitch_module.Twitch, "run", run)
    monkeypatch.setattr(twitch_module.Twitch, "shutdown", shutdown)
    monkeypatch.setattr(twitch_module.Twitch, "save", save)
    return calls


def run_main(monkeypatch, *args: str) -> SystemExit:
    monkeypatch.setattr(sys, "argv", [str(MAIN), *args])
    with pytest.raises(SystemExit) as excinfo:
        runpy.run_path(str(MAIN), run_name="__main__")
    return excinfo.value


def test_headless_run_uses_headless_gui_and_exits_zero(monkeypatch, stub_twitch, caplog):
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        exc = run_main(monkeypatch, "--headless")
    assert exc.code == 0
    assert stub_twitch["gui_types"] == [HeadlessGUIManager]
    assert stub_twitch.get("run") is True
    assert stub_twitch["shutdown"] == 1
    assert stub_twitch["save"] == 1
    messages = [r.getMessage() for r in caplog.records]
    assert "Running in headless mode - no GUI window will be created" in messages
    assert messages[-1] == "Headless run shut down"


def test_headless_run_with_fatal_error_exits_one(monkeypatch, stub_twitch, caplog):
    async def boom(self):
        raise RuntimeError("boom")

    monkeypatch.setattr(twitch_module.Twitch, "run", boom)
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        exc = run_main(monkeypatch, "--headless")
    assert exc.code == 1
    messages = [r.getMessage() for r in caplog.records]
    assert any("Fatal error encountered" in m for m in messages)


def test_headless_run_with_captcha_exits_one(monkeypatch, stub_twitch, caplog):
    async def captcha(self):
        raise CaptchaRequired()

    monkeypatch.setattr(twitch_module.Twitch, "run", captcha)
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        exc = run_main(monkeypatch, "--headless")
    assert exc.code == 1


def test_headless_run_with_log_writes_file_handler(monkeypatch, stub_twitch):
    logger = logging.getLogger("TwitchDrops")
    before = list(logger.handlers)
    exc = run_main(monkeypatch, "--headless", "--log")
    assert exc.code == 0
    added = [h for h in logger.handlers if h not in before]
    assert any(isinstance(h, logging.FileHandler) for h in added)
    for handler in added:
        handler.close()
        logger.removeHandler(handler)


def test_headless_stdout_is_utf8_reconfigured(monkeypatch, stub_twitch):
    calls = []

    class FakeStdout:
        def reconfigure(self, **kwargs):
            calls.append(kwargs)

        def write(self, text):
            return len(text)

        def flush(self):
            pass

    monkeypatch.setattr(sys, "stdout", FakeStdout())
    exc = run_main(monkeypatch, "--headless")
    assert exc.code == 0
    assert calls == [{"encoding": "utf-8", "errors": "replace"}]


def test_headless_without_stdout_still_starts(monkeypatch, stub_twitch):
    monkeypatch.setattr(sys, "stdout", None)
    exc = run_main(monkeypatch, "--headless")
    assert exc.code == 0


def test_headless_abbreviated_flag_is_rejected(monkeypatch, stub_twitch, capsys):
    # allow_abbrev=False: "--headl" must not start a headless run
    exc = run_main(monkeypatch, "--headless", "--headl")
    assert exc.code == 2
    assert stub_twitch.get("run") is None
    assert "unrecognized arguments" in capsys.readouterr().err


def test_headless_settings_error_goes_to_stderr_not_messagebox(monkeypatch, stub_twitch, capsys):
    def broken_init(self, args):
        raise ValueError("broken settings.json")

    monkeypatch.setattr(settings_module.Settings, "__init__", broken_init)
    exc = run_main(monkeypatch, "--headless")
    assert exc.code == 4
    assert "error while loading the settings file" in capsys.readouterr().err
    assert stub_twitch.get("run") is None


def test_lock_file_error_is_not_hidden(monkeypatch, stub_twitch):
    import utils

    def denied(path):
        raise PermissionError("lock.file")

    monkeypatch.setattr(utils, "lock_file", denied)
    monkeypatch.setattr(sys, "argv", [str(MAIN), "--headless"])
    with pytest.raises(PermissionError):
        runpy.run_path(str(MAIN), run_name="__main__")
    assert stub_twitch.get("run") is None


# without --headless

@pytest.fixture
def show_error(monkeypatch):
    show_error = MagicMock(name="show_error")
    monkeypatch.setattr(dialogs, "show_error", show_error)
    return show_error


@pytest.fixture
def built(monkeypatch, tmp_path):
    # the pages don't have to be built for these tests
    (tmp_path / "index.html").touch()
    monkeypatch.setattr(constants, "WEB_PATH", tmp_path)
    monkeypatch.setattr(cache, "CACHE_PATH", tmp_path / "cache")
    monkeypatch.setattr(cache, "CACHE_DB", tmp_path / "cache" / "mapping.json")


@pytest.mark.parametrize("args", [(), ("--new-ui",), ("--new-ui", "--tray")])
def test_web_interface_is_the_default(monkeypatch, stub_twitch, built, args):
    async def dismissed(self):
        pass

    monkeypatch.setattr(WebUI, "wait_until_dismissed", dismissed)
    # --new-ui is still a part of older shortcuts and autostart entries
    assert run_main(monkeypatch, *args).code == 0
    assert stub_twitch["gui_types"] == [WebUI]


def test_wrong_arguments_are_shown(monkeypatch, stub_twitch, show_error):
    assert run_main(monkeypatch, "--unknown").code == 2
    assert "--unknown" in show_error.call_args.args[1]


def test_missing_pages_are_shown(monkeypatch, stub_twitch, show_error, tmp_path):
    monkeypatch.setattr(constants, "WEB_PATH", tmp_path)
    assert run_main(monkeypatch).code == 2
    assert "frontend/README.md" in show_error.call_args.args[1]


def test_broken_settings_are_shown(monkeypatch, stub_twitch, show_error, built):
    monkeypatch.setattr(
        settings_module.Settings, "__init__", MagicMock(side_effect=ValueError("broken"))
    )
    assert run_main(monkeypatch).code == 4
    assert "broken" in show_error.call_args.args[1]
