"""
The local server of the web interface.

Any website the user visits can send requests to 127.0.0.1, so every request has to prove that
it comes from our own interface:
- "Host" has to match exactly, which stops other domains from being pointed to this server
- "Origin" has to match exactly for anything besides loading files
- everything but the static files needs the session cookie, which is given out in exchange for
  a ticket that's valid only once
"""
from __future__ import annotations

import json
import asyncio
import logging
import secrets
from time import monotonic
from typing import Any, TYPE_CHECKING

from aiohttp import web, WSCloseCode

from web_state import Update

if TYPE_CHECKING:
    from pathlib import Path
    from collections import abc

    from constants import JsonType


logger = logging.getLogger("TwitchDrops")
HOST = "127.0.0.1"
TICKET_LIFETIME = 60  # seconds
SEND_TIMEOUT = 10  # seconds


class CommandError(Exception):
    """A command that can't be carried out. The message is shown to the user."""


def _error(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status)


class WebServer:
    def __init__(
        self,
        static_path: Path,
        *,
        get_state: abc.Callable[[], JsonType],
        get_image: abc.Callable[[str], abc.Awaitable[Path | None]],
        run_command: abc.Callable[[str, JsonType], None],
        get_theme: abc.Callable[[], str],
    ) -> None:
        self._static_path = static_path
        self._get_state = get_state
        self._get_image = get_image
        self._run_command = run_command
        self._get_theme = get_theme
        self._runner: web.AppRunner | None = None
        self._port: int = 0
        self._session = secrets.token_urlsafe(32)
        self._tickets: dict[str, float] = {}
        self._clients: set[web.WebSocketResponse] = set()

    @property
    def origin(self) -> str:
        return f"http://{HOST}:{self._port}"

    @property
    def _cookie_name(self) -> str:
        # cookies are shared between all ports of a host
        return f"session_{self._port}"

    async def start(self) -> None:
        app = web.Application(middlewares=[self._middleware], client_max_size=64 * 1024)
        app.router.add_get("/", self._index)
        app.router.add_post("/api/session", self._create_session)
        app.router.add_get("/api/events", self._events)
        app.router.add_post("/api/commands", self._command)
        app.router.add_get("/api/images/{id}", self._image)
        app.router.add_static("/", self._static_path)
        self._runner = web.AppRunner(app, access_log=None, handle_signals=False)
        await self._runner.setup()
        await web.TCPSite(self._runner, HOST, 0).start()
        self._port = self._runner.addresses[0][1]

    async def stop(self) -> None:
        for client in list(self._clients):
            await client.close(code=WSCloseCode.GOING_AWAY)
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None

    def new_url(self) -> str:
        """
        Returns an address that opens the interface, a single time only.
        """
        now = monotonic()
        self._tickets = {t: expires for t, expires in self._tickets.items() if expires > now}
        ticket = secrets.token_urlsafe(32)
        self._tickets[ticket] = now + TICKET_LIFETIME
        # NOTE: the part after '#' isn't sent to the server or stored in its logs
        return f"{self.origin}/#{ticket}"

    async def broadcast(self, updates: list[Update]) -> None:
        if not updates or not self._clients:
            return
        message = json.dumps({"kind": "updates", "updates": updates})

        async def send(client: web.WebSocketResponse) -> None:
            try:
                await asyncio.wait_for(client.send_str(message), SEND_TIMEOUT)
            except (ConnectionError, RuntimeError, asyncio.TimeoutError):
                # it would miss this update, so it has to connect again and get the full state
                self._clients.discard(client)
                await client.close()

        await asyncio.gather(*(send(client) for client in list(self._clients)))

    def _rejection(self, request: web.Request) -> web.Response | None:
        if request.headers.get("Host") != f"{HOST}:{self._port}":
            return _error(403, "Wrong host")
        is_api = request.path.startswith("/api/")
        # NOTE: browsers don't send "Origin" when a page loads its own files
        needs_origin = request.method != "GET" or request.path == "/api/events"
        if needs_origin and request.headers.get("Origin") != self.origin:
            return _error(403, "Wrong origin")
        if is_api and request.path != "/api/session":
            session = request.cookies.get(self._cookie_name, "")
            if not secrets.compare_digest(session.encode(), self._session.encode()):
                return _error(401, "No session")
        return None

    @web.middleware
    async def _middleware(self, request: web.Request, handler: Any) -> web.StreamResponse:
        response = self._rejection(request)
        if response is None:
            try:
                response = await handler(request)
            except web.HTTPException as exc:
                response = _error(exc.status, exc.reason)
        assert response is not None
        if not response.prepared:
            response.headers.update({
                "Content-Security-Policy": (
                    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                    f"font-src 'self'; connect-src 'self' ws://{HOST}:{self._port}; "
                    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
                ),
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Cross-Origin-Resource-Policy": "same-origin",
            })
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    async def _index(self, request: web.Request) -> web.StreamResponse:
        page = (self._static_path / "index.html").read_text("utf8")
        # with the wrong theme, the page would flash in the wrong colors until it's connected
        page = page.replace('data-theme="dark"', f'data-theme="{self._get_theme()}"', 1)
        return web.Response(text=page, content_type="text/html")

    async def _create_session(self, request: web.Request) -> web.StreamResponse:
        ticket = (await self._read_json(request)).get("ticket")
        expires = self._tickets.pop(ticket, 0) if isinstance(ticket, str) else 0
        if expires <= monotonic():
            return _error(401, "Invalid ticket")
        response = web.json_response({})
        response.set_cookie(self._cookie_name, self._session, httponly=True, samesite="Strict")
        return response

    async def _events(self, request: web.Request) -> web.StreamResponse:
        client = web.WebSocketResponse(heartbeat=30, max_msg_size=1024, compress=False)
        await client.prepare(request)
        # NOTE: The full state is always the first message. Nothing can get lost between it and
        # the updates, because both of them use the same connection.
        message = json.dumps({"kind": "state", "state": self._get_state()})
        self._clients.add(client)
        try:
            await client.send_str(message)
            async for _message in client:
                pass
        finally:
            self._clients.discard(client)
        return client

    async def _command(self, request: web.Request) -> web.StreamResponse:
        data = await self._read_json(request)
        name = data.pop("name", None)
        if not isinstance(name, str):
            return _error(400, "Missing command name")
        try:
            self._run_command(name, data)
        except CommandError as exc:
            return _error(400, str(exc))
        return web.json_response({})

    async def _image(self, request: web.Request) -> web.StreamResponse:
        path = await self._get_image(request.match_info["id"])
        if path is None:
            return _error(404, "Unknown image")
        with path.open("rb") as file:
            header = file.read(12)
        if header.startswith(b"\x89PNG"):
            content_type = "image/png"
        elif header.startswith(b"\xff\xd8"):
            content_type = "image/jpeg"
        elif header.startswith(b"GIF8"):
            content_type = "image/gif"
        elif header[:4] == b"RIFF" and header[8:] == b"WEBP":
            content_type = "image/webp"
        else:
            return _error(415, "Unsupported image")
        return web.FileResponse(
            path,
            headers={"Content-Type": content_type, "Cache-Control": "private, max-age=86400"},
        )

    @staticmethod
    async def _read_json(request: web.Request) -> JsonType:
        try:
            data = json.loads(await request.text())
        except ValueError:
            raise web.HTTPBadRequest(reason="Invalid JSON")
        if not isinstance(data, dict):
            raise web.HTTPBadRequest(reason="Expected an object")
        return data
