"""Starting several accounts, with a script in place of the application."""
from __future__ import annotations

import sys
import json
import time
import signal
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "multiple_accounts.py"
APP = """
import os, sys, json, time, signal
from pathlib import Path

def stop(*args):
    (folder / "stopped").touch()
    sys.exit(0)

folder = Path(os.environ["TDM_DATA_DIR"])
folder.mkdir(parents=True, exist_ok=True)
signal.signal(signal.SIGTERM, stop)
(folder / "started").write_text(json.dumps([os.environ["TDM_ACCOUNT"], sys.argv[1:]]))
if "--wait" in sys.argv:
    time.sleep(30)
if "--read" in sys.argv:
    (folder / "input").write_text(sys.stdin.read())
sys.exit(folder.name == "broken")
"""


@pytest.fixture
def command(tmp_path):
    def prepare(accounts, *args):
        config = tmp_path / "accounts.json"
        config.write_text(accounts if isinstance(accounts, str) else json.dumps(accounts))
        app = tmp_path / "app.py"
        app.write_text(APP)
        return [sys.executable, str(SCRIPT), str(config), "--app", str(app), "--", *args]
    return prepare


def account(name, folder=None):
    return {"name": name, "folder": folder or f"accounts/{name}"}


def test_every_account_gets_its_own_folder(command, tmp_path):
    result = subprocess.run(
        command([account("main"), account("alt")], "--headless"),
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    for name in ("main", "alt"):
        started = tmp_path / "accounts" / name / "started"
        assert json.loads(started.read_text()) == [name, ["--headless"]]


def test_no_account_gets_the_input_meant_for_another(command, tmp_path):
    result = subprocess.run(
        command([account("main"), account("alt")], "--read"),
        input="an address", capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    for name in ("main", "alt"):
        assert (tmp_path / "accounts" / name / "input").read_text() == ""


def test_failed_account_is_reported(command):
    result = subprocess.run(
        command([account("main"), account("broken")]), capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 1
    assert "broken" in result.stdout


@pytest.mark.skipif(sys.platform == "win32", reason="there are no signals")
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM])
def test_all_accounts_are_stopped_together(command, tmp_path, number):
    process = subprocess.Popen(command([account("main"), account("alt")], "--wait"))
    folders = [tmp_path / "accounts" / name for name in ("main", "alt")]
    deadline = time.monotonic() + 20
    while not all((folder / "started").exists() for folder in folders):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    process.send_signal(number)
    process.wait(timeout=10)
    assert all((folder / "stopped").exists() for folder in folders)


@pytest.mark.parametrize("accounts", [
    "{", "[]", "{}", [5], [{"name": "main"}], [{"name": "", "folder": "a"}],
    [{"name": "main", "folder": 5}],
    [account("main", "a"), account("main", "b")],
    [account("main", "a"), account("alt", "b/../a")],
])
def test_invalid_accounts_start_nothing(command, tmp_path, accounts):
    result = subprocess.run(command(accounts), capture_output=True, text=True, timeout=30)
    assert result.returncode not in (0, 1)
    assert "accounts.json" in result.stderr
    assert "Traceback" not in result.stderr
    assert not list(tmp_path.glob("**/started"))
