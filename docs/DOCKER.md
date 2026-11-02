# Running the miner in Docker (headless)

This fork ships a Docker image that runs Twitch Drops Miner in `--headless` mode,
with no display server required. Login state and settings survive container
restarts through a named volume.

> The upstream README discourages remote or 24/7 hosted use. This setup is a
> deliberate fork-only choice for people who want that anyway.

## Files

| File | Purpose |
| --- | --- |
| `Dockerfile` | Multi-stage build on `python:3.12-slim`. Installs `requirements.txt` without PyGObject (GTK tray, Linux only). ENTRYPOINT is `python main.py --headless`. |
| `.dockerignore` | Keeps `.git`, `.planning`, `env/`, caches and all runtime state out of the image. |
| `docker-compose.yml` | Example service `tdm` with `restart: unless-stopped` and the `tdm-state` volume. |

## Where state is stored

The app keeps its files next to `main.py`. Inside the image that is `/app`, so
the image symlinks these paths into the persistent volume at `/data`:

| File in container | Actual location | Content |
| --- | --- | --- |
| `/app/cookies.jar` | `/data/cookies.jar` | Twitch login. Keeps you logged in across restarts. |
| `/app/settings.json` | `/data/settings.json` | Miner settings. |
| `/app/lock.file` | `/data/lock.file` | Single-instance lock. |
| `/app/cache/` | `/data/cache/` | Image and mapping cache. |

Nothing stateful is baked into the image. `cookies.jar` and `settings.json` are
never copied in from your checkout.

## Build

```sh
docker compose build
# or, without compose:
docker build -t tdm:local .
```

## First login (print-only device code)

Twitch login uses the device-code flow. The container cannot open a browser, so
it prints the verification URL and code to its log:

```
INFO: Please authorize this device at https://www.twitch.tv/activate?device-code=... using code: ABCD-EFGH
```

1. Start the container:
   ```sh
   docker compose up -d
   ```
2. Follow the log and wait for the `Please authorize this device` line:
   ```sh
   docker compose logs -f tdm
   ```
3. Open the printed URL on any device, sign in to Twitch, and enter the code.
4. Once approved, the miner writes `cookies.jar` to the volume and continues
   mining. Later restarts reuse that file and do not ask for a new code.

If you miss the code, it expires after roughly 30 minutes. Restart the container
to get a new one: `docker compose restart tdm`.

## Everyday commands

```sh
docker compose logs -f tdm        # mining status and log output
docker compose restart tdm        # restart; cookies.jar is kept
docker compose down               # stop and remove the container; volume stays
docker volume inspect <project>_tdm-state   # where the volume lives on the host
```

To reset login and settings, remove the volume. This deletes `cookies.jar`
and `settings.json`:

```sh
docker compose down -v
```

## Why the image is bigger than "headless" suggests

`gui.py` imports `tkinter` at module level, and `main.py` imports `gui` for the
headless stdout helper. The image therefore installs `libtk8.6` so the import
succeeds. No window is ever created. The Dockerfile comment marks this as a
known cost. Removing the import from the headless path is a possible future
optimisation, out of scope for this change.

`gui.py` also guards its `pystray` import. pystray probes for an X display when
imported, and the container has none. The tray icon is only used in the windowed
GUI.

## Known limitations

- Twitch's device-login endpoint can reject the login client with
  `{"status":400,"message":"invalid client"}`. The miner then logs a
  `KeyError: 'device_code'` traceback and exits. This is an upstream/API-side
  condition, not a container problem. Check it with a fresh log before filing
  anything.
- The image runs as the non-root user `tdm` (uid 10001). Files in the volume
  must be writable by that uid.
