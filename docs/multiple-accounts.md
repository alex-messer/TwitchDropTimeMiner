# Running several accounts

Every account needs its own process and its own folder for the login, the settings and the cache.
`tools/multiple_accounts.py` starts one process for each of them. It needs Python 3.10 or newer,
but no other packages.

1. Create a file called `accounts.json`:

   ```json
   [
     {"name": "main", "folder": "accounts/main"},
     {"name": "alt", "folder": "accounts/alt"}
   ]
   ```

   The folders are relative to this file, and are created if they don't exist. The name is shown in
   the title of the window and in the notifications.
2. Start all of them, either from source or with the packaged application:

   ```
   python tools/multiple_accounts.py accounts.json
   python tools/multiple_accounts.py accounts.json --app "Twitch Drops Miner.exe"
   ```

   Everything after `--` is passed on, for example `-- --tray` or `-- --headless`.
3. Log in to a different account in each of the windows. This is only needed once. With
   `--headless` there are no windows, so log in to each account on its own before step 2 (on Linux):

   ```
   TDM_DATA_DIR=accounts/main python main.py --headless
   ```

- To keep an existing login, copy its `cookies.jar` and `settings.json` into one of the folders.
- `Ctrl+C` stops all of them. On Windows, close the windows of the packaged application instead,
  since it doesn't receive `Ctrl+C` and is ended by force after 15 seconds.
- The autostart setting isn't available, because there's only one autostart entry. Start the script
  together with the system instead.

The script only sets two environment variables, which also work without it: `TDM_DATA_DIR` is the
folder, `TDM_ACCOUNT` is the name.
