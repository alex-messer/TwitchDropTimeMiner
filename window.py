"""
The application window of the web interface.

This runs as a separate process, because pywebview needs the main thread, which is already used
by asyncio in the main process. It also means that closing the window frees all of its memory.

The main process passes the window configuration as a single line of JSON via stdin,
because other local users can read command line arguments. Stdin then stays open, and any other
line brings the window to the front. Once it ends, the main process either wants the window
closed, or doesn't exist anymore.
"""
from __future__ import annotations

import os
import sys
import json
import threading
from typing import TextIO, TypedDict

from constants import IS_APPIMAGE


# the internal argument that starts this process, handled in main.py
WINDOW_ARG = "--ui-window"
# the window can't be shown on this system
EXIT_UNAVAILABLE = 3


class WindowConfig(TypedDict):
    url: str
    title: str
    width: int
    height: int
    background: str


def _open_stdin() -> TextIO:
    if sys.stdin is not None:
        return sys.stdin
    # windowed Windows builds have no sys.stdin, even if a pipe was passed in
    return open(0, encoding="utf8", closefd=False)


def _get_bundle_path() -> str | None:
    if IS_APPIMAGE:
        return os.path.join(os.environ["APPDIR"], "usr")
    return getattr(sys, "_MEIPASS", None)


def _is_supported() -> bool:
    if sys.platform != "win32":
        return True
    # Without WebView2, pywebview falls back to Internet Explorer, which can't show the interface
    from webview.platforms import winforms
    return winforms.renderer == "edgechromium"


def run() -> int:
    stdin = _open_stdin()
    config: WindowConfig = json.loads(stdin.readline())
    if sys.platform == "linux" and (bundle_path := _get_bundle_path()) is not None:
        # the bundled WebKitGTK looks for its helper processes there,
        # see build.spec and appimage/AppImageBuilder.yml
        os.chdir(bundle_path)
    try:
        import webview
        from webview.errors import WebViewException

        if not _is_supported():
            return EXIT_UNAVAILABLE
        window = webview.create_window(
            config["title"],
            config["url"],
            width=config["width"],
            height=config["height"],
            min_size=(360, 480),
            background_color=config["background"],
            text_select=True,
        )
    except Exception as exc:
        # NOTE: besides missing modules, the system libraries raise all kinds of exceptions
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_UNAVAILABLE

    def follow_parent() -> None:
        for _line in stdin:
            # any further line asks for the user's attention
            window.restore()
            window.show()
        window.destroy()

    def on_started() -> None:
        threading.Thread(target=follow_parent, daemon=True).start()

    try:
        webview.start(on_started, gui="edgechromium" if sys.platform == "win32" else None)
    except WebViewException as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_UNAVAILABLE
    return 0
