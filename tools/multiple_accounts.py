"""
Starts the miner once for every account, each with a folder of its own.

    python tools/multiple_accounts.py accounts.json [--app PATH] [-- ARGUMENTS]

See docs/multiple-accounts.md.
"""
from __future__ import annotations

import os
import sys
import json
import time
import signal
import argparse
import subprocess
from pathlib import Path

MAIN_PATH = Path(__file__).resolve().parent.parent / "main.py"
STOP_TIMEOUT = 15  # seconds


def load_accounts(path: Path) -> dict[str, Path]:
    """
    Returns the folder of each account by its name. Raises ValueError if they can't be used.
    """
    entries = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("a list of accounts is needed")
    accounts: dict[str, Path] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"not an account: {entry!r}")
        name, folder = entry.get("name"), entry.get("folder")
        if not (isinstance(name, str) and name and isinstance(folder, str) and folder):
            raise ValueError(f"a name and a folder are needed: {entry!r}")
        folder_path = path.parent.joinpath(folder).resolve()
        if name in accounts or folder_path in accounts.values():
            raise ValueError(f"the name or the folder is used twice: {entry!r}")
        accounts[name] = folder_path
    return accounts


def start(app: Path, arguments: list[str], name: str, folder: Path) -> subprocess.Popen[bytes]:
    command = [sys.executable, str(app)] if app.suffix == ".py" else [str(app)]
    env = {**os.environ, "TDM_DATA_DIR": str(folder), "TDM_ACCOUNT": name}
    # NOTE: all of them would read from the same terminal otherwise, when a login is missing
    return subprocess.Popen([*command, *arguments], env=env, stdin=subprocess.DEVNULL)


def wait(processes: dict[str, subprocess.Popen[bytes]]) -> bool:
    """
    Waits for all of them to end. Returns True if none of them has failed.
    """
    running = dict(processes)
    # NOTE: on Windows, waiting for a process can't be interrupted with Ctrl+C
    while running:
        for name, process in list(running.items()):
            if process.poll() is not None:
                print(f"{name} has ended with code {process.returncode}", flush=True)
                del running[name]
        time.sleep(0.5)
    return not any(process.returncode for process in processes.values())


def stop(processes: dict[str, subprocess.Popen[bytes]]) -> None:
    if sys.platform != "win32":
        # on Windows this would end them by force, while the console passes Ctrl+C on by itself
        for process in processes.values():
            process.terminate()
    deadline = time.monotonic() + STOP_TIMEOUT
    for name, process in processes.items():
        try:
            process.wait(max(deadline - time.monotonic(), 0))
        except subprocess.TimeoutExpired:
            print(f"{name} doesn't stop, ending it by force", flush=True)
            process.kill()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Starts the miner once for every account.",
        epilog="Everything after -- is passed on to the application.",
    )
    parser.add_argument("accounts", type=Path, help="the file with the accounts")
    parser.add_argument("--app", type=Path, default=MAIN_PATH, help="the packaged application")
    # NOTE: before Python 3.12, argparse can't handle -- after an option
    arguments = sys.argv[1:]
    split_at = arguments.index("--") if "--" in arguments else len(arguments)
    args = parser.parse_args(arguments[:split_at])
    try:
        accounts = load_accounts(args.accounts)
    except (OSError, ValueError) as exc:
        parser.error(f"{args.accounts}: {exc}")
    if not args.app.is_file():
        parser.error(f"{args.app}: not found")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    processes: dict[str, subprocess.Popen[bytes]] = {}
    try:
        for name, folder in accounts.items():
            processes[name] = start(args.app.resolve(), arguments[split_at + 1:], name, folder)
        return 0 if wait(processes) else 1
    except KeyboardInterrupt:
        stop(processes)
        return 0


if __name__ == "__main__":
    sys.exit(main())
