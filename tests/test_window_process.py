from __future__ import annotations

import sys
import asyncio

import window_process
from window_process import WindowProcess

CONFIG = {
    "url": "http://127.0.0.1:1/", "title": "Test", "width": 1, "height": 1, "background": "#0e0e10"
}


def run(monkeypatch, script, scenario):
    """Uses a small script in place of the window."""
    monkeypatch.setattr(window_process, "window_command", lambda: [sys.executable, "-c", script])

    async def main():
        events: asyncio.Queue[str] = asyncio.Queue()
        window = WindowProcess(
            on_closed=lambda: events.put_nowait("closed"),
            on_crashed=lambda: events.put_nowait("crashed"),
            on_failed=lambda details: events.put_nowait(f"failed: {details}"),
        )
        await scenario(window, events)

    asyncio.run(asyncio.wait_for(main(), 20))


def test_closed_by_the_user(monkeypatch):
    async def scenario(window, events):
        await window.open(CONFIG)
        assert window.is_open
        assert await events.get() == "closed"
        assert not window.is_open

    run(monkeypatch, "input()", scenario)


def test_failure(monkeypatch):
    async def scenario(window, events):
        await window.open(CONFIG)
        assert await events.get() == "failed: No WebKit"
        assert not window.is_open

    script = "import sys; print('No WebKit', file=sys.stderr); sys.exit(3)"
    run(monkeypatch, script, scenario)


def test_crash(monkeypatch):
    async def scenario(window, events):
        await window.open(CONFIG)
        assert await events.get() == "crashed"
        assert not window.is_open

    run(monkeypatch, "raise SystemExit(1)", scenario)


def test_stays_open_until_it_is_closed(monkeypatch):
    async def scenario(window, events):
        await window.open(CONFIG)
        await window.open(CONFIG)
        await asyncio.sleep(0.5)
        assert window.is_open
        await window.close()
        assert not window.is_open
        # closing it on request isn't something the user did
        assert events.empty()

    run(monkeypatch, "import sys; sys.stdin.read()", scenario)


def test_focus_is_passed_on(monkeypatch):
    async def scenario(window, events):
        await window.open(CONFIG)
        window.focus()
        assert await events.get() == "closed"

    run(monkeypatch, "input(); assert input() == 'focus'", scenario)


def test_missing_program(monkeypatch):
    async def scenario(window, events):
        monkeypatch.setattr(window_process, "window_command", lambda: ["/missing/program"])
        await window.open(CONFIG)
        assert (await events.get()).startswith("failed: ")
        assert not window.is_open

    run(monkeypatch, "", scenario)
