# Decisions about the web interface

Each of them can be changed, but the reason should still be valid afterwards.

| Decision | Reason |
| --- | --- |
| The window runs in its own process (`window.py`) | Both the window and asyncio need the main thread, and a crash of the window doesn't stop the mining. |
| WebView2, WKWebView and WebKitGTK by way of pywebview | No browser has to be bundled on Windows and macOS. |
| No browser as a replacement for the window | If the window can't be shown, a message names the missing component and the application ends. If the window crashes later, the mining continues and the tray icon opens a new one. |
| WebKitGTK is bundled on Linux | The one of the system may need newer libraries than the ones bundled already. The package is about 64 MB larger. |
| The AppImage keeps the dynamic linker of the WebKitGTK helpers | AppRun doesn't handle `posix_spawn`, which is what WebKitGTK starts them with. |
| Server on `127.0.0.1` with a random port | Nothing is reachable from the network. Host, origin and session are checked, as every website can send requests to this address. |
| One WebSocket, with the full state as the first message | Changes need no sequence numbers and nothing has to be requested again, since both use the same connection. |
| The state lists every field (`web_state.py`) | Tokens, cookies and the proxy password can't end up in the interface by accident. |
| The page counts down the seconds | There's no message every second only for a timer. |
| Svelte, no other libraries for the interface or its state | 86 kB of JavaScript, 30 kB compressed. |
| `content-visibility` instead of a virtual list | 225 campaigns scroll at 17 ms per frame, while searching in the page and the keyboard keep working. |
| The design tokens of Twitch, in a dark and a light theme | It looks like the site it belongs to. Where the values come from is in [design-tokens.md](design-tokens.md). |
| `web_dark_mode` is separate from `dark_mode` | The new interface starts out dark. In existing settings, an unset `dark_mode` looks the same as one that was turned off. |
| The server puts the theme into the page | The window would flash in the wrong colors until the settings have arrived. |
| The log takes nothing below the level `CALL` | Debug messages contain request headers, and with them the access token. |
| `tkinter` is only imported by `gui.py` | It can be removed together with the old interface. |
