"""The web interface together with the demo client, without the window and the tray."""
from __future__ import annotations

import sys
import json
import asyncio
import logging
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

import webui
from constants import CALL, State
from settings import default_settings
from translate import _
from web_server import CommandError
from tools.demo import DemoTwitch, fill, make_settings, use_folder


@pytest.fixture
def run(tmp_path, monkeypatch):
    use_folder(tmp_path)
    # the pages don't have to be built for these tests
    monkeypatch.setattr(webui, "WEB_PATH", tmp_path)
    monkeypatch.setattr(webui.Autostart, "is_enabled", lambda self: False)
    monkeypatch.setattr(webui.TrayIcon, "_start", lambda self: None)
    monkeypatch.setattr(webui, "webopen", MagicMock(name="webopen"))

    def runner(scenario, **args):
        async def main():
            twitch = DemoTwitch(make_settings(**args))
            twitch.gui._window = MagicMock(name="window", is_open=False)
            twitch.gui._window.open = AsyncMock()
            twitch.gui._window.close = AsyncMock()
            try:
                await scenario(twitch, twitch.gui)
            finally:
                twitch.countdown.stop()
                twitch.gui.stop()
                await twitch.gui._server.stop()
                twitch.gui.close_window()
                _.set_language("English")

        asyncio.run(asyncio.wait_for(main(), 20))

    return runner


def test_filled_state_is_plain_data(run):
    async def scenario(twitch, ui):
        await fill(twitch, "mining", 9, 12)
        state = json.loads(json.dumps(ui.store.full()))
        assert len(state["campaigns"]) == 9
        assert len(state["channels"]) == 12
        assert state["watching"] == "5000"
        assert state["drop"]["game"] == "Nebula Frontier"
        assert state["drop"]["counting"] is True
        assert "https://demo.invalid" not in json.dumps(state)

    run(scenario)


def test_debug_messages_stay_out_of_the_log(run):
    async def scenario(twitch, ui):
        logger = logging.getLogger("TwitchDrops")
        level = logger.level
        logger.setLevel(logging.DEBUG)
        try:
            logger.debug("Authorization: OAuth secret")
            logger.log(CALL, "visible")
        finally:
            logger.setLevel(level)
        text = json.dumps(ui.store.full()["log"])
        assert "secret" not in text
        assert "visible" in text

    run(scenario)


def test_last_campaigns_are_shown_until_there_are_new_ones(run):
    async def first(twitch, ui):
        await fill(twitch, "mining", 3, 1)
        ui.save()

    async def second(twitch, ui):
        state = ui.store.full()
        assert len(state["campaigns"]) == 3
        assert state["stale"] is True
        # images of the last run have to work as well
        assert await ui._get_image(state["campaigns"][0]["image"]) is not None
        ui.inv.clear()
        assert ui.store.full()["campaigns"] == []
        assert ui.store.full()["stale"] is False

    run(first)
    run(second)


def test_an_empty_inventory_does_not_replace_the_last_state(run, tmp_path):
    async def first(twitch, ui):
        await fill(twitch, "mining", 3, 1)
        ui.save()

    async def second(twitch, ui):
        ui.save()

    run(first)
    run(second)
    assert len(json.loads((tmp_path / "state.json").read_text())["campaigns"]) == 3


def test_unknown_image(run):
    async def scenario(twitch, ui):
        assert await ui._get_image("../settings.json") is None

    run(scenario)


def test_channel_logos(run):
    async def scenario(twitch, ui):
        await fill(twitch, "mining", 1, 3)
        await ui._followers.refresh()
        state = ui.store.full()
        for section in ("channels", "followers"):
            assert len(state[section]) > 0
            for item in state[section]:
                assert await ui._get_image(item["logo"]) is not None
        # reloading the campaigns doesn't affect the followed channels
        ui.inv.clear()
        ui.channels.clear()
        assert await ui._get_image(state["followers"][0]["logo"]) is not None

        channel = twitch.make_channel(50)
        channel.logo_url = None
        channel.display(add=True)
        assert ui.store.full()["channels"][0]["logo"] == ""

    run(scenario)


def test_switching_the_channel(run):
    async def scenario(twitch, ui):
        await fill(twitch, "mining", 1, 3)
        ui.run_command("switch_channel", {"id": "5002"})
        assert twitch._selected_channel_id == 5002
        assert twitch.states == [State.CHANNEL_SWITCH]
        assert ui.store.full()["selected"] == "5002"
        ui.run_command("switch_channel", {"id": None})
        assert twitch._selected_channel_id is None
        with pytest.raises(CommandError):
            ui.run_command("switch_channel", {"id": "1"})

    run(scenario)


@pytest.mark.parametrize("name, args", [
    ("unknown", {}),
    ("reload", {"extra": 1}),
    ("switch_channel", {}),
    ("open_url", {"url": "file:///etc/passwd"}),
    ("open_url", {"url": "javascript:alert(1)"}),
    ("open_url", {"url": 5}),
    ("open_url", {"url": "--help"}),
    ("switch_channel", {"id": 5}),
    ("set_setting", {"key": "tray", "value": True}),
    ("set_setting", {"key": "tray_notifications", "value": "yes"}),
    ("set_setting", {"key": "language", "value": "Klingon"}),
    ("set_setting", {"key": "language", "value": ["English"]}),
    ("set_setting", {"key": "priority_mode", "value": "random"}),
    ("set_setting", {"key": "priority", "value": "game"}),
    ("set_setting", {"key": "priority", "value": [1]}),
    ("set_setting", {"key": "proxy", "value": "nothing"}),
    ("set_setting", {"key": ["proxy"], "value": ""}),
    ("set_setting", {"key": "notifications", "value": {"webhook_url": ""}}),
])
def test_invalid_commands_change_nothing(run, name, args):
    async def scenario(twitch, ui):
        before = json.dumps(ui.store.full()["settings"])
        with pytest.raises(CommandError):
            ui.run_command(name, args)
        assert json.dumps(ui.store.full()["settings"]) == before
        assert not webui.webopen.called

    run(scenario)


def test_settings(run):
    async def scenario(twitch, ui):
        def change(key, value):
            ui.run_command("set_setting", {"key": key, "value": value})
            return ui.store.full()["settings"][key]

        assert change("priority", ["b", "a", "b"]) == ["b", "a"]
        assert change("exclude", ["b", "a"]) == ["a", "b"]
        assert change("autoclaim_points", False) is False
        assert ui.store.full()["settings"]["auto_restart"] is False
        assert change("auto_restart", True) is True
        assert change("priority_mode", "ending_soonest") == "ending_soonest"
        assert change("language", "Deutsch") == "Deutsch"
        assert change("proxy", "http://me:secret@localhost:1") == "http://me:***@localhost:1"
        # saving the field as it was shown keeps the password
        assert change("proxy", "http://me:***@localhost:1") == "http://me:***@localhost:1"
        assert twitch.settings.proxy.password == "secret"
        with pytest.raises(CommandError):
            change("proxy", "nothing")
        assert twitch.settings.proxy.password == "secret"
        assert change("proxy", "") == ""

    run(scenario)


def test_language_changes_right_away(run):
    async def scenario(twitch, ui):
        ui.status.update(_("status", "watching").format(channel="{someone}"))
        ui.websockets.update(0, _("gui", "websocket", "connected"), 3)
        ui.login.update(_("gui", "login", "logged_in"), 5)
        ui._followers._view.set_status(_("gui", "followers", "no_live"))
        ui.store.set("notification_test", _("gui", "notifications", "sent"))
        ui.tray.icon = MagicMock(name="icon")
        english = ui.store.full()
        ui.store.take_updates()

        ui.run_command("set_setting", {"key": "language", "value": "Deutsch"})
        german = ui.store.full()
        assert german["texts"]["gui"]["tabs"]["settings"] == "Einstellungen"
        assert german["status"] == _("status", "watching").format(channel="{someone}")
        assert german["status"] != english["status"]
        assert german["websockets"][0]["status"] == _("gui", "websocket", "connected")
        assert german["websockets"][0]["topics"] == 3
        assert german["login"]["status"] == _("gui", "login", "logged_in")
        assert german["login"]["user_id"] == 5
        assert german["followers_status"] == _("gui", "followers", "no_live")
        assert german["notification_test"] == _("gui", "notifications", "sent")
        # an open interface gets all of it without asking
        assert {update["section"] for update in ui.store.take_updates()} >= {
            "settings", "texts", "status", "websockets", "login", "followers_status",
        }
        assert ui.tray.icon.update_menu.called

        # what changes afterwards doesn't bring back the previous language
        ui.websockets.update(0, topics=4)
        ui.login.set_can_logout(True)
        assert ui.store.full()["websockets"][0]["status"] == german["websockets"][0]["status"]
        assert ui.store.full()["login"]["status"] == german["login"]["status"]

        ui.run_command("set_setting", {"key": "language", "value": "English"})
        for section in ("texts", "status", "followers_status", "notification_test"):
            assert ui.store.full()[section] == english[section]

    run(scenario)


def test_changing_the_language_keeps_other_messages(run):
    async def scenario(twitch, ui):
        ui.status.update("something from Twitch")
        ui.run_command("set_setting", {"key": "language", "value": "Deutsch"})
        assert ui.store.full()["status"] == "something from Twitch"

    run(scenario)


def test_missing_window_ends_the_application_with_a_message(run, monkeypatch):
    show_error = MagicMock(name="show_error")
    monkeypatch.setattr(webui, "show_error", show_error)
    monkeypatch.setitem(webui.WINDOW_COMPONENTS, sys.platform, "WebView2 Runtime")

    async def scenario(twitch, ui):
        ui._on_window_failed("Traceback\nthe reason")
        assert twitch.close_requested.is_set()
        # everything has to be stopped before the message waits for the user
        assert not show_error.called

    run(scenario)
    message = show_error.call_args.args[1]
    assert "WebView2 Runtime" in message
    assert message.endswith("the reason")
    assert "Traceback" not in message
    # the browser isn't a replacement for the window
    assert not webui.webopen.called


def test_crashed_window_keeps_mining(run, monkeypatch):
    async def scenario(twitch, ui):
        monkeypatch.setattr(ui.tray, "SUPPORTED", True, raising=False)
        ui.tray.show = MagicMock(name="show")
        ui._on_window_crashed()
        assert ui.tray.show.called
        assert not twitch.close_requested.is_set()

    run(scenario)


def test_start_opens_the_window_once(run):
    async def scenario(twitch, ui):
        ui.start()
        await ui._start_task
        # the miner starts its interface again after every restart
        ui.start()
        await ui._start_task
        assert ui._window.open.call_count == 1

    run(scenario)


def test_start_in_the_tray(run):
    async def scenario(twitch, ui):
        ui.start()
        await ui._start_task
        assert not ui._window.open.called

    run(scenario, tray=True)


def test_login_with_the_pasted_address(run):
    async def scenario(twitch, ui):
        await fill(twitch, "login", 0, 0)
        await asyncio.sleep(0)
        assert ui.store.full()["login"]["url"] == "https://www.twitch.tv/login"
        for address in ("", 5, "https://www.twitch.tv/", "https://evil.test/#access_token=abc"):
            with pytest.raises(CommandError):
                ui.run_command("login", {"address": address})
        address = "https://www.twitch.tv/#access_token=abc123&scope=&token_type=bearer"
        ui.run_command("login", {"address": address})
        assert await twitch.login == "abc123"
        assert ui.store.full()["login"]["url"] is None
        assert "abc123" not in json.dumps(ui.store.full())
        with pytest.raises(CommandError):
            ui.run_command("login", {"address": address})

    run(scenario)


def test_window_opens_in_the_color_of_the_theme(run):
    async def scenario(twitch, ui):
        await ui._open_window()
        assert ui._window.open.call_args.args[0]["background"] == webui.BACKGROUNDS["dark"]
        ui.run_command("set_setting", {"key": "web_dark_mode", "value": False})
        assert ui.store.full()["settings"]["web_dark_mode"] is False
        await ui._open_window()
        assert ui._window.open.call_args.args[0]["background"] == webui.BACKGROUNDS["light"]

    run(scenario)


def test_window_colors_match_the_page():
    tokens = Path(webui.__file__).with_name("frontend").joinpath("src", "tokens.css").read_text()
    for theme, color in webui.BACKGROUNDS.items():
        block = tokens.partition(f"[data-theme='{theme}']")[2].partition("}")[0]
        assert f"--color-background-body: {color};" in block


def test_notification_settings(run):
    async def scenario(twitch, ui):
        def change(**changes):
            value = {**ui.store.full()["settings"]["notifications"], **changes}
            ui.run_command("set_setting", {"key": "notifications", "value": value})
            return ui.store.full()["settings"]["notifications"]

        assert change(webhook_url="https://hook.test/secret")["webhook_url"] == (
            "https://hook.test/***"
        )
        assert change(webhook_events=["fatal_error"])["webhook_events"] == ["fatal_error"]
        assert twitch.settings.notifications["webhook_url"] == "https://hook.test/secret"
        with pytest.raises(CommandError, match="https://"):
            change(webhook_url="hook.test")
        assert twitch.settings.notifications["webhook_url"] == "https://hook.test/secret"
        assert "secret" not in json.dumps(ui.store.full())

    run(scenario)
    # the defaults are shared by everything that loads settings
    assert default_settings["notifications"]["webhook_url"] == ""


@pytest.mark.parametrize("sent, text", [(True, "sent"), (False, "not_sent")])
def test_test_notification_shows_its_result(run, monkeypatch, sent, text):
    async def scenario(twitch, ui):
        notify = AsyncMock(return_value=sent)
        monkeypatch.setattr(webui, "notify", notify)
        assert ui.store.full()["notification_test"] == ""
        ui.run_command("test_notification", {})
        await asyncio.sleep(0.01)
        assert notify.await_args.args[:2] == (twitch.settings, webui.Event.TEST)
        assert ui.store.full()["notification_test"] == webui._("gui", "notifications", text)

    run(scenario)


def test_autostart_is_not_offered_for_a_separate_data_folder(run, monkeypatch):
    # there's a single autostart entry, and it starts the application without this folder
    async def default(twitch, ui):
        assert ui.store.full()["can_autostart"] is True

    async def separate(twitch, ui):
        assert ui.store.full()["can_autostart"] is False

    run(default)
    monkeypatch.setattr(webui, "HAS_OWN_DATA_DIR", True)
    run(separate)
