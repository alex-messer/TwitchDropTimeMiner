# All campaigns at once

Can the miner progress every available campaign at the same time? State of 2026-12-24.

| Case | Result |
| --- | --- |
| Several campaigns on **one** channel | Works. The [campaign guide of Twitch](https://dev.twitch.tv/docs/drops/campaign-guide/) says that progress "will be awarded to every campaign currently live on a given channel". |
| Several channels, one account | Probably doesn't work. According to [the author of the original](https://github.com/DevilXD/TwitchDropsMiner/issues/349), Twitch doesn't allow to earn drops on more than one channel at a time. Twitch itself documents neither that nor the opposite. |

A channel streams one game at a time. With the limit, campaigns of different games can only
progress one after the other.

## Measuring it

`tools/parallel_watch.py` is a prototype that isn't a part of the application. It selects as few
channels as possible so that every open campaign has one, watches all of them at once, and compares
the minutes Twitch has counted before and after.

1. Close the miner, and don't watch anything on Twitch with the same account.
2. On Windows, put `Parallel Watch.exe` next to the `cookies.jar` file of the miner and start it.
   It's the artifact `Prototype.Parallel.Watch.Windows` of the build. From the source code, run
   `python tools/parallel_watch.py`, and set `TDM_DATA_DIR` if `cookies.jar` is in another folder.
3. After 15 minutes it prints the minutes of every game, and one of these results:

| Result | Meaning |
| --- | --- |
| Twitch counts several channels at once | At least 1.5 times as many minutes were counted as have passed. |
| Twitch counts only one channel at a time | Less than that was counted, although more was possible. |
| No verdict | Nothing was counted, or there weren't enough games with a live channel and open drops. |

The priority list is ignored, excluded games are left out. Nothing is claimed, the miner does that
with its next start. A channel that changes its game while it's being watched makes the result less
reliable. Watching many channels at once is unusual for a real viewer, so it may be noticed by Twitch.
