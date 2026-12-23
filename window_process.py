"""Starts and stops the process that shows the window, see window.py."""
from __future__ import annotations

import sys
import json
import asyncio
import logging
import subprocess
from contextlib import suppress
from typing import TYPE_CHECKING

from window import EXIT_UNAVAILABLE, WINDOW_ARG
from constants import IS_PACKAGED, IS_APPIMAGE, SELF_PATH

if TYPE_CHECKING:
    from collections import abc

    from window import WindowConfig


logger = logging.getLogger("TwitchDrops")
CLOSE_TIMEOUT = 5  # seconds


def window_command() -> list[str]:
    if IS_PACKAGED and not IS_APPIMAGE:
        return [sys.executable, WINDOW_ARG]
    # NOTE: inside of an AppImage, this starts the already mounted Python and main.py
    main_path = sys.argv[0] if IS_APPIMAGE else str(SELF_PATH)
    return [sys.executable, main_path, WINDOW_ARG]


class WindowProcess:
    def __init__(
        self,
        *,
        on_closed: abc.Callable[[], None],
        on_crashed: abc.Callable[[], None],
        on_failed: abc.Callable[[str], None],
    ) -> None:
        """
        on_closed: The user has closed the window.
        on_crashed: The window has ended unexpectedly, and can be opened again.
        on_failed: The window can't be shown on this system, called with the details.
        """
        self._on_closed = on_closed
        self._on_crashed = on_crashed
        self._on_failed = on_failed
        self._process: asyncio.subprocess.Process | None = None
        self._watch_task: asyncio.Task[None] | None = None
        self._starting = False

    @property
    def is_open(self) -> bool:
        return self._process is not None

    async def open(self, config: WindowConfig) -> None:
        if self._starting or self.is_open:
            return
        self._starting = True
        try:
            process = await asyncio.create_subprocess_exec(
                *window_command(),
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        except OSError as exc:
            logger.error(f"The window can't be started: {exc}")
            self._on_failed(str(exc))
            return
        finally:
            self._starting = False
        self._process = process
        self._watch_task = asyncio.create_task(self._watch(process))
        self._write(json.dumps(config))

    def focus(self) -> None:
        self._write("focus")

    def _write(self, line: str) -> None:
        if self._process is not None and self._process.stdin is not None:
            with suppress(ConnectionError, RuntimeError):
                self._process.stdin.write(f"{line}\n".encode())

    async def _watch(self, process: asyncio.subprocess.Process) -> None:
        # NOTE: communicate() can't be used, because it closes stdin, which closes the window
        assert process.stderr is not None
        read_output = asyncio.create_task(process.stderr.read())
        await process.wait()
        output = b""
        with suppress(asyncio.TimeoutError):
            output = await asyncio.wait_for(read_output, 1)
        if self._process is not process:
            # closed on request
            return
        self._process = None
        if process.returncode == 0:
            self._on_closed()
            return
        details = output.decode(errors="replace").strip()[-2000:]
        logger.warning(f"The window ended with code {process.returncode}: {details}")
        if process.returncode == EXIT_UNAVAILABLE:
            self._on_failed(details)
        else:
            self._on_crashed()

    async def close(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        if process.stdin is not None:
            process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), CLOSE_TIMEOUT)
        except asyncio.TimeoutError:
            with suppress(ProcessLookupError):
                process.kill()
            await process.wait()
