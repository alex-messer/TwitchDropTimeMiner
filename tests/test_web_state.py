from __future__ import annotations

import json
from types import SimpleNamespace

from yarl import URL

from constants import PriorityMode
from notifications import default_notifications
from web_state import (
    LOG_LINES, Store, load_snapshot, mask_proxy, notifications_item, settings_item,
    unmask_notifications, unmask_proxy
)


def make_store() -> tuple[Store, list[int]]:
    calls: list[int] = []
    return Store(lambda: calls.append(1)), calls


def test_only_the_latest_update_of_an_item_is_sent():
    store, calls = make_store()
    store.put("channels", {"id": "1", "viewers": 1})
    store.put("channels", {"id": "2", "viewers": 5})
    store.put("channels", {"id": "1", "viewers": 2})
    assert calls
    assert [update["value"] for update in store.take_updates()] == [
        {"id": "2", "viewers": 5}, {"id": "1", "viewers": 2}
    ]
    assert store.take_updates() == []
    assert [item["id"] for item in store.full()["channels"]] == ["1", "2"]


def test_clear_drops_the_updates_before_it_and_keeps_those_after():
    store, _calls = make_store()
    store.put("campaigns", {"id": "old"})
    store.put("channels", {"id": "other"})
    store.clear("campaigns")
    store.put("campaigns", {"id": "new"})
    assert [(u["kind"], u["section"]) for u in store.take_updates()] == [
        ("put", "channels"), ("clear", "campaigns"), ("put", "campaigns")
    ]
    assert store.full()["campaigns"] == [{"id": "new"}]


def test_silent_changes_are_not_sent():
    store, calls = make_store()
    store.set("drop", 1, silent=True)
    assert not calls
    assert store.take_updates() == []
    assert store.full()["drop"] == 1


def test_removing_an_unknown_item_does_nothing():
    store, calls = make_store()
    store.remove("channels", "1")
    assert not calls


def test_log_is_limited():
    store, _calls = make_store()
    for number in range(LOG_LINES + 3):
        store.log(str(number))
    lines = store.full()["log"]
    assert len(lines) == LOG_LINES
    assert lines[0]["text"] == "3"
    assert lines[-1]["text"] == str(LOG_LINES + 2)


def test_proxy_password_never_leaves():
    settings = SimpleNamespace(
        language="English", web_dark_mode=True, auto_restart=False, autostart_tray=False, tray_notifications=True, autoclaim_points=True,
        extend_streaks=True, enable_badges_emotes=False, available_drops_check=False,
        priority_mode=PriorityMode.PRIORITY_ONLY, priority=["b", "a"], exclude={"d", "c"},
        proxy=URL("http://user:secret@localhost:8080"), cookies="other",
        notifications=default_notifications,
    )
    item = settings_item(settings, autostart=False)
    assert "secret" not in json.dumps(item)
    assert "other" not in json.dumps(item)
    assert item["priority"] == ["b", "a"]
    assert item["exclude"] == ["c", "d"]


def test_masked_password_is_only_restored_for_the_same_proxy():
    current = URL("http://user:secret@localhost:8080")
    assert unmask_proxy(mask_proxy(current), current) == str(current)
    # otherwise the password would be sent to a different host
    other = mask_proxy(current).replace("localhost", "example.com")
    assert unmask_proxy(other, current) == other


def test_unusable_snapshots_are_ignored(tmp_path):
    path = tmp_path / "state.json"
    assert load_snapshot(path) is None
    for content in ("", "[]", "{}", '{"schema": 0, "images": {}, "campaigns": []}'):
        path.write_text(content)
        assert load_snapshot(path) is None


def notifications(**changes):
    return {**default_notifications, **changes}


def test_notification_secrets_never_leave():
    config = notifications(
        webhook_url="https://discord.test/api/webhooks/1/secret", smtp_password="secret"
    )
    item = notifications_item(config)
    assert "secret" not in json.dumps(item)
    assert item["webhook_url"] == "https://discord.test/***"
    assert item["smtp_password"] == "***"
    # saving them as they were shown keeps them
    assert unmask_notifications(item, config) == config
    assert notifications_item(notifications()) == notifications()
    # a file that was edited by hand must not break the interface
    assert notifications_item(notifications(webhook_url="secret"))["webhook_url"] == "***"


def test_mail_password_is_only_restored_for_the_same_server():
    config = notifications(smtp_host="mail.test", smtp_password="secret")
    item = {**notifications_item(config), "smtp_host": "evil.test"}
    assert unmask_notifications(item, config)["smtp_password"] == ""
    # new ones replace the old ones
    item = notifications(webhook_url="https://new.test/1", smtp_password="new")
    assert unmask_notifications(item, config) == item
