from __future__ import annotations

# import an additional thing for proper PyInstaller freeze support
from multiprocessing import freeze_support


if __name__ == "__main__":
    freeze_support()
    import io
    import os
    import sys
    import signal
    import asyncio
    import logging
    import argparse
    import warnings
    import traceback
    import tkinter as tk
    from tkinter import messagebox
    from datetime import datetime, timedelta
    from typing import NoReturn, TYPE_CHECKING

    try:
        import truststore
        truststore.inject_into_ssl()
    except ImportError:
        pass

    from translate import _
    from twitch import Twitch
    from settings import Settings
    from version import __version__
    from exceptions import CaptchaRequired
    from notifications import notify, EVENT_FATAL_ERROR
    from gui import attach_headless_stdout
    from utils import lock_file, resource_path, set_root_icon
    from constants import (
        LOGGING_LEVELS, SELF_PATH, FILE_FORMATTER, OUTPUT_FORMATTER, LOG_PATH, LOCK_PATH
    )

    if TYPE_CHECKING:
        from _typeshed import SupportsWrite

    warnings.simplefilter("default", ResourceWarning)

    # import tracemalloc
    # tracemalloc.start(3)

    if sys.version_info < (3, 10):
        raise RuntimeError("Python 3.10 or higher is required")

    # Suppress X11 Input Method registration on Linux to prevent 
    # XWayland/Mutter lockups during heavy Tkinter layout updates.
    if sys.platform.startswith("linux") and "XMODIFIERS" not in os.environ:
        os.environ["XMODIFIERS"] = "@im=none"

    # --headless can't be read via args.headless yet (parsing happens below, and the
    # dummy Tk root used for the argparse error messagebox has to exist - or not - before
    # that). A plain sys.argv scan is enough for this one early decision.
    HEADLESS = "--headless" in sys.argv[1:]

    class Parser(argparse.ArgumentParser):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            self._message: io.StringIO = io.StringIO()

        def _print_message(self, message: str, file: SupportsWrite[str] | None = None) -> None:
            self._message.write(message)
            # print(message, file=self._message)

        def exit(self, status: int = 0, message: str | None = None) -> NoReturn:
            try:
                super().exit(status, message)  # sys.exit(2)
            finally:
                if HEADLESS:
                    sys.stderr.write(self._message.getvalue())
                else:
                    messagebox.showerror("Argument Parser Error", self._message.getvalue())

    class ParsedArgs(argparse.Namespace):
        _verbose: int
        _debug_ws: bool
        _debug_gql: bool
        log: bool
        tray: bool
        dump: bool
        headless: bool

        # TODO: replace int with union of literal values once typeshed updates
        @property
        def logging_level(self) -> int:
            return LOGGING_LEVELS[min(self._verbose, 4)]

        @property
        def debug_ws(self) -> int:
            """
            If the debug flag is True, return DEBUG.
            If the main logging level is DEBUG, return INFO to avoid seeing raw messages.
            Otherwise, return NOTSET to inherit the global logging level.
            """
            if self._debug_ws:
                return logging.DEBUG
            elif self._verbose >= 4:
                return logging.INFO
            return logging.NOTSET

        @property
        def debug_gql(self) -> int:
            if self._debug_gql:
                return logging.DEBUG
            elif self._verbose >= 4:
                return logging.INFO
            return logging.NOTSET

    # handle input parameters
    # NOTE: parser output is shown via message box (skipped entirely in --headless)
    # we also need a dummy invisible window for the parser
    if not HEADLESS:
        root = tk.Tk()
        root.overrideredirect(True)
        root.withdraw()
        set_root_icon(root, resource_path("icons/pickaxe.ico"))
        root.update()
    # allow_abbrev=False: otherwise argparse accepts e.g. "--headl" as "--headless" while the
    # HEADLESS sys.argv pre-scan above only matches the exact spelling, leaving the Tk root
    # creation path active on a headless run
    parser = Parser(
        SELF_PATH.name,
        description="A program that allows you to mine timed drops on Twitch.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"v{__version__}")
    parser.add_argument("-v", dest="_verbose", action="count", default=0)
    parser.add_argument("--tray", action="store_true")
    parser.add_argument("--log", action="store_true")
    parser.add_argument("--dump", action="store_true")
    parser.add_argument("--headless", action="store_true")
    # undocumented debug args
    parser.add_argument(
        "--debug-ws", dest="_debug_ws", action="store_true", help=argparse.SUPPRESS
    )
    parser.add_argument(
        "--debug-gql", dest="_debug_gql", action="store_true", help=argparse.SUPPRESS
    )
    args = parser.parse_args(namespace=ParsedArgs())
    # load settings
    try:
        settings = Settings(args)
    except Exception:
        if HEADLESS:
            sys.stderr.write(
                f"There was an error while loading the settings file:\n\n{traceback.format_exc()}"
            )
        else:
            messagebox.showerror(
                "Settings error",
                f"There was an error while loading the settings file:\n\n{traceback.format_exc()}"
            )
        sys.exit(4)
    # dummy window isn't needed anymore
    if not HEADLESS:
        root.destroy()
        del root
    # get rid of unneeded objects
    del parser

    # Auto-restart supervisor (opt-in via settings.auto_restart, default off).
    # A crash loop (more than MAX_RESTARTS restarts within RESTART_WINDOW) stops restarting.
    MAX_RESTARTS = 5
    RESTART_WINDOW = timedelta(minutes=10)

    # one-time setup, shared by every client run started by the supervisor loop below
    def configure_logging() -> None:
        # set language
        try:
            _.set_language(settings.language)
        except ValueError:
            # this language doesn't exist - stick to English
            pass

        # handle logging stuff
        if settings.logging_level > logging.DEBUG:
            # redirect the root logger into a NullHandler, effectively ignoring all logging calls
            # that aren't ours. This always runs, unless the main logging level is DEBUG or lower.
            logging.getLogger().addHandler(logging.NullHandler())
        logger = logging.getLogger("TwitchDrops")
        logger.setLevel(settings.logging_level)
        if settings.log:
            handler = logging.FileHandler(LOG_PATH)
            handler.setFormatter(FILE_FORMATTER)
            logger.addHandler(handler)
        if settings.headless:
            # normally console output goes through GUIManager's Tk widget (Unicode-safe) -
            # headless writes straight to the OS stdout stream instead, which on Windows
            # defaults to cp1252 and mangles non-ASCII text (translated strings, game
            # names, etc.); force UTF-8 so headless output is actually legible
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            except AttributeError:
                pass
            # GUIManager.print() shows status unconditionally in its console tab, bypassing
            # the logger entirely; headless status goes through gui.status_logger instead,
            # so -v verbosity doesn't hide it on stdout
            attach_headless_stdout(logger, sys.stdout, OUTPUT_FORMATTER)
        logging.getLogger("TwitchDrops.gql").setLevel(settings.debug_gql)
        logging.getLogger("TwitchDrops.websocket").setLevel(settings.debug_ws)

    # client run - one fresh Twitch client (and GUI/headless manager) per call
    async def run_once(may_restart: bool) -> tuple[int, bool]:
        """
        Returns (exit_status, restarting).
        restarting is True only when an unhandled exception ended the session, auto_restart
        is enabled and the crash-loop breaker allows another run (may_restart).
        Captcha requirements are never auto-restarted - they need a human.
        """
        exit_status = 0
        restart_candidate = False
        crash_text = ""
        client = Twitch(settings)
        loop = asyncio.get_running_loop()
        if sys.platform == "linux":
            loop.add_signal_handler(signal.SIGINT, lambda *_: client.gui.close())
            loop.add_signal_handler(signal.SIGTERM, lambda *_: client.gui.close())
        try:
            await client.run()
        except CaptchaRequired:
            exit_status = 1
            client.prevent_close()
            client.print(_("error", "captcha"))
            await notify(client, EVENT_FATAL_ERROR, _("error", "captcha"))
        except Exception:
            exit_status = 1
            restart_candidate = settings.auto_restart
            crash_text = traceback.format_exc()
            client.prevent_close()
            client.print("Fatal error encountered:\n")
            client.print(crash_text)
            # bounded by NOTIFY_TIMEOUT, never raises
            await notify(client, EVENT_FATAL_ERROR, crash_text)
        finally:
            if sys.platform == "linux":
                loop.remove_signal_handler(signal.SIGINT)
                loop.remove_signal_handler(signal.SIGTERM)
            client.print(_("gui", "status", "exiting"))
            await client.shutdown()
        if restart_candidate and may_restart and not client.gui.close_requested:
            # relaunch: the next client gets a fresh GUI, so this one is torn down now
            # and the traceback is kept in the log (the window is about to disappear)
            if not settings.headless:
                logging.getLogger("TwitchDrops").error(crash_text)
            client.save(force=True)
            client.gui.stop()
            client.gui.close_window()
            return exit_status, True
        if not client.gui.close_requested:
            # user didn't request the closure
            client.gui.tray.change_icon("error")
            client.print(_("status", "terminated"))
            client.gui.status.update(_("gui", "status", "terminated"))
            # notify the user about the closure
            client.gui.grab_attention(sound=True)
        if restart_candidate and not may_restart:
            client.print(
                f"Auto-restart: {MAX_RESTARTS} crashes within {RESTART_WINDOW}, giving up."
            )
        await client.gui.wait_until_closed()
        # save the application state
        # NOTE: we have to do it after wait_until_closed,
        # because the user can alter some settings between app termination and closing the window
        client.save(force=True)
        client.gui.stop()
        client.gui.close_window()
        return exit_status, False

    file = None
    try:
        # use lock_file to check if we're not already running
        success, file = lock_file(LOCK_PATH)
        if not success:
            # already running - exit
            sys.exit(3)

        configure_logging()
        restart_times: list[datetime] = []
        while True:
            now = datetime.now()
            restart_times = [t for t in restart_times if now - t < RESTART_WINDOW]
            may_restart = settings.auto_restart and len(restart_times) < MAX_RESTARTS
            exit_status, restarting = asyncio.run(run_once(may_restart))
            if not restarting:
                break
            restart_times.append(datetime.now())
            logging.getLogger("TwitchDrops").warning(
                f"Auto-restart: relaunching ({len(restart_times)}/{MAX_RESTARTS} "
                f"within {RESTART_WINDOW})"
            )
        sys.exit(exit_status)
    finally:
        # file stays None if lock_file itself failed; don't mask the real error
        if file is not None:
            file.close()
