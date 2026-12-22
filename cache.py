from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import io
import re
import json
import hashlib
import logging
import threading
from weakref import WeakValueDictionary
from typing import Dict, TypedDict, NewType, TYPE_CHECKING

from utils import json_load, json_save
from constants import URLType, CACHE_PATH, CACHE_DB

import aiohttp
from PIL import Image as Image_module
from PIL.ImageTk import PhotoImage


if TYPE_CHECKING:
    from gui import GUIManager
    from PIL.Image import Image
    from typing_extensions import TypeAlias


logger = logging.getLogger("TwitchDrops")
ImageHash = NewType("ImageHash", str)
ImageSize: TypeAlias = "tuple[int, int]"


class ExpiringHash(TypedDict):
    hash: ImageHash
    expires: datetime


HASH_PATTERN = re.compile(r"[0-9a-f]{64}\.png")
# PIL raises SyntaxError and ValueError for some of the broken files
IMAGE_ERRORS = (OSError, SyntaxError, ValueError)
Hashes = Dict[URLType, ExpiringHash]
default_database: Hashes = {}


class ImageCache:
    LIFETIME = timedelta(days=7)
    MAX_PARALLEL = 16
    # delays before each download attempt, in seconds
    RETRY_DELAYS = (0, 2, 10)

    def __init__(self, manager: GUIManager) -> None:
        self._root = manager._root
        self._twitch = manager._twitch
        cleanup: bool = False
        CACHE_PATH.mkdir(parents=True, exist_ok=True)
        try:
            self._hashes: Hashes = json_load(CACHE_DB, default_database, merge=False)
        except json.JSONDecodeError:
            # if we can't load the mapping file, delete all existing files,
            # then reinitialize the image cache anew
            cleanup = True
            self._hashes = default_database.copy()
        self._photos: dict[tuple[ImageHash, ImageSize], PhotoImage] = {}
        self._placeholders: dict[ImageSize, PhotoImage] = {}
        # one lock per URL, so that the same image is never downloaded twice at once
        self._locks: WeakValueDictionary[URLType, asyncio.Lock] = WeakValueDictionary()
        self._store_lock = threading.Lock()
        self._semaphore = asyncio.Semaphore(self.MAX_PARALLEL)
        self._altered: bool = False
        # cleanup the URLs
        hash_counts: dict[ImageHash, int] = {}
        now = datetime.now(timezone.utc)
        for url, hash_dict in list(self._hashes.items()):
            img_hash = hash_dict["hash"]
            if img_hash not in hash_counts:
                hash_counts[img_hash] = 0
            # NOTE: Older versions named the files after a coarse 10x10 brightness pattern,
            # which could mix up similar images, and also stored failed downloads as blank ones.
            # Those can't be trusted, so they're dropped and downloaded again.
            if now >= hash_dict["expires"] or not HASH_PATTERN.fullmatch(img_hash):
                del self._hashes[url]
                self._altered = True
            else:
                hash_counts[img_hash] += 1
        for img_hash, count in hash_counts.items():
            if count == 0:
                # hashes come with an extension already
                CACHE_PATH.joinpath(img_hash).unlink(missing_ok=True)
                # NOTE: The hashes are deleted from self._hashes above
        if cleanup:
            # This cleanups the cache folder from unused PNG files
            orphans = [
                file.name for file in CACHE_PATH.glob("*.png") if file.name not in hash_counts
            ]
            for filename in orphans:
                CACHE_PATH.joinpath(filename).unlink(missing_ok=True)

    def save(self, *, force: bool = False) -> None:
        if self._altered or force:
            json_save(CACHE_DB, self._hashes, sort=True)

    def _new_expires(self) -> datetime:
        return datetime.now(timezone.utc) + self.LIFETIME

    @staticmethod
    def _resize(image: Image, size: ImageSize | None) -> Image:
        if size is None or image.size == size:
            return image
        return image.resize(size, Image_module.Resampling.LANCZOS)

    # NOTE: The two methods below run in a worker thread, to not freeze the GUI.
    # They can't touch any Tk objects.
    def _read(self, img_hash: ImageHash, size: ImageSize | None) -> Image:
        with Image_module.open(CACHE_PATH / img_hash) as image:
            image.load()  # force full decode so broken data is caught here
            return self._resize(image, size)

    def _store(self, data: bytes, size: ImageSize | None) -> tuple[ImageHash, Image]:
        with Image_module.open(io.BytesIO(data)) as image:
            image.load()
            # NOTE: the original data is stored as is, regardless of the extension
            img_hash = ImageHash(f"{hashlib.sha256(data).hexdigest()}.png")
            path = CACHE_PATH / img_hash
            with self._store_lock:
                # different URLs can lead to the same image, while broken files need replacing
                if not path.exists() or path.read_bytes() != data:
                    path.write_bytes(data)
            return img_hash, self._resize(image, size)

    async def _download(self, url: URLType) -> bytes | None:
        for delay in self.RETRY_DELAYS:
            await asyncio.sleep(delay)
            try:
                async with self._semaphore:
                    return await self._twitch.fetch_image(url)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                logger.info(f"Image download failed: {url}: {exc!r}")
        return None

    def placeholder(self, size: ImageSize) -> PhotoImage:
        if size not in self._placeholders:
            self._placeholders[size] = PhotoImage(
                master=self._root, image=Image_module.new("RGBA", size, (0, 0, 0, 0))
            )
        return self._placeholders[size]

    async def get(self, url: URLType, size: ImageSize | None = None) -> PhotoImage:
        """
        Returns the image from the given URL, downloading it if necessary.

        If the image isn't available, an empty placeholder is returned instead.
        The placeholder isn't cached, so the next call tries to download the image again.
        """
        lock = self._locks.setdefault(url, asyncio.Lock())
        async with lock:
            image: Image | None = None
            if url in self._hashes:
                img_hash = self._hashes[url]["hash"]
                self._hashes[url]["expires"] = self._new_expires()
                self._altered = True
                if size is not None and (img_hash, size) in self._photos:
                    return self._photos[img_hash, size]
                try:
                    image = await asyncio.to_thread(self._read, img_hash, size)
                except IMAGE_ERRORS:
                    # missing or broken file, download it again
                    pass
            if image is None:
                data = await self._download(url)
                if data is not None:
                    try:
                        img_hash, image = await asyncio.to_thread(self._store, data, size)
                    except IMAGE_ERRORS as exc:
                        logger.info(f"Image can't be used: {url}: {exc!r}")
                if image is None:
                    return self.placeholder(size or (10, 10))
                self._hashes[url] = {
                    "hash": img_hash,
                    "expires": self._new_expires()
                }
                self._altered = True
        photo_key = (img_hash, image.size)
        # different URLs can lead to the same image
        if photo_key not in self._photos:
            self._photos[photo_key] = PhotoImage(master=self._root, image=image)
        return self._photos[photo_key]
