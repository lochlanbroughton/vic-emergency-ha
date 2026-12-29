"""Weather warnings and total fire bans for a place, and whether the feed works."""

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import Place, VicEmergencyConfigEntry
from .entity import PlaceDescription, PlaceEntity, forecast, listed

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PlaceBinarySensorDescription(PlaceDescription, BinarySensorEntityDescription):
    """A yes or no about a place."""


def _published_ban(place: Place, days: int) -> str | None:
    day = forecast(place, days)
    return day.fire_ban.get(place.district) if day else None


def _ban(place: Place, days: int) -> bool | None:
    """Whether there's a ban. None is not known, which isn't the same as no ban."""
    words = (_published_ban(place, days) or "").lower().split()
    return {"yes": True, "no": False}.get(words[0]) if words else None


def _ban_details(place: Place, days: int) -> dict[str, Any]:
    return {"district": place.district, "published": _published_ban(place, days)}


SENSORS = [
    PlaceBinarySensorDescription(
        key="weather_warning",
        device_class=BinarySensorDeviceClass.SAFETY,
        value=lambda place: bool(place.view.weather),
        attributes=lambda place: {"warnings": listed(place.view.weather)},
    ),
    PlaceBinarySensorDescription(
        key="fire_ban_today",
        value=lambda place: _ban(place, 0),
        attributes=lambda place: _ban_details(place, 0),
    ),
    PlaceBinarySensorDescription(
        key="fire_ban_tomorrow",
        value=lambda place: _ban(place, 1),
        attributes=lambda place: _ban_details(place, 1),
    ),
]

FEED_PROBLEM = PlaceBinarySensorDescription(
    key="feed_problem",
    device_class=BinarySensorDeviceClass.PROBLEM,
    entity_category=EntityCategory.DIAGNOSTIC,
    value=lambda place: (
        not place.coordinator.last_update_success
        or place.coordinator.data.stale
        or place.coordinator.data.feed.unreadable > 0
    ),
    attributes=lambda place: {
        "unreadable_entries": place.coordinator.data.feed.unreadable
    },
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VicEmergencyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a place's yes or no sensors."""
    async_add_entities(
        [
            *(PlaceBinarySensor(entry, description) for description in SENSORS),
            FeedProblem(entry, FEED_PROBLEM),
        ]
    )


class PlaceBinarySensor(PlaceEntity, BinarySensorEntity):
    """A yes or no about a place."""

    entity_description: PlaceBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        """What the feed says now."""
        return self.entity_description.value(self.place)


class FeedProblem(PlaceBinarySensor):
    """Whether the feed can be read. It still answers when nothing else does."""

    @property
    def available(self) -> bool:
        """Always, because this is how to tell why the others aren't."""
        return True
