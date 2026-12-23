"""
Tests for the --headless code path: HeadlessGUIManager and its helper classes in headless.py,
attach_headless_stdout(), and the headless startup wiring in main.py.
"""
from __future__ import annotations

import io
import os
import sys
import asyncio
import logging
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import headless
from headless import status_logger, HeadlessGUIManager, attach_headless_stdout
from constants import OUTPUT_FORMATTER
from exceptions import LoginException

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _reset_status_logger():
    """Keep the status logger's level and handlers from leaking between tests."""
    level = status_logger.level
    handlers = list(status_logger.handlers)
    yield
    status_logger.setLevel(level)
    status_logger.handlers[:] = handlers


@pytest.fixture
def twitch():
    return MagicMock(name="twitch")


@pytest.fixture
def mgr(twitch):
    return HeadlessGUIManager(twitch)


def messages(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records]


# --- helper widgets ----------------------------------------------------------------

def test_status_update_logs(caplog):
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        headless._HeadlessStatus().update("hello")
    assert messages(caplog) == ["Status: hello"]


def test_websocket_status_logs_status_only(caplog):
    ws = headless._HeadlessWebsocketStatus()
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        ws.update(3, status="Verbunden")
        ws.remove(3)
    assert messages(caplog) == ["Websocket[3]: Verbunden"]


def test_websocket_topic_only_update_is_debug_logged(caplog):
    ws = headless._HeadlessWebsocketStatus()
    with caplog.at_level(logging.DEBUG, logger="TwitchDrops"):
        ws.update(2, topics=40)
    assert messages(caplog) == ["Websocket[2]: 40 topics"]
    assert caplog.records[0].levelno == logging.DEBUG


def test_websocket_update_without_status_or_topics_logs_nothing(caplog):
    ws = headless._HeadlessWebsocketStatus()
    with caplog.at_level(logging.DEBUG, logger="TwitchDrops"):
        ws.update(1)
    assert caplog.records == []


def test_login_form_logs_the_status(caplog):
    form = headless._HeadlessLoginForm()
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        form.set_can_logout(True)
        form.update("Angemeldet", 123)
        form.update("Anmelden...", None)
    assert messages(caplog) == [
        "Login: Angemeldet (user_id=123)",
        "Login: Anmelden...",
    ]


def test_login_without_a_window_tells_what_to_do():
    form = headless._HeadlessLoginForm()
    with pytest.raises(LoginException, match="cookies.jar"):
        asyncio.run(form.ask_access_token("https://example.test/login"))


def test_channel_list_logs_watching_only(caplog):
    channels = headless._HeadlessChannelList()
    channel = SimpleNamespace(name="yopapsiii")
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        channels.clear()
        channels.clear_watching()
        channels.set_watching(channel)
        channels.display(channel)
        channels.display(channel, add=True)
        channels.remove(channel)
    assert messages(caplog) == ["Now watching: yopapsiii"]


def test_inventory_overview_is_noop():
    inv = headless._HeadlessInventoryOverview()
    inv.clear()
    inv.update_drop(MagicMock())
    asyncio.run(inv.add_campaign(MagicMock()))


def test_tray_icon_logs_state_and_notifications(caplog):
    tray = headless._HeadlessTrayIcon()
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        tray.change_icon("active")
        tray.notify("Drop claimed", title="Twitch")
        tray.notify("line one\nline two")
    assert messages(caplog) == [
        "State: active",
        "Twitch: Drop claimed",
        "line one line two",
    ]


# --- HeadlessGUIManager surface -----------------------------------------------------

def test_manager_announces_headless_start(caplog):
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        HeadlessGUIManager(MagicMock())
    assert "Running in headless mode - no GUI window will be created" in messages(caplog)


def test_manager_print_logs_message(mgr, caplog):
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        mgr.print("hello")
    assert messages(caplog)[-1] == "hello"


def test_manager_close_window_logs_shutdown(mgr, caplog):
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        mgr.close_window()
    assert messages(caplog)[-1] == "Headless run shut down"


def test_manager_wait_until_dismissed_returns_immediately(mgr):
    asyncio.run(asyncio.wait_for(mgr.wait_until_dismissed(), timeout=1))


def test_manager_noop_methods_do_not_raise(mgr):
    mgr.start()
    mgr.save()
    mgr.save(force=True)
    mgr.grab_attention()
    mgr.grab_attention(sound=False)
    mgr.set_games({MagicMock()})
    mgr.stop()


def test_manager_exposes_all_sub_objects(mgr):
    for name in ("status", "websockets", "login", "progress", "channels", "inv", "tray"):
        assert getattr(mgr, name) is not None


# --- attach_headless_stdout ---------------------------------------------------------

def test_attach_headless_stdout_adds_handler_and_sets_status_level():
    target = logging.getLogger("TwitchDrops.test_attach")
    before = list(target.handlers)
    stream = io.StringIO()
    try:
        attach_headless_stdout(target, stream, OUTPUT_FORMATTER)
        added = [h for h in target.handlers if h not in before]
        assert len(added) == 1
        assert added[0].stream is stream
        assert status_logger.level == logging.INFO
    finally:
        for handler in target.handlers[:]:
            if handler not in before:
                target.removeHandler(handler)


def test_attach_headless_stdout_without_stream_adds_nothing():
    target = logging.getLogger("TwitchDrops.test_attach_none")
    before = list(target.handlers)
    attach_headless_stdout(target, None, OUTPUT_FORMATTER)
    assert target.handlers == before
    assert status_logger.level == logging.INFO


def test_status_lines_reach_stdout_even_when_parent_level_is_warning():
    parent = logging.getLogger("TwitchDrops")
    old_level = parent.level
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(OUTPUT_FORMATTER)
    parent.addHandler(handler)
    parent.setLevel(logging.WARNING)
    status_logger.setLevel(logging.INFO)
    try:
        HeadlessGUIManager(MagicMock()).print("visible")
        assert "visible" in stream.getvalue()
        # ordinary INFO records on the parent are still filtered by its WARNING level
        logging.getLogger("TwitchDrops.other").info("hidden")
        assert "hidden" not in stream.getvalue()
    finally:
        parent.removeHandler(handler)
        parent.setLevel(old_level)


# --- main.py startup wiring (real process; no network, no Tk window) ---------------

def test_main_headless_rejects_abbreviated_flag_on_stderr():
    # allow_abbrev=False: "--headl" must not be accepted as "--headless", and in headless
    # mode argparse errors go to stderr instead of a Tk messagebox
    result = subprocess.run(
        [sys.executable, "main.py", "--headless", "--headl"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 2
    assert "unrecognized arguments" in result.stderr


def test_main_headless_version_exits_cleanly():
    result = subprocess.run(
        [sys.executable, "main.py", "--headless", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0
    # argparse's version action prints to stderr on this Python build
    assert (result.stdout + result.stderr).strip().startswith("v")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="X11/Wayland specific")
def test_main_headless_starts_without_a_display():
    # the xorg tray backend connects to the display as soon as pystray is imported
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env["PYSTRAY_BACKEND"] = "xorg"
    result = subprocess.run(
        [sys.executable, "main.py", "--headless", "--version"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
