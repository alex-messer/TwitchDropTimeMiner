"""The server of the web interface, using real requests."""
from __future__ import annotations

import asyncio

import aiohttp
import pytest

import web_server
from web_server import CommandError, WebServer


class Scenario:
    def __init__(self, server: WebServer, client: aiohttp.ClientSession) -> None:
        self.server = server
        self.client = client
        self.origin = {"Origin": server.origin}

    async def login(self) -> None:
        ticket = self.server.new_url().partition("#")[2]
        async with self.client.post(
            f"{self.server.origin}/api/session", json={"ticket": ticket}, headers=self.origin
        ) as response:
            assert response.status == 200

    async def status(self, method: str, path: str, **kwargs) -> int:
        async with self.client.request(method, self.server.origin + path, **kwargs) as response:
            return response.status


@pytest.fixture
def serve(tmp_path):
    (tmp_path / "index.html").write_text('<html data-theme="dark">')
    image_path = tmp_path / "image.png"
    image_path.write_bytes(b"\x89PNG" + bytes(20))
    text_path = tmp_path / "wrong.png"
    text_path.write_bytes(b"<html>")
    images = {"good": image_path, "bad": text_path}

    def run(scenario):
        commands = []

        def run_command(name, args):
            if name == "wrong":
                raise CommandError("Not possible")
            commands.append((name, args))

        async def get_image(image_id):
            return images.get(image_id)

        async def main():
            server = WebServer(
                tmp_path,
                get_state=lambda: {"count": 1},
                get_image=get_image,
                run_command=run_command,
                get_theme=lambda: "light",
            )
            await server.start()
            # NOTE: cookies of IP addresses are dropped by default
            jar = aiohttp.CookieJar(unsafe=True)
            try:
                async with aiohttp.ClientSession(cookie_jar=jar) as client:
                    await scenario(Scenario(server, client))
            finally:
                await server.stop()
            return commands

        return asyncio.run(asyncio.wait_for(main(), 20))

    return run


def test_page_is_served_with_a_strict_policy(serve):
    async def scenario(s):
        async with s.client.get(s.server.origin) as response:
            assert response.status == 200
            policy = response.headers["Content-Security-Policy"]
            assert "default-src 'none'" in policy
            assert "unsafe" not in policy

    serve(scenario)


def test_wrong_host_is_rejected(serve):
    async def scenario(s):
        await s.login()
        for host in ("evil.example", "localhost", "127.0.0.1"):
            assert await s.status("GET", "/", headers={"Host": host}) == 403

    serve(scenario)


def test_everything_needs_the_session(serve):
    async def scenario(s):
        assert await s.status("GET", "/api/images/good") == 401
        assert await s.status("GET", "/api/events", headers=s.origin) == 401
        assert await s.status(
            "POST", "/api/commands", json={"name": "quit"}, headers=s.origin
        ) == 401

    assert serve(scenario) == []


def test_other_websites_are_rejected(serve):
    async def scenario(s):
        await s.login()
        for headers in ({}, {"Origin": "http://evil.example"}, {"Origin": "null"}):
            assert await s.status(
                "POST", "/api/commands", json={"name": "quit"}, headers=headers
            ) == 403
            assert await s.status("GET", "/api/events", headers=headers) == 403

    assert serve(scenario) == []


def test_ticket_works_a_single_time_only(serve):
    async def scenario(s):
        ticket = s.server.new_url().partition("#")[2]
        path, headers = "/api/session", s.origin
        assert await s.status("POST", path, json={"ticket": ticket}, headers=headers) == 200
        assert await s.status("POST", path, json={"ticket": ticket}, headers=headers) == 401
        assert await s.status("POST", path, json={"ticket": 5}, headers=headers) == 401
        assert await s.status("POST", path, data="[1]", headers=headers) == 400
        assert await s.status("POST", path, data="{", headers=headers) == 400

    serve(scenario)


def test_ticket_expires(serve, monkeypatch):
    monkeypatch.setattr(web_server, "TICKET_LIFETIME", 0)

    async def scenario(s):
        ticket = s.server.new_url().partition("#")[2]
        assert await s.status(
            "POST", "/api/session", json={"ticket": ticket}, headers=s.origin
        ) == 401

    serve(scenario)


def test_state_comes_first_and_updates_follow(serve):
    async def scenario(s):
        await s.login()
        async with s.client.ws_connect(
            f"{s.server.origin}/api/events", headers=s.origin
        ) as events:
            assert await events.receive_json() == {"kind": "state", "state": {"count": 1}}
            await s.server.broadcast([])
            updates = [{"kind": "set", "section": "count", "value": 2}]
            await s.server.broadcast(updates)
            assert await events.receive_json() == {"kind": "updates", "updates": updates}

    serve(scenario)


def test_commands(serve):
    async def scenario(s):
        await s.login()
        path, headers = "/api/commands", s.origin
        assert await s.status("POST", path, json={"name": "go", "id": 1}, headers=headers) == 200
        assert await s.status("POST", path, json={"id": 1}, headers=headers) == 400
        async with s.client.post(
            s.server.origin + path, json={"name": "wrong"}, headers=headers
        ) as response:
            assert response.status == 400
            assert await response.json() == {"error": "Not possible"}

    assert serve(scenario) == [("go", {"id": 1})]


def test_images(serve):
    async def scenario(s):
        await s.login()
        async with s.client.get(f"{s.server.origin}/api/images/good") as response:
            assert response.status == 200
            assert response.headers["Content-Type"] == "image/png"
        assert await s.status("GET", "/api/images/unknown") == 404
        # the content decides, not the name of the file
        assert await s.status("GET", "/api/images/bad") == 415

    serve(scenario)


def test_files_outside_of_the_folder_are_not_served(serve):
    async def scenario(s):
        import yarl
        url = yarl.URL(f"{s.server.origin}/%2e%2e/%2e%2e/etc/passwd", encoded=True)
        async with s.client.get(url) as response:
            assert response.status in (403, 404)

    serve(scenario)


def test_page_has_the_current_theme(serve):
    async def scenario(test):
        async with test.client.get(test.server.origin + "/") as response:
            assert response.content_type == "text/html"
            assert await response.text() == '<html data-theme="light">'

    serve(scenario)
