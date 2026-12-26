# Running in Docker

The image runs the miner with `--headless`, on x86_64 and on ARM like a Raspberry Pi. It needs
neither the desktop application nor the source code.

1. Create a folder with the [compose.yaml](../compose.yaml) of this repository and a folder for the
   account:

   ```
   mkdir -p twitch-drops-miner/accounts/main
   cd twitch-drops-miner
   curl -O https://raw.githubusercontent.com/alex-messer/TwitchDropTimeMiner/master/compose.yaml
   ```
2. Create the file `accounts/main/settings.json` with the games you want, spelled like on Twitch.
   Everything else is added on its own:

   ```json
   {"priority": ["Rust", "World of Tanks"]}
   ```
3. On Linux, the user with the ID 1000 has to own the folder: `sudo chown -R 1000 accounts`.
4. Log in, by following the instructions that are shown:

   ```
   docker compose pull
   docker compose run --rm main
   ```

   Once it says that the login is saved, press `Ctrl+C`. Closing the terminal instead can leave it
   running, and the next step then fails with "already running". Don't use `-T`, since the login
   needs a terminal.
5. Start it, and look at what it does:

   ```
   docker compose up -d
   docker compose logs -f
   ```

It starts on its own after the computer was restarted, unless you have stopped it. With Docker
Desktop, that needs the option "Start Docker Desktop when you sign in to your computer" in its
settings under "General".

## Settings

The miner stores its settings when it ends, so stop it before you change `settings.json`:

```
docker compose stop
docker compose up -d
```

- Instead of writing the file on your own, you can copy the `settings.json` of the desktop
  application into `accounts/main`. Its `cookies.jar` contains the login, if you want to copy that
  too.
- The webhook address and the mail password can be set as `TDM_WEBHOOK_URL` and
  `TDM_SMTP_PASSWORD` in a file called `.env`, instead of `settings.json`.
- Docker starts the miner again after every crash, without a limit. With `"auto_restart": true`, the
  miner first restarts on its own up to five times within 10 minutes, and waits longer every time.
  That also slows down the notifications about crashes.

## When the login has expired

The miner reports it once in the log, and as a notification if you turned them on for crashes. After
that, it waits. Log in again:

```
docker compose stop main
docker compose run --rm main
docker compose up -d
```

`cookies.jar` gives access to the account. Don't share it, and don't use the same account in two
places at once.

## Another account

`compose.yaml` contains an example. Create its folder like the first one, and log in with
`docker compose run --rm alt`.

## Updating

```
docker compose pull
docker compose up -d
```

To go back to an older version, replace `dev` in `compose.yaml` with `dev-` and the first
characters of its commit, for example `dev-1a2b3c4`.

To build the image from the source code instead, clone the repository and use
`docker compose up -d --build`.
