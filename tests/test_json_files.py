"""Storing the settings and other files of the user."""
from __future__ import annotations

import sys

import pytest

from utils import json_load, json_save


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such permissions")
@pytest.mark.parametrize("existing", ["settings.json", "settings.json.new", None])
def test_only_the_user_can_read_the_file(tmp_path, existing):
    # the settings contain passwords, and older versions let everyone read them
    path = tmp_path / "settings.json"
    if existing is not None:
        tmp_path.joinpath(existing).write_text("{}")
        tmp_path.joinpath(existing).chmod(0o644)
    json_save(path, {"smtp_password": "secret"})
    assert path.stat().st_mode & 0o777 == 0o600
    assert json_load(path, {}, merge=False) == {"smtp_password": "secret"}
    assert [file.name for file in tmp_path.iterdir()] == ["settings.json"]
