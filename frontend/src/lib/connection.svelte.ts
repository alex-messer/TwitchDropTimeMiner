import type { Command, Message } from './protocol';
import { Store } from './store.svelte.ts';

const RETRY_DELAYS = [250, 1000, 2000, 5000];

type Status = 'connecting' | 'open' | 'lost' | 'expired';

/** Keeps the store up to date, and passes on what the user does. */
class Connection {
  status: Status = $state.raw('connecting');
  store: Store | null = $state.raw(null);
  /** The reason why the last command wasn't carried out. */
  error: string | null = $state.raw(null);
  #failures = 0;

  async start(): Promise<void> {
    const ticket = location.hash.slice(1);
    if (ticket !== '') {
      // the ticket works a single time only, so it's useless when the page gets reloaded
      history.replaceState(null, '', location.pathname);
      await this.#post('/api/session', { ticket }).catch(() => undefined);
    }
    this.#connect();
  }

  #connect(): void {
    const socket = new WebSocket(`ws://${location.host}/api/events`);
    socket.onmessage = (event: MessageEvent<string>) => {
      const message = JSON.parse(event.data) as Message;
      if (this.store !== null) this.store.apply(message);
      else if (message.kind === 'state') this.store = new Store(message.state);
      this.#failures = 0;
      this.status = 'open';
    };
    socket.onclose = () => void this.#retry();
  }

  async #retry(): Promise<void> {
    this.status = (await this.#isExpired()) ? 'expired' : 'lost';
    if (this.status === 'expired') return;
    const delay = RETRY_DELAYS[Math.min(this.#failures, RETRY_DELAYS.length - 1)];
    this.#failures += 1;
    setTimeout(() => this.#connect(), delay);
  }

  /** A failed WebSocket doesn't tell the reason, so another request has to find it out. */
  async #isExpired(): Promise<boolean> {
    try {
      return (await fetch('/api/images/none')).status === 401;
    } catch {
      return false;
    }
  }

  #post(path: string, body: object): Promise<Response> {
    return fetch(path, { method: 'POST', body: JSON.stringify(body) });
  }

  async send(command: Command): Promise<boolean> {
    this.error = null;
    try {
      const response = await this.#post('/api/commands', command);
      if (!response.ok) {
        const { error } = (await response.json()) as { error: string };
        this.error = error;
      }
      return response.ok;
    } catch {
      // the connection is lost, which is shown already
      return false;
    }
  }
}

export const connection = new Connection();
