"""
Tests for the --headless code path: HeadlessGUIManager and its helper classes in gui.py,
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

import gui
from gui import status_logger, HeadlessGUIManager, attach_headless_stdout
from exceptions import ExitRequest
from constants import OUTPUT_FORMATTER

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


def drop(remaining_minutes: int = 5):
    return SimpleNamespace(remaining_minutes=remaining_minutes)


def messages(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records]


# --- helper widgets ----------------------------------------------------------------

def test_widget_config_is_noop():
    assert gui._HeadlessWidget().config(state="disabled", text="x") is None


def test_status_update_logs_and_clear_is_noop(caplog):
    status = gui._HeadlessStatus()
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        status.update("Lade Inventar...")
        status.clear()
    assert messages(caplog) == ["Status: Lade Inventar..."]


def test_websocket_status_logs_status_only(caplog):
    ws = gui._HeadlessWebsocketStatus()
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        ws.update(3, status="Verbunden")
        ws.remove(3)
    assert messages(caplog) == ["Websocket[3]: Verbunden"]


def test_websocket_topic_only_update_is_debug_logged(caplog):
    ws = gui._HeadlessWebsocketStatus()
    with caplog.at_level(logging.DEBUG, logger="TwitchDrops"):
        ws.update(2, topics=40)
    assert messages(caplog) == ["Websocket[2]: 40 topics"]
    assert caplog.records[0].levelno == logging.DEBUG


def test_websocket_update_without_status_or_topics_logs_nothing(caplog):
    ws = gui._HeadlessWebsocketStatus()
    with caplog.at_level(logging.DEBUG, logger="TwitchDrops"):
        ws.update(1)
    assert caplog.records == []


def test_login_form_logs_device_code_and_status(caplog):
    form = gui._HeadlessLoginForm()
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        form.clear(login=True, password=True, token=True)
        form.update("Angemeldet", 123)
        form.update("Anmelden...", None)
        asyncio.run(form.ask_enter_code("https://example.test/device", "ABCD"))
    assert messages(caplog) == [
        "Login: Angemeldet (user_id=123)",
        "Login: Anmelden...",
        "Please authorize this device at https://example.test/device using code: ABCD",
    ]


def test_channel_list_logs_watching_and_has_no_selection(caplog):
    channels = gui._HeadlessChannelList()
    channel = SimpleNamespace(name="yopapsiii")
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        channels.clear()
        channels.clear_watching()
        channels.set_watching(channel)
        channels.display(channel)
        channels.display(channel, add=True)
        channels.remove(channel)
    assert messages(caplog) == ["Now watching: yopapsiii"]
    assert channels.get_selection() is None


def test_inventory_overview_is_noop():
    inv = gui._HeadlessInventoryOverview()
    inv.clear()
    inv.update_drop(MagicMock())
    asyncio.run(inv.add_campaign(MagicMock()))


def test_tray_icon_logs_state_and_notifications(caplog):
    tray = gui._HeadlessTrayIcon()
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        tray.change_icon("active")
        assert tray.notify("Drop claimed", title="Twitch") is None
        tray.notify("line one\nline two")
        tray.update_title(None)
    assert messages(caplog) == [
        "State: active",
        "Twitch: Drop claimed",
        "line one line two",
    ]


def test_help_tab_has_invalidate_button_stub():
    gui._HeadlessHelpTab()._invalidate_button.config(state="normal")


# --- progress (timer bookkeeping that drives the mining fallback) ------------------

def test_progress_display_none_resets_state():
    progress = gui._HeadlessProgress()
    progress.display(None)
    assert progress.minute_almost_done() is True
    assert progress._seconds == 0


def test_progress_display_without_countdown_sets_full_minute():
    progress = gui._HeadlessProgress()
    progress.display(drop(), countdown=False)
    assert progress._seconds == 60
    assert progress._timer_task is None


def test_progress_display_subone_sets_zero_seconds():
    progress = gui._HeadlessProgress()
    progress.display(drop(), countdown=False, subone=True)
    assert progress._seconds == 0


def test_progress_start_timer_without_remaining_minutes_sets_full_minute():
    progress = gui._HeadlessProgress()
    progress._drop = drop(remaining_minutes=0)
    progress.start_timer()
    assert progress._seconds == 60
    assert progress._timer_task is None


def test_progress_start_timer_with_no_drop_sets_full_minute():
    progress = gui._HeadlessProgress()
    progress.start_timer()
    assert progress._seconds == 60
    assert progress._timer_task is None


def test_progress_countdown_starts_and_stops_timer_task():
    async def scenario():
        progress = gui._HeadlessProgress()
        progress.display(drop(remaining_minutes=5))
        task = progress._timer_task
        assert task is not None and not task.done()
        await asyncio.sleep(0)  # let the timer task run its first tick (sets 60 seconds)
        assert progress._seconds == 60
        assert progress.minute_almost_done() is False
        progress.start_timer()  # starting again while running is a no-op
        assert progress._timer_task is task
        progress.stop_timer()
        await asyncio.sleep(0)
        assert task.cancelled()
        assert progress._timer_task is None
        assert progress.minute_almost_done() is True
        progress.stop_timer()  # stopping twice is harmless

    asyncio.run(scenario())


def test_progress_timer_loop_counts_down_to_zero(monkeypatch):
    calls = []

    async def fake_sleep(delay):
        calls.append(delay)

    monkeypatch.setattr(gui.asyncio, "sleep", fake_sleep)

    async def scenario():
        progress = gui._HeadlessProgress()
        progress._timer_task = MagicMock()
        await progress._timer_loop()
        assert progress._seconds == 0
        assert progress._timer_task is None

    asyncio.run(scenario())
    assert len(calls) == 60


def test_progress_minute_almost_done_threshold():
    async def scenario():
        progress = gui._HeadlessProgress()
        progress.display(drop(remaining_minutes=5))
        progress._seconds = progress.ALMOST_DONE_SECONDS
        assert progress.minute_almost_done() is True
        progress._seconds = progress.ALMOST_DONE_SECONDS + 1
        assert progress.minute_almost_done() is False
        progress.stop_timer()

    asyncio.run(scenario())


def test_progress_display_drop_via_manager(mgr):
    mgr.display_drop(drop(), countdown=False)
    assert mgr.progress._seconds == 60
    mgr.clear_drop()
    assert mgr.progress._drop is None and mgr.progress._seconds == 0


# --- HeadlessGUIManager surface -----------------------------------------------------

def test_manager_announces_headless_start(caplog):
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        HeadlessGUIManager(MagicMock())
    assert "Running in headless mode - no GUI window will be created" in messages(caplog)


def test_manager_print_logs_message(mgr, caplog):
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        mgr.print("hello")
    assert messages(caplog)[-1] == "hello"


def test_manager_close_requested_follows_close(mgr, twitch):
    assert mgr.close_requested is False
    mgr.close()
    assert mgr.close_requested is True
    twitch.close.assert_called_once()


def test_manager_close_window_logs_shutdown(mgr, caplog):
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        mgr.close_window()
    assert messages(caplog)[-1] == "Headless run shut down"


def test_manager_wait_until_closed_returns_immediately(mgr):
    asyncio.run(asyncio.wait_for(mgr.wait_until_closed(), timeout=1))


def test_manager_coro_unless_closed_returns_result(mgr):
    async def value():
        return 42

    assert asyncio.run(mgr.coro_unless_closed(value())) == 42


def test_manager_coro_unless_closed_raises_when_closed(mgr):
    async def never_finishes():
        await asyncio.sleep(3600)

    async def scenario():
        mgr.close()
        with pytest.raises(ExitRequest):
            await mgr.coro_unless_closed(never_finishes())

    asyncio.run(scenario())


def test_manager_noop_methods_do_not_raise(mgr):
    mgr.prevent_close()
    mgr.start()
    mgr.save()
    mgr.save(force=True)
    mgr.grab_attention()
    mgr.grab_attention(sound=False)
    mgr.set_games({MagicMock()})
    mgr.stop()


def test_manager_stop_cancels_progress_timer(mgr):
    async def scenario():
        mgr.display_drop(drop(remaining_minutes=5))
        task = mgr.progress._timer_task
        assert task is not None
        mgr.stop()
        await asyncio.sleep(0)
        assert task.cancelled()

    asyncio.run(scenario())


def test_manager_exposes_all_sub_objects(mgr):
    for name in ("status", "websockets", "login", "progress", "channels", "inv", "tray", "help"):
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
