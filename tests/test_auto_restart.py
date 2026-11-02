"""
Auto-restart supervisor in main.py (opt-in via settings.auto_restart).

Twitch.run is replaced by a coroutine that always crashes. With auto_restart enabled the
supervisor must relaunch the client until the crash-loop breaker (MAX_RESTARTS within
RESTART_WINDOW) trips, then exit with status 1. With auto_restart disabled it must not relaunch.
"""
from __future__ import annotations

import pytest

import twitch as twitch_module
from settings import Settings

from tests.test_main_headless import (  # noqa: F401  (fixtures and helper reused)
    _restore_logging,
    run_main,
    stub_twitch,
)

MAX_RESTARTS = 5  # keep in sync with main.py


@pytest.fixture
def crashing_run(monkeypatch):
    runs = {"count": 0}

    async def boom(self):
        runs["count"] += 1
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(twitch_module.Twitch, "run", boom)
    return runs


def test_auto_restart_disabled_runs_once(monkeypatch, stub_twitch, crashing_run):
    monkeypatch.setattr(Settings, "auto_restart", False, raising=False)
    exc = run_main(monkeypatch, "--headless")
    assert exc.code == 1
    assert crashing_run["count"] == 1


def test_auto_restart_stops_at_crash_loop_breaker(monkeypatch, stub_twitch, crashing_run):
    monkeypatch.setattr(Settings, "auto_restart", True, raising=False)
    exc = run_main(monkeypatch, "--headless")
    assert exc.code == 1
    # first run + MAX_RESTARTS restarts, then the breaker gives up
    assert crashing_run["count"] == MAX_RESTARTS + 1
