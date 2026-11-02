#!/usr/bin/env python3
"""
Multi-account launcher: starts one isolated miner process per configured account.

Each account gets its own data directory (cookies.jar, settings.json, lock.file, cache/,
log.txt, dump.dat), selected through the TDM_DATA_DIR environment variable read by
constants.py. The miner code itself is shared; only the state is separated.

Usage (from the repository root or any other directory):

    python scripts/multi-account.py [--headless] [--tray] [--log] [--config accounts.json]

Config file format (default: accounts.json next to main.py, gitignored):

    [
      {"name": "main",  "dir": "accounts/main"},
      {"name": "alt",   "dir": "accounts/alt"}
    ]

Relative "dir" values are resolved against the repository root, not the current directory.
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

REPO_ROOT = Path(__file__).resolve().parent.parent
MAIN_PY = REPO_ROOT / "main.py"
DEFAULT_CONFIG = REPO_ROOT / "accounts.json"
STOP_TIMEOUT = 15.0  # seconds to wait for children after SIGTERM before killing


def load_accounts(config_path: Path) -> list[dict[str, str]]:
    if not config_path.is_file():
        raise SystemExit(f"Config not found: {config_path}")
    try:
        entries = json.loads(config_path.read_text(encoding="utf8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"Invalid JSON in {config_path}: {e}")
    if not isinstance(entries, list) or not entries:
        raise SystemExit(f"{config_path} must contain a non-empty JSON list")
    accounts: list[dict[str, str]] = []
    seen_names: set[str] = set()
    seen_dirs: set[Path] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or not entry.get("name") or not entry.get("dir"):
            raise SystemExit(f"Entry #{index} needs non-empty 'name' and 'dir'")
        name = str(entry["name"])
        if name in seen_names:
            raise SystemExit(f"Duplicate account name: {name!r}")
        account_dir = Path(entry["dir"])
        if not account_dir.is_absolute():
            account_dir = REPO_ROOT / account_dir
        account_dir = account_dir.resolve()
        if account_dir in seen_dirs:
            raise SystemExit(f"Two accounts share the directory {account_dir}")
        seen_names.add(name)
        seen_dirs.add(account_dir)
        accounts.append({"name": name, "dir": str(account_dir)})
    return accounts


def build_child_args(args: argparse.Namespace) -> list[str]:
    forwarded: list[str] = []
    for flag in ("headless", "tray", "log"):
        if getattr(args, flag):
            forwarded.append(f"--{flag}")
    return forwarded


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one miner process per account.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                        help="path to accounts.json (default: %(default)s)")
    parser.add_argument("--headless", action="store_true", help="forwarded to every miner")
    parser.add_argument("--tray", action="store_true", help="forwarded to every miner")
    parser.add_argument("--log", action="store_true", help="forwarded to every miner")
    args = parser.parse_args()

    accounts = load_accounts(args.config)
    child_args = build_child_args(args)
    children: list[tuple[str, subprocess.Popen]] = []

    try:
        for account in accounts:
            account_dir = Path(account["dir"])
            account_dir.mkdir(parents=True, exist_ok=True)
            env = os.environ.copy()
            env["TDM_DATA_DIR"] = str(account_dir)
            proc = subprocess.Popen(
                [sys.executable, str(MAIN_PY), *child_args],
                cwd=account_dir,
                env=env,
            )
            children.append((account["name"], proc))
            print(f"[multi-account] started '{account['name']}' pid={proc.pid} dir={account_dir}",
                  flush=True)

        # wait until every child has exited; a Ctrl+C is handled below
        while children:
            for name, proc in list(children):
                code = proc.poll()
                if code is not None:
                    print(f"[multi-account] '{name}' (pid={proc.pid}) exited with {code}",
                          flush=True)
                    children.remove((name, proc))
            time.sleep(1.0)
        return 0
    except KeyboardInterrupt:
        print("[multi-account] stopping all accounts...", flush=True)
        return stop_children(children)


def stop_children(children: list[tuple[str, subprocess.Popen]]) -> int:
    for name, proc in children:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
    deadline = time.monotonic() + STOP_TIMEOUT
    for name, proc in children:
        remaining = max(0.0, deadline - time.monotonic())
        try:
            proc.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            print(f"[multi-account] '{name}' did not stop in time, killing", flush=True)
            proc.kill()
            proc.wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
