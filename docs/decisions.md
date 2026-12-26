# Decisions about the web interface

Each of them can be changed, but the reason should still be valid afterwards.

| Decision | Reason |
| --- | --- |
| The window runs in its own process (`window.py`) | Both the window and asyncio need the main thread, and a crash of the window doesn't stop the mining. |
| WebView2 and WebKitGTK by way of pywebview | No browser has to be bundled on Windows. |
| No browser as a replacement for the window | If the window can't be shown, a message names the missing component and the application ends. If the window crashes later, the mining continues and the tray icon opens a new one. |
| WebKitGTK is bundled on Linux | The one of the system may need newer libraries than the ones bundled already. The package is about 64 MB larger. |
| The AppImage keeps the dynamic linker of the WebKitGTK helpers | AppRun doesn't handle `posix_spawn`, which is what WebKitGTK starts them with. |
| Server on `127.0.0.1` with a random port | Nothing is reachable from the network. Host, origin and session are checked, as every website can send requests to this address. |
| One WebSocket, with the full state as the first message | Changes need no sequence numbers and nothing has to be requested again, since both use the same connection. |
| The state lists every field (`web_state.py`) | Tokens, cookies and the proxy password can't end up in the interface by accident. |
| The page counts down the seconds | There's no message every second only for a timer. |
| Svelte, no other libraries for the interface or its state | 86 kB of JavaScript, 30 kB compressed. |
| `content-visibility` instead of a virtual list | 225 campaigns scroll at 17 ms per frame, while searching in the page and the keyboard keep working. |
| The campaigns are distributed to the columns by script (`masonry.ts`) | The system webviews don't all support masonry in CSS, and CSS columns would put the first campaigns below each other. The heights are estimated, so that nothing moves while the cards are loading. |
| The design tokens of Twitch, in a dark and a light theme | It looks like the site it belongs to. Where the values come from is in [design-tokens.md](design-tokens.md). |
| The setting is called `web_dark_mode` | Older versions stored `dark_mode` as disabled by default, while the interface starts out dark. |
| The server puts the theme into the page | The window would flash in the wrong colors until the settings have arrived. |
| The log takes nothing below the level `CALL` | Debug messages contain request headers, and with them the access token. |
| Errors before or without the window use a dialog of the system (`dialogs.py`) | Tkinter would only be bundled for them. Without GTK, Linux only has the message on the console. |
| A crash restarts the miner, and not the process | The window stays open, and shows what happened. It's the same way the miner starts again after a logout. |
| A restart waits 10 seconds, and twice as long every time | Five attempts would be over within seconds otherwise, while most problems of a server take longer. |
| The login of `--headless` uses the terminal | It only takes a page to open and an address to paste. The address isn't shown, because Docker stores everything the terminal shows. |
| Without a login and a terminal, `--headless` waits | Only the user can solve it. Ending would make Docker start it again and again, with a notification every time. |
| The webhook address is masked like a password | Everyone who knows it can post there. |
| A folder for every account, by way of `TDM_DATA_DIR` | One process per account needs no changes to the miner. Docker uses the same variable for its volume. |
| `--new-ui` is still accepted | It's a part of existing shortcuts and autostart entries. |
