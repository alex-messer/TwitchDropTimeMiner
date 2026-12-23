"""Messages for the user, for everything that goes wrong without a window to show it in."""
from __future__ import annotations

import sys
import subprocess


def show_error(title: str, message: str) -> None:
    """
    Shows the message in a dialog of the system, and waits until the user closes it.
    """
    # NOTE: windowed builds have no console
    if sys.stderr is not None:
        print(f"{title}: {message}", file=sys.stderr)
    if sys.platform == "win32":
        import ctypes

        MB_ICONERROR = 0x10
        MB_SETFOREGROUND = 0x10000
        ctypes.windll.user32.MessageBoxW(None, message, title, MB_ICONERROR | MB_SETFOREGROUND)
    elif sys.platform == "darwin":
        script = (
            "on run argv\n"
            "display alert (item 1 of argv) message (item 2 of argv) as critical\n"
            "end run"
        )
        subprocess.run(["osascript", "-e", script, title, message], stdout=subprocess.DEVNULL)
    else:
        _show_gtk_error(title, message)


def _show_gtk_error(title: str, message: str) -> None:
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
    except (ImportError, ValueError):
        # without GTK, the message is only available on the console
        return
    if not Gtk.init_check()[0]:
        # no display
        return
    dialog = Gtk.MessageDialog(
        title=title,
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.OK,
        text=title,
        secondary_text=message,
    )
    dialog.run()
    dialog.destroy()
