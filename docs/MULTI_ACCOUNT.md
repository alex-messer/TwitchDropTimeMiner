# Multi-Account Setup

The miner runs **one Twitch account per process**. `scripts/multi-account.py` starts one
independent miner process for each account listed in a config file.

## Why one process per account

The miner keeps its state in a single set of files, and the code is written around one
logged-in account at a time. Running several accounts inside one process would require a
large rewrite (per-account GUI, multiplexed websockets, namespaced settings). Running one
process per account gives the same result with the existing code: each process has its
own data directory and therefore its own login.

## Per-account state

Each account directory receives its own copies of:

| File | Purpose |
|------|---------|
| `cookies.jar` | Twitch login cookies (created by the first login) |
| `settings.json` | Settings for this account |
| `lock.file` | Prevents a second instance from using the same directory |
| `cache/` | Image cache |
| `log.txt` | Log file (with `--log`) |
| `dump.dat` | Debug dump (with `--dump`) |

The launcher sets the environment variable `TDM_DATA_DIR` to the account directory for
each child process. `constants.py` uses it for all of the files above. Without it, the
files live in the application folder, as before.

## Configuration

Create `accounts.json` in the repository root (it is gitignored):

```json
[
  {"name": "main", "dir": "accounts/main"},
  {"name": "alt",  "dir": "accounts/alt"}
]
```

- `name` must be unique. It is used in launcher messages.
- `dir` must be unique. Relative paths are resolved against the repository root, not the
  current directory. Missing directories are created automatically.

## First login per account

Every account needs its own first login. The launcher does not share cookies between
accounts. Start the launcher once; each miner then prompts for its login in its own
window (or, with `--headless`, as described in `docs/DOCKER.md`). After a successful login,
`cookies.jar` appears in that account's directory.

To log in one account alone, run it directly:

```bash
TDM_DATA_DIR=accounts/alt python main.py
```

## Starting all accounts

```bash
python scripts/multi-account.py                    # GUI per account
python scripts/multi-account.py --headless         # no windows, status in logs
python scripts/multi-account.py --headless --log   # also write log.txt per account
python scripts/multi-account.py --config /path/to/other.json
```

`--headless`, `--tray` and `--log` are forwarded to every miner process.

Press Ctrl+C in the launcher terminal to stop all accounts. The launcher sends SIGTERM to
each miner, waits up to 15 seconds, and kills any process that is still running.

## Limits

- Each process uses its own Twitch session. Running the same account in two directories
  at the same time is not supported.
- Each process starts its own network connections and resource usage. Plan the machine
  size accordingly.
