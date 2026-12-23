# Running in Docker

The image runs the miner with `--headless`. It has no window, so the login has to come from the
desktop application.

1. Log in with the desktop application, and close it.
2. Get the source code, and create the folder for the account:

   ```
   git clone https://github.com/alex-messer/TwitchDropTimeMiner
   cd TwitchDropTimeMiner
   mkdir -p accounts/main
   ```
3. Copy `cookies.jar` and `settings.json` of the desktop application into `accounts/main`. The
   settings contain the priority list, and can only be changed this way.
4. Start it, and look at what it does:

   ```
   docker compose up -d --build
   docker compose logs -f
   ```

- On Linux, the user with the ID 1000 has to own the folder: `sudo chown -R 1000 accounts`.
- `cookies.jar` gives access to the account. Don't share it, and don't use the same account in two
  places at once.
- Once the login has expired, the container ends after a few attempts. Log in with the desktop
  application again, copy the new `cookies.jar`, and run `docker compose up -d`.
- The same command is needed after the computer was restarted.
- The webhook address and the mail password can be set as `TDM_WEBHOOK_URL` and
  `TDM_SMTP_PASSWORD` in a file called `.env`, instead of `settings.json`.
- `compose.yaml` contains an example for another account.
- To update it, run `git pull` and the command of step 4 again.
