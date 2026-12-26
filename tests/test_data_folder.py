"""Keeping the files of every account in a folder of its own."""
from __future__ import annotations

import os
import sys
import json
import subprocess
from pathlib import Path

import pytest

import translate
from utils import lock_file
from translate import Translator

ROOT = Path(__file__).resolve().parent.parent
FILES = ("LOG", "DUMP", "LOCK", "CACHE", "COOKIES", "SETTINGS", "SNAPSHOT", "CLAIMED")
CODE = f"""
import sys, json
sys.argv[0] = "main.py"
import constants
paths = [str(getattr(constants, name + "_PATH")) for name in {FILES}]
paths.append(str(constants.CACHE_DB))
print(json.dumps([paths, constants.WINDOW_TITLE, constants.HAS_OWN_DATA_DIR]))
"""


def read_constants(**env):
    clean = {key: value for key, value in os.environ.items() if not key.startswith("TDM_")}
    output = subprocess.run(
        [sys.executable, "-c", CODE], cwd=ROOT, env={**clean, **env}, check=True,
        capture_output=True, text=True,
    ).stdout
    paths, title, has_own = json.loads(output)
    return [Path(path) for path in paths], title, has_own


def test_files_are_next_to_the_application_by_default():
    paths, title, has_own = read_constants()
    assert all(path.is_relative_to(ROOT) for path in paths)
    assert title.startswith("Twitch Drops Miner")
    assert has_own is False


def test_all_files_are_in_the_folder_of_the_account(tmp_path):
    folder = tmp_path / "alt"
    paths, title, has_own = read_constants(TDM_DATA_DIR=str(folder), TDM_ACCOUNT="alt")
    assert all(path.is_relative_to(folder) for path in paths)
    assert len(set(paths)) == len(paths)
    assert title.startswith("alt - ")
    assert has_own is True


def test_main_creates_the_folder(tmp_path):
    folder = tmp_path / "accounts" / "alt"
    code = (
        "import sys, runpy, twitch\n"
        "async def nothing(self): pass\n"
        "twitch.Twitch.run = nothing\n"
        "runpy.run_path('main.py', run_name='__main__')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", "import sys; sys.argv = ['main.py', '--headless']\n" + code],
        cwd=ROOT, env={**os.environ, "TDM_DATA_DIR": str(folder)},
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert {"lock.file", "settings.json"} <= {path.name for path in folder.iterdir()}


def test_folder_that_is_in_use_is_reported(tmp_path):
    success, file = lock_file(tmp_path / "lock.file")
    assert success
    with file:
        result = subprocess.run(
            [sys.executable, "main.py", "--headless"],
            cwd=ROOT, env={**os.environ, "TDM_DATA_DIR": str(tmp_path)},
            capture_output=True, text=True, timeout=60,
        )
    assert result.returncode == 3
    assert "already running" in result.stderr
    assert str(tmp_path) in result.stderr


@pytest.mark.parametrize("error", [PermissionError, FileNotFoundError])
def test_language_template_that_cannot_be_written(monkeypatch, error):
    # another account starts at the same time, or the folder is read-only
    def failing(*args, **kwargs):
        raise error()

    monkeypatch.setattr(translate, "json_save", failing)
    assert "Deutsch" in Translator().languages
