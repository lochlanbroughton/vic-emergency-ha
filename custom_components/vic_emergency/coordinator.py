"""Fetch the feed, once for every place that's set up."""

from dataclasses import dataclass, replace
from datetime import datetime
import logging

from aiohttp import ClientError, ClientTimeout

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, EVENTS_URL, STALE_LIMIT, TIMEOUT, UPDATE_INTERVAL
from .feed import Feed, View, look_from, parse_feed

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Copy:
    """The feed as last read."""

    feed: Feed
    # When it was read, or last changed at the source if that's earlier.
    as_of: datetime
    # The latest try failed, so this is an earlier copy.
    stale: bool = False


async def fetch(hass: HomeAssistant, url: str) -> str:
    """Download one of the feed's files."""
    session = async_get_clientsession(hass)
    async with session.get(url, timeout=ClientTimeout(total=TIMEOUT)) as response:
        response.raise_for_status()
        return await response.text(encoding="utf-8")


class FeedCoordinator(DataUpdateCoordinator[Copy]):
    """Keeps the feed up to date.

    A failure is never "no warnings". The last good copy stands in for a while, marked
    stale, and then the entities become unavailable.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Set up, without an entry of its own: every place shares it."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=None,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )

    async def _async_update_data(self) -> Copy:
        try:
            text = await fetch(self.hass, EVENTS_URL)
            feed = await self.hass.async_add_executor_job(parse_feed, text)
            now = dt_util.utcnow()
            copy = Copy(feed, min(now, feed.published or now))
            if now - copy.as_of > STALE_LIMIT:
                raise ValueError(f"the feed hasn't changed since {copy.as_of}")
        except (ClientError, TimeoutError, ValueError) as error:
            last: Copy | None = self.data
            if last is not None and dt_util.utcnow() - last.as_of <= STALE_LIMIT:
                _LOGGER.debug("Using the last copy of the feed: %r", error)
                return replace(last, stale=True)
            raise UpdateFailed(
                f"Couldn't read the VicEmergency feed: {error!r}"
            ) from error
        return copy


FEED: HassKey[FeedCoordinator] = HassKey(DOMAIN)


@dataclass
class Place:
    """One place to watch, and what the feed says about it."""

    coordinator: FeedCoordinator
    latitude: float
    longitude: float
    radius_km: float
    district: str
    _seen: tuple[Feed, View] | None = None

    @property
    def view(self) -> View:
        """Worked out once for each new copy of the feed."""
        feed = self.coordinator.data.feed
        if self._seen is None or self._seen[0] is not feed:
            self._seen = (
                feed,
                look_from(feed, self.latitude, self.longitude, self.radius_km),
            )
        return self._seen[1]


type VicEmergencyConfigEntry = ConfigEntry[Place]
