# TwitchDropTimeMiner

> [!IMPORTANT]
> **This is a counter-fork of [DevilXD/TwitchDropsMiner](https://github.com/DevilXD/TwitchDropsMiner). It is not the original project.**
>
> - It's developed independently by [alex-messer](https://github.com/alex-messer), and deliberately goes a different way than the original.
> - DevilXD, the author of the original, isn't involved in this fork, and neither reviews, endorses nor supports it.
> - Please don't report problems with this fork to the original project.
> - The application is still called "Twitch Drops Miner", like the original. A build from this repository is this fork.

This application mines timed Twitch drops without playing any stream. It picks a suitable channel, switches to another one when it goes offline, and claims the drops for you.

![Overview](docs/overview.png)

## What this fork does differently

| | Original | This fork |
| --- | --- | --- |
| Without a window | Not intended | `--headless`, for example on a server |
| Channel points | Not intended | Claims the bonus points of the followed channels that are live |
| Watch streaks | Not a goal, it's about the drops only | Extends the streaks of the followed channels that are live |
| Followed channels | No page for them | Own page with the live channels and their channel points |
| After a crash | Stays stopped | Restarts on its own, if you turn it on |
| Notifications | Tray only | Also to Discord, Slack or by email, for claimed drops and crashes |
| Docker | Not intended | [Image and instructions](docs/docker.md) |
| Several accounts | Not intended | [One process for each of them](docs/multiple-accounts.md) |
| Interface | Desktop interface made with Tk | Web interface in its own window, with a dark and a light mode |

Claiming points and extending streaks are both enabled by default. You can turn them off in the settings. The restart after a crash and the notifications are off by default. Gmail and some others need an app password to send emails.

## Features

- Mines drops without downloading any video.
- Finds the campaigns your account can take part in. Campaigns that need a linked game account are only mined after you [linked it](https://www.twitch.tv/drops/campaigns).
- Priority and exclusion lists for games, plus a priority mode for everything that isn't on a list.
- Tracks up to 198 channels at the same time, and switches when a channel goes offline or a game with a higher priority goes live.
- Checks that a channel can really earn you the drop before watching it.
- Starts on its own when new campaigns appear, and stops after the last available drop.
- Minimizes to the tray, shows notifications and can start together with your system.
- Available in 21 languages. Texts that were added by this fork are only translated to German, and shown in English otherwise.

## Getting started

1. Download the file for your system from the [development build](https://github.com/alex-messer/TwitchDropTimeMiner/releases/tag/dev-build), and put it into its own folder. It's built automatically from the latest state of `master`, and can be unstable.
2. Start the application and open the login page from there. Log in to Twitch in your browser, copy the whole address of the page you end up on, and paste it into the application.
3. Link your game accounts on the [campaigns page](https://www.twitch.tv/drops/campaigns) of Twitch.
4. Add your games to the priority list in the settings, and press `Reload`.

By default, only games on the priority list are mined. To mine others as well, change the priority mode.

> [!CAUTION]
> The address you copy during the login, and the `cookies.jar` file that stores the login, both give access to your Twitch account without your password. Never share them with anyone.

> [!WARNING]
> Don't watch other streams with the same account while mining. Twitch then often reports wrong progress, and the miner can get stuck on a drop.

## Running without a window

Start the application with `--headless` in a terminal. Without a login, it shows the address of the login page and waits for you to paste the address you end up on. Everything that happens is written to the console.

On Windows, the login needs the window. Log in once without `--headless`, or copy the `cookies.jar` file of another computer into the folder of the application.

Without a login and without a terminal, for example as a service, the application reports the problem once and waits. Log in from a terminal, and start it again.

## Command line

| Argument | Effect |
| --- | --- |
| `--headless` | Runs without a window and tray icon |
| `--tray` | Starts minimized to the tray |
| `-v`, `-vv`, `-vvv` | Shows more and more details |
| `--log` | Writes a log to `log.txt` |
| `--dump` | Writes anonymous raw data of Twitch to `dump.dat` for troubleshooting, then exits |
| `--version` | Shows the version |

The exit codes are listed in [manual.txt](manual.txt).

## How it works

Every 20 seconds, the application requests the playlist of the stream and checks its parts, without downloading them. For Twitch, this counts as watching. A websocket connection reports which channels go online or offline, and how the drops progress.

The remaining time is an estimate between two reports from Twitch. The timer counts down one minute and then waits for the next report, which doesn't affect the mining itself.

The interface can only be opened from your own computer, with an address that works a single time and expires after a minute.

## Files

The application stores its files in its own folder, or in the one that the environment variable `TDM_DATA_DIR` names:

| File | Content |
| --- | --- |
| `cookies.jar` | Your login, keep it secret |
| `settings.json` | Your settings, including the webhook address and the mail password. Keep it secret if you use them |
| `state.json` | The campaigns of the last run, without any login information |
| `claimed.json` | The claimed drops you were told about, so that none is reported twice |
| `cache` | Pictures |

## Notes for each system

### Windows

- Some antivirus programs report the `EXE` as a trojan, since PyInstaller, which it's packaged with, is also used for malware. If you don't trust the file, run the application from source.
- The window needs the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). If it's missing, a message tells you so.
- After moving the application to another folder, turn the autostart off and on again.

### Linux

- There's an AppImage and a PyInstaller file, each for `x86_64` and `aarch64`. If you're unsure, use the AppImage.
- Make the downloaded file executable before the first start, for example with `chmod +x Twitch.Drops.Miner.x86_64.AppImage`.
- Both need `glibc` 2.35 or newer. The window also needs a running desktop.

## Running from source

You need Git, Python 3.10 or newer and Node.js 22 or newer.

```
git clone https://github.com/alex-messer/TwitchDropTimeMiner.git
cd TwitchDropTimeMiner/frontend
npm ci
npm run build
cd ..
```

Then set up the environment and start the application:

| | Windows | Linux |
| --- | --- | --- |
| Set up | `setup_env.bat` | `./setup_env.sh` |
| Start | `run_dev.bat` | `env/bin/python main.py` |
| Build a package | `build.bat` | `./build.sh` |

On Ubuntu 22.04, these packages are needed before the setup:

```
sudo apt install python3-venv python3-dev gcc pkg-config libcairo2-dev libgirepository1.0-dev gir1.2-ayatanaappindicator3-0.1 libayatana-appindicator3-1 gir1.2-webkit2-4.1
```

More about the interface is in [frontend/README.md](frontend/README.md), and the reasons behind it are in [docs/decisions.md](docs/decisions.md).

## License

[MIT](LICENSE). The copyright notice of the original project applies to this fork as well.
