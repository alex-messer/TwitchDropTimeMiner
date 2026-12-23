# Web interface

The interface that's shown by `main.py --new-ui`, written in TypeScript with
[Svelte](https://svelte.dev/). Building it needs Node.js 22 or newer:

```
npm ci
npm run build
```

- `npm run check` checks the types, `npm test` runs the tests.
- `python tools/demo.py`, started from the main folder, shows it with made up data. No Twitch
  account is needed. `--state` selects between the different states, `--window` opens the real
  window. While working on it, keep `npm run dev` running to build every change.

## How it works together

- `webui.py` collects the state of the application, `web_state.py` decides which parts of it are
  sent. `src/lib/protocol.ts` has to match both of them.
- The server (`web_server.py`) only listens on `127.0.0.1`. The page exchanges a ticket, which
  works a single time only, for a session cookie.
- Over the WebSocket, the full state always comes first and is followed by the changes. After the
  connection was lost, it starts again with the full state, so nothing has to be repeated.
- Everything the user does is sent as a command to `/api/commands`.
- Colors, fonts and spaces are the variables in `src/tokens.css`, see
  [design-tokens.md](../docs/design-tokens.md).
- The Content Security Policy blocks inline scripts, `style` attributes and other addresses.
