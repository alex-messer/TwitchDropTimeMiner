"""ImageCache, without any network access."""
from __future__ import annotations

import io
import asyncio
from datetime import datetime, timedelta, timezone

import aiohttp
import pytest
from PIL import Image

import cache
from utils import json_load, json_save

SIZE = (20, 20)


def png(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 40), color).save(buffer, "PNG")
    return buffer.getvalue()


class FakeTwitch:
    def __init__(self):
        self.images: dict[str, bytes | Exception | None] = {}
        self.requests: list[str] = []
        self.running = self.peak = 0

    async def fetch_image(self, url):
        self.requests.append(url)
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(0.01)
        self.running -= 1
        result = self.images[url]
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def twitch():
    return FakeTwitch()


@pytest.fixture
def make_cache(tmp_path, monkeypatch, twitch):
    monkeypatch.setattr(cache, "CACHE_PATH", tmp_path)
    monkeypatch.setattr(cache, "CACHE_DB", tmp_path / "mapping.json")
    monkeypatch.setattr(cache.ImageCache, "RETRY_DELAYS", (0, 0, 0))
    return lambda: cache.ImageCache(twitch)


def test_images_are_downloaded_in_parallel(make_cache, twitch):
    twitch.images = {f"url{i}": png((i, 0, 0)) for i in range(40)}

    async def main():
        images = make_cache()
        return await asyncio.gather(*(images.get(url, SIZE) for url in twitch.images))

    results = asyncio.run(main())
    assert twitch.peak == cache.ImageCache.MAX_PARALLEL
    assert [image.getpixel((0, 0)) for _, image in results] == [(i, 0, 0) for i in range(40)]
    assert all(image.size == SIZE for _, image in results)


def test_same_url_is_downloaded_once(make_cache, twitch):
    twitch.images = {"url": png((1, 2, 3))}

    async def main():
        images = make_cache()
        return await asyncio.gather(*(images.get("url", SIZE) for _ in range(5)))

    results = asyncio.run(main())
    assert twitch.requests == ["url"]
    assert len({img_hash for img_hash, _ in results}) == 1


def test_images_are_reused_after_restart(make_cache, twitch):
    twitch.images = {"url": png((1, 2, 3))}

    async def main():
        images = make_cache()
        await images.get("url", SIZE)
        images.save()
        return await make_cache().get("url", SIZE)

    assert asyncio.run(main())[1].getpixel((0, 0)) == (1, 2, 3)
    assert twitch.requests == ["url"]


def test_similar_images_are_not_mixed_up(make_cache, twitch):
    # plain images of any color all share the same brightness pattern
    twitch.images = {"red": png((255, 0, 0)), "blue": png((0, 0, 255))}

    async def main():
        images = make_cache()
        return await images.get("red", SIZE), await images.get("blue", SIZE)

    (_, red), (_, blue) = asyncio.run(main())
    assert red.getpixel((0, 0)) == (255, 0, 0)
    assert blue.getpixel((0, 0)) == (0, 0, 255)


def test_failed_download_is_retried(make_cache, twitch):
    twitch.images = {"url": aiohttp.ClientConnectionError()}

    async def main():
        images = make_cache()
        assert await images.get("url", SIZE) is None
        assert len(twitch.requests) == 3
        twitch.images["url"] = png((1, 2, 3))
        return await images.get("url", SIZE)

    assert asyncio.run(main())[1].getpixel((0, 0)) == (1, 2, 3)


@pytest.mark.parametrize("data", [None, b"not an image"])
def test_unusable_image_is_not_cached(make_cache, twitch, data):
    twitch.images = {"url": data}

    async def main():
        images = make_cache()
        assert await images.get("url", SIZE) is None
        return images

    assert asyncio.run(main())._hashes == {}


def test_broken_file_is_downloaded_again(make_cache, twitch, tmp_path):
    twitch.images = {"url": png((1, 2, 3))}

    async def main():
        images = make_cache()
        await images.get("url", SIZE)
        images.save()
        (tmp_path / images._hashes["url"]["hash"]).write_bytes(b"broken")
        assert (await make_cache().get("url", SIZE))[1].getpixel((0, 0)) == (1, 2, 3)
        # the file on the disk has to be repaired as well
        return await make_cache().get("url", SIZE)

    assert asyncio.run(main())[1].getpixel((0, 0)) == (1, 2, 3)
    assert len(twitch.requests) == 2


def test_files_of_older_versions_are_dropped(make_cache, tmp_path):
    old_file = tmp_path / "ffff00.png"
    old_file.write_bytes(png((255, 255, 255)))
    expires = datetime.now(timezone.utc) + timedelta(days=5)
    json_save(tmp_path / "mapping.json", {"url": {"hash": old_file.name, "expires": expires}})

    async def main():
        make_cache().save()

    asyncio.run(main())
    assert not old_file.exists()
    assert json_load(tmp_path / "mapping.json", {}, merge=False) == {}


def test_path_leads_to_the_original_file(make_cache, twitch, tmp_path):
    twitch.images = {"url": png((1, 2, 3)), "missing": None}

    async def main():
        images = make_cache()
        path = await images.get_path("url")
        assert path.parent == tmp_path and path.read_bytes() == twitch.images["url"]
        assert await images.get_path("url") == path
        assert twitch.requests == ["url"]
        # a deleted file has to be downloaded again
        path.unlink()
        assert await images.get_path("url") == path and path.exists()
        assert await images.get_path("missing") is None

    asyncio.run(main())
