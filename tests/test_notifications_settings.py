"""
settings.json round-trip of the nested `notifications` block (json_load/json_save + merge_json).
"""
from __future__ import annotations

import json

from utils import json_load, json_save
from settings import default_settings


def test_partial_hand_written_block_keeps_values_and_fills_defaults(tmp_path):
    path = tmp_path / "settings.json"
    # what a user would type by hand: plain JSON list, most keys missing
    path.write_text(json.dumps({
        "notifications": {"webhook_url": "https://hook.invalid", "webhook_events": ["claimed_drop"]}
    }))
    loaded = json_load(path, default_settings)
    cfg = loaded["notifications"]
    assert cfg["webhook_url"] == "https://hook.invalid"
    assert cfg["webhook_events"] == ["claimed_drop"]
    assert cfg["smtp_port"] == 587
    assert cfg["email_events"] == []
    assert loaded["priority_mode"] == default_settings["priority_mode"]

    # save and load again: identical
    json_save(path, loaded, sort=True)
    assert json_load(path, default_settings)["notifications"] == cfg


def test_old_settings_file_without_block_gets_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"dark_mode": True}))
    loaded = json_load(path, default_settings)
    assert loaded["notifications"] == default_settings["notifications"]
    assert loaded["notifications"]["webhook_url"] == ""


def test_wrong_types_fall_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"notifications": {"smtp_port": "587", "email_events": "fatal_error"}}))
    cfg = json_load(path, default_settings)["notifications"]
    assert cfg["smtp_port"] == 587
    assert cfg["email_events"] == []
