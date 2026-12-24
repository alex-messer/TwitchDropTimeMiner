"""
What the web interface gets to know, and how it's kept up to date.

Everything that leaves the application is listed here field by field. Never pass whole objects
through, so that no token, cookie or password can end up in the interface by accident.
The types in frontend/src/lib/protocol.ts have to match.
"""
from __future__ import annotations

import json
import hashlib
import logging
from datetime import datetime, timezone
from typing import Any, Literal, TypedDict, TYPE_CHECKING

from yarl import URL

from constants import JsonType
from notifications import NotificationSettings, is_website

if TYPE_CHECKING:
    from pathlib import Path
    from collections import abc

    from channel import Channel
    from settings import Settings
    from followers import FollowedChannel
    from inventory import DropsCampaign, TimedDrop


logger = logging.getLogger("TwitchDrops")

# has to be increased with every incompatible change
SCHEMA_VERSION = 1
LOG_LINES = 500
MASK = "***"

Item = JsonType
Collection = Literal["channels", "campaigns", "followers", "websockets", "log"]
COLLECTIONS: tuple[Collection, ...] = ("channels", "campaigns", "followers", "websockets", "log")


class Update(TypedDict, total=False):
    kind: Literal["set", "put", "remove", "clear"]
    section: str
    id: str
    value: Any


def _epoch_ms(stamp: datetime) -> int:
    return round(stamp.timestamp() * 1000)


def image_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:32]


def _logo_id(url: str | None) -> str:
    return image_id(url) if url is not None else ""


def channel_item(channel: Channel) -> Item:
    if channel.online:
        status = "online"
    elif channel.pending_online:
        status = "pending"
    else:
        status = "offline"
    return {
        "id": channel.iid,
        "name": channel.name,
        "logo": _logo_id(channel.logo_url),
        "status": status,
        "game": str(channel.game or ""),
        "viewers": channel.viewers,
        "drops": channel.drops_enabled,
        "acl": channel.acl_based,
    }


def drop_item(drop: TimedDrop) -> Item:
    return {
        "id": drop.id,
        "rewards": [
            {"name": benefit.name, "image": image_id(benefit.image_url)}
            for benefit in drop.benefits
        ],
        "minutes": drop.current_minutes,
        "required_minutes": drop.required_minutes,
        "claimed": drop.is_claimed,
        "claimable": drop.can_claim,
        "starts_at": _epoch_ms(drop.starts_at),
        "ends_at": _epoch_ms(drop.ends_at),
    }


def campaign_item(campaign: DropsCampaign) -> Item:
    return {
        "id": campaign.id,
        "name": campaign.name,
        "game": campaign.game.name,
        "image": image_id(campaign.image_url),
        "link_url": campaign.link_url,
        "eligible": campaign.eligible,
        "valid": campaign._valid,
        "starts_at": _epoch_ms(campaign.starts_at),
        "ends_at": _epoch_ms(campaign.ends_at),
        "channels": [channel.name for channel in campaign.allowed_channels],
        "drops": [drop_item(drop) for drop in campaign.drops],
    }


def campaign_images(campaign: DropsCampaign) -> dict[str, str]:
    urls = [campaign.image_url]
    urls.extend(benefit.image_url for drop in campaign.drops for benefit in drop.benefits)
    return {image_id(url): str(url) for url in urls}


def current_drop_item(drop: TimedDrop, seconds: int, counting: bool) -> Item:
    campaign = drop.campaign
    return {
        "id": drop.id,
        "campaign_id": campaign.id,
        "campaign": campaign.name,
        "game": campaign.game.name,
        "rewards": drop_item(drop)["rewards"],
        "progress": drop.progress,
        "remaining_minutes": drop.remaining_minutes,
        "campaign_progress": campaign.progress,
        "campaign_remaining_minutes": campaign.remaining_minutes,
        "claimed_drops": campaign.claimed_drops,
        "total_drops": campaign.total_drops,
        "seconds": seconds,
        "counting": counting,
    }


def follower_item(channel: FollowedChannel) -> Item:
    return {
        "id": channel.login,
        "name": channel.name,
        "logo": _logo_id(channel.logo_url),
        "url": channel.url,
        "game": channel.game,
        "viewers": channel.viewers,
        "title": channel.title,
        "points": channel.points,
        "change": channel.change,
        "earned": channel.earned,
        "claimed": channel.claimed,
        "streak": channel.streak,
        "changed": channel.changed,
    }


def mask_proxy(proxy: URL) -> str:
    if proxy.password:
        proxy = proxy.with_password(MASK)
    return str(proxy)


def unmask_proxy(raw_url: str, current: URL) -> str:
    """
    Puts the real password back, as long as the rest of the proxy address wasn't changed.
    """
    if current.password and raw_url == mask_proxy(current):
        return str(current)
    return raw_url


def _mask_webhook(address: str) -> str:
    if not address:
        return ""
    # everyone who knows the rest of the address can use it
    return f"{URL(address).origin()}/{MASK}" if is_website(address) else MASK


def notifications_item(config: NotificationSettings) -> NotificationSettings:
    return {
        "webhook_url": _mask_webhook(config["webhook_url"]),
        "webhook_events": config["webhook_events"],
        "smtp_host": config["smtp_host"],
        "smtp_port": config["smtp_port"],
        "smtp_user": config["smtp_user"],
        "smtp_password": MASK if config["smtp_password"] else "",
        "smtp_from": config["smtp_from"],
        "smtp_to": config["smtp_to"],
        "email_events": config["email_events"],
    }


def unmask_notifications(
    new: NotificationSettings, current: NotificationSettings
) -> NotificationSettings:
    """
    Puts the real webhook address and password back, if they weren't changed.
    The password is dropped if it would be sent to a different server.
    """
    result = new.copy()
    if new["webhook_url"] == _mask_webhook(current["webhook_url"]):
        result["webhook_url"] = current["webhook_url"]
    if new["smtp_password"] == MASK:
        is_same_server = new["smtp_host"] == current["smtp_host"]
        result["smtp_password"] = current["smtp_password"] if is_same_server else ""
    return result


def settings_item(settings: Settings, *, autostart: bool) -> Item:
    return {
        "language": settings.language,
        "web_dark_mode": settings.web_dark_mode,
        "auto_restart": settings.auto_restart,
        "autostart": autostart,
        "autostart_tray": settings.autostart_tray,
        "tray_notifications": settings.tray_notifications,
        "autoclaim_points": settings.autoclaim_points,
        "extend_streaks": settings.extend_streaks,
        "enable_badges_emotes": settings.enable_badges_emotes,
        "available_drops_check": settings.available_drops_check,
        "priority_mode": settings.priority_mode.name.lower(),
        "priority": list(settings.priority),
        "exclude": sorted(settings.exclude),
        "proxy": mask_proxy(settings.proxy),
        "notifications": notifications_item(settings.notifications),
    }


class Store:
    """
    The current state, and the updates to it that weren't sent out yet.

    Updates that got replaced by a newer one before being sent out are dropped.
    """

    def __init__(self, on_update: abc.Callable[[], None]) -> None:
        self._on_update = on_update
        self._values: dict[str, Any] = {}
        self._items: dict[Collection, dict[str, Item]] = {name: {} for name in COLLECTIONS}
        self._pending: dict[tuple[str, str], Update] = {}
        self._log_count = 0

    def full(self) -> JsonType:
        """
        Everything there is, with the collections as lists to keep their order.
        """
        return {
            "schema": SCHEMA_VERSION,
            **self._values,
            **{name: list(items.values()) for name, items in self._items.items()},
        }

    def take_updates(self) -> list[Update]:
        updates = list(self._pending.values())
        self._pending.clear()
        return updates

    def get(self, section: str) -> Any:
        return self._values[section]

    def items(self, section: Collection) -> list[Item]:
        return list(self._items[section].values())

    def _add(self, key: tuple[str, str], update: Update) -> None:
        self._pending.pop(key, None)
        self._pending[key] = update
        self._on_update()

    def set(self, section: str, value: Any, *, silent: bool = False) -> None:
        """
        Silent changes are only seen by the interfaces that connect afterwards.
        """
        self._values[section] = value
        if not silent:
            self._add((section, ""), {"kind": "set", "section": section, "value": value})

    def put(self, section: Collection, item: Item) -> None:
        item_id = item["id"]
        self._items[section][item_id] = item
        self._add((section, item_id), {"kind": "put", "section": section, "value": item})

    def remove(self, section: Collection, item_id: str) -> None:
        if self._items[section].pop(item_id, None) is not None:
            self._add((section, item_id), {"kind": "remove", "section": section, "id": item_id})

    def clear(self, section: Collection) -> None:
        self._items[section].clear()
        for key in [key for key in self._pending if key[0] == section]:
            del self._pending[key]
        self._add((section, ""), {"kind": "clear", "section": section})

    def log(self, message: str) -> None:
        self._log_count += 1
        lines = self._items["log"]
        self.put("log", {
            "id": str(self._log_count),
            "time": _epoch_ms(datetime.now(timezone.utc)),
            "text": message,
        })
        while len(lines) > LOG_LINES:
            del lines[next(iter(lines))]


class Snapshot(TypedDict):
    schema: int
    images: dict[str, str]
    campaigns: list[Item]


def load_snapshot(path: Path) -> Snapshot | None:
    """
    Loads the campaigns of the previous run. A file that can't be used is ignored.
    """
    try:
        snapshot = json.loads(path.read_text(encoding="utf8"))
        if snapshot["schema"] != SCHEMA_VERSION:
            return None
        return {
            "schema": SCHEMA_VERSION,
            "images": dict(snapshot["images"]),
            "campaigns": [dict(item) for item in snapshot["campaigns"] if "id" in item],
        }
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning(f"The last state can't be used: {exc!r}")
        return None
