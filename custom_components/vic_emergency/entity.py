"""What every entity here has in common."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MAX_LISTED, OFFICIAL_SITE
from .coordinator import FeedCoordinator, Place, VicEmergencyConfigEntry
from .feed import MELBOURNE, Forecast, Placed


@dataclass(frozen=True, kw_only=True)
class PlaceDescription(EntityDescription):
    """An entity that reads something about a place."""

    value: Callable[[Place], Any]
    attributes: Callable[[Place], dict[str, Any]] | None = None


def forecast(place: Place, days: int) -> Forecast | None:
    """The conditions for today (0) or a later day, by Melbourne's calendar."""
    today = dt_util.now(MELBOURNE).date()
    return place.coordinator.data.feed.forecast(today + timedelta(days=days))


def listed(events: list[Placed]) -> list[dict[str, Any]]:
    """Events, as attributes."""
    return [
        {
            "id": event.id,
            "title": event.title,
            "level": event.level,
            "action": event.action,
            "location": event.location,
            "status": event.status,
            "size": event.size,
            "distance_km": round(placed.where.km, 1) if placed.where else None,
            "updated": event.updated,
            "url": event.url,
        }
        for placed in events[:MAX_LISTED]
        for event in (placed.event,)
    ]


class PlaceEntity(CoordinatorEntity[FeedCoordinator]):
    """Something about a place. Unavailable once the feed is too old to go by."""

    _attr_has_entity_name = True
    _attr_attribution = "Data from VicEmergency. Unofficial: check the official site."
    # Long, and only useful while they're current.
    _unrecorded_attributes = frozenset({"warnings", "without_location", "fires"})
    entity_description: PlaceDescription

    def __init__(
        self, entry: VicEmergencyConfigEntry, description: PlaceDescription
    ) -> None:
        """Set up."""
        self.place = entry.runtime_data
        super().__init__(self.place.coordinator)
        self.entity_description = description
        self._attr_translation_key = description.key
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=OFFICIAL_SITE,
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """The details behind the state."""
        read = self.entity_description.attributes
        return read(self.place) if read and self.coordinator.data else None
