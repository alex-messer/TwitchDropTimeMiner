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
from unittest.mock import AsyncMock, MagicMock

import pytest

import headless
import twitch as twitch_module
from headless import status_logger, HeadlessGUIManager, attach_headless_stdout
from constants import OUTPUT_FORMATTER
from exceptions import ExitRequest
from notifications import Event
from twitch import Twitch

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
    form = headless._HeadlessLoginForm(MagicMock())
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        form.set_can_logout(True)
        form.update("Angemeldet", 123)
        form.update("Anmelden...", None)
    assert messages(caplog) == [
        "Login: Angemeldet (user_id=123)",
        "Login: Anmelden...",
    ]


# --- login in a terminal ------------------------------------------------------------

LOGIN_PAGE = "https://example.test/login"
LOGIN_ADDRESS = b"https://www.twitch.tv/#access_token=secret123&scope=&token_type=bearer"
needs_terminal = pytest.mark.skipif(sys.platform == "win32", reason="there's no termios")


class Terminal:
    """The terminal of a user, who types something as soon as the address is hidden."""

    def __init__(self, user: int, application: int) -> None:
        self._user = user
        self._application = application

    def has_echo(self) -> bool:
        import termios
        return bool(termios.tcgetattr(self._application)[3] & termios.ECHO)

    async def type(self, *lines: bytes) -> None:
        while self.has_echo():
            await asyncio.sleep(0)
        for line in lines:
            os.write(self._user, line)

    def output(self) -> bytes:
        os.set_blocking(self._user, False)
        try:
            return os.read(self._user, 4096)
        except BlockingIOError:
            return b""


@pytest.fixture
def terminal(monkeypatch):
    user, application = os.openpty()
    with open(application, encoding="utf8") as stdin:
        monkeypatch.setattr(sys, "stdin", stdin)
        yield Terminal(user, application)
    os.close(user)


def run_with_client(scenario):
    async def main():
        settings = MagicMock(
            name="settings", proxy=None, connection_quality=1, dump=False, auto_restart=False
        )
        client = Twitch(settings, HeadlessGUIManager)
        return await asyncio.wait_for(scenario(client), 5)
    return asyncio.run(main())


@needs_terminal
@pytest.mark.parametrize("lines", [
    (LOGIN_ADDRESS + b"\n",),
    (b"https://www.twitch.tv/?error=secret123\n", b"\n", LOGIN_ADDRESS + b"\n"),
    # not valid UTF-8
    (b"\xff\n", LOGIN_ADDRESS + b"\n"),
])
def test_terminal_login_asks_until_the_address_is_right(terminal, caplog, lines):
    async def scenario(client):
        typing = asyncio.create_task(terminal.type(*lines))
        token = await client.gui.login.ask_access_token(LOGIN_PAGE)
        await typing
        return token

    with caplog.at_level(logging.DEBUG):
        assert run_with_client(scenario) == "secret123"
    assert terminal.has_echo()
    assert LOGIN_PAGE in caplog.text
    assert caplog.text.count("This isn't the address") == len(lines) - 1
    assert "secret123" not in caplog.text
    assert b"secret123" not in terminal.output()


def test_login_without_a_terminal_waits_and_notifies_once(caplog, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    sent = []
    monkeypatch.setattr(headless, "notify_soon", lambda *args: sent.append(args))

    async def scenario(client):
        running = asyncio.create_task(client.run())
        client._auth_state.device_id = "device"
        await asyncio.sleep(0.1)
        assert not running.done()
        client.request_close()
        await running
        await client.shutdown()
        return client.settings

    monkeypatch.setattr(twitch_module, "COOKIES_PATH", MagicMock(exists=lambda: False))
    monkeypatch.setattr(twitch_module.aiohttp.CookieJar, "save", lambda *args: None)
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        settings = run_with_client(scenario)
    [(used_settings, event, message)] = sent
    assert used_settings is settings
    assert event is Event.FATAL_ERROR
    assert "cookies.jar" in message
    assert messages(caplog).count(message) == 1


@needs_terminal
def test_closing_the_miner_ends_the_terminal_login(terminal):
    async def scenario(client):
        login = asyncio.create_task(client.gui.login.ask_access_token(LOGIN_PAGE))
        await terminal.type()
        client.request_close()
        with pytest.raises(ExitRequest):
            await login

    run_with_client(scenario)
    assert terminal.has_echo()


@needs_terminal
def test_end_of_input_closes_the_miner(terminal):
    async def scenario(client):
        typing = asyncio.create_task(terminal.type(b"\x04"))
        with pytest.raises(ExitRequest):
            await client.gui.login.ask_access_token(LOGIN_PAGE)
        await typing

    run_with_client(scenario)
    assert terminal.has_echo()


@needs_terminal
def test_terminal_login_is_confirmed_once_it_is_stored(terminal, caplog, monkeypatch, tmp_path):
    cookies = tmp_path / "cookies.jar"
    monkeypatch.setattr(twitch_module, "COOKIES_PATH", cookies)
    stored_before = []

    class Watcher(logging.Handler):
        def emit(self, record):
            if "Login saved" in record.getMessage():
                stored_before.append("secret123" in cookies.read_text())
                assert cookies.stat().st_mode & 0o777 == 0o600

    async def scenario(client):
        auth = client._auth_state
        auth.device_id = "device"
        client.request = MagicMock()
        client.request.return_value.__aenter__ = AsyncMock(return_value=SimpleNamespace(
            status=200,
            json=AsyncMock(return_value={
                "client_id": client._client_type.CLIENT_ID, "user_id": "1"
            }),
        ))
        typing = asyncio.create_task(terminal.type(LOGIN_ADDRESS + b"\n"))
        await auth.validate()
        # every request validates the login again
        await auth.validate()
        await typing
        await client.shutdown()

    watcher = Watcher()
    status_logger.addHandler(watcher)
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        run_with_client(scenario)
    assert stored_before == [True]


def rejecting_client(client, *statuses):
    """Twitch answers the checks of the login with these statuses."""
    client._auth_state.device_id = "device"
    client.gui.login = MagicMock()
    client.gui.login.ask_access_token = AsyncMock(return_value="secret123")
    client.request = MagicMock()
    client.request.return_value.__aenter__ = AsyncMock(side_effect=[
        SimpleNamespace(status=status, json=AsyncMock(return_value={
            "client_id": client._client_type.CLIENT_ID, "user_id": "1"
        }))
        for status in statuses
    ])
    return client.gui.login.ask_access_token


def test_login_that_twitch_rejects_is_asked_for_again(monkeypatch, tmp_path):
    monkeypatch.setattr(twitch_module, "COOKIES_PATH", tmp_path / "cookies.jar")

    async def scenario(client):
        asked = rejecting_client(client, 200)
        await client._auth_state.validate()
        await client.shutdown()
        assert asked.await_count == 1
        # the stored login has expired, and so have the first two new ones
        client = Twitch(client.settings, HeadlessGUIManager)
        asked = rejecting_client(client, 401, 401, 401, 200)
        await client._auth_state.validate()
        await client.shutdown()
        return asked.await_count

    assert run_with_client(scenario) == 3
    assert "secret123" in (tmp_path / "cookies.jar").read_text()


def test_login_check_that_fails_otherwise_does_not_ask_again(monkeypatch, tmp_path):
    monkeypatch.setattr(twitch_module, "COOKIES_PATH", tmp_path / "cookies.jar")

    async def scenario(client):
        asked = rejecting_client(client, 403, 403, 403)
        with pytest.raises(RuntimeError):
            await client._auth_state.validate()
        await client.shutdown()
        return asked.await_count

    assert run_with_client(scenario) == 1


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


def test_tray_icon_logs_the_state_only(caplog):
    tray = headless._HeadlessTrayIcon()
    with caplog.at_level(logging.INFO, logger=status_logger.name):
        tray.change_icon("active")
        # the miner prints the same message
        tray.notify("Drop claimed", title="Twitch")
    assert messages(caplog) == ["State: active"]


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


# --- main.py startup wiring (real process; no network, no window) ---------------

def test_main_headless_rejects_abbreviated_flag_on_stderr():
    # allow_abbrev=False: "--headl" must not be accepted as "--headless", and in headless
    # mode argparse errors go to stderr instead of a message box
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
