"""Warnings, fires and fire danger for a place."""

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import Place, VicEmergencyConfigEntry
from .entity import PlaceDescription, PlaceEntity, forecast, listed
from .feed import Level, Placed

PARALLEL_UPDATES = 0

NO_WARNING = "no_warning"
RATINGS = ["no_rating", "moderate", "high", "extreme", "catastrophic"]


@dataclass(frozen=True, kw_only=True)
class PlaceSensorDescription(PlaceDescription, SensorEntityDescription):
    """A sensor about a place."""


def _highest(warnings: list[Placed]) -> str:
    return (warnings[0].event.level or NO_WARNING) if warnings else NO_WARNING


def _warnings(place: Place, warnings: list[Placed]) -> dict[str, Any]:
    first = warnings[0].event if warnings else None
    return {
        # The most serious one, for a notification to use as it is.
        "title": first.title if first else None,
        "action": first.action if first else None,
        "url": first.url if first else None,
        "count": len(warnings),
        "warnings": listed(warnings),
        # These may or may not be for this place: there's no telling.
        "without_location": listed(place.view.unplaced),
    }


def _rating(place: Place, days: int) -> str | None:
    if (day := forecast(place, days)) is None:
        return None
    rating = day.fire_danger.get(place.district, "").lower().replace(" ", "_")
    return rating if rating in RATINGS else None


def _rating_details(place: Place, days: int) -> dict[str, Any]:
    day = forecast(place, days)
    return {
        "district": place.district,
        # Word for word, in case it's one that isn't known here.
        "published": day.fire_danger.get(place.district) if day else None,
    }


def _nearest_fire(place: Place) -> float | None:
    fires = place.view.fires
    return round(fires[0].where.km, 1) if fires and fires[0].where else None


SENSORS = [
    PlaceSensorDescription(
        key="warning",
        device_class=SensorDeviceClass.ENUM,
        options=[NO_WARNING, *Level],
        value=lambda place: _highest(place.view.here),
        attributes=lambda place: _warnings(place, place.view.here),
    ),
    PlaceSensorDescription(
        key="warning_nearby",
        device_class=SensorDeviceClass.ENUM,
        options=[NO_WARNING, *Level],
        value=lambda place: _highest(place.view.nearby),
        attributes=lambda place: {
            "radius_km": place.radius_km,
            **_warnings(place, place.view.nearby),
        },
    ),
    PlaceSensorDescription(
        key="fires_nearby",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda place: len(place.view.fires),
        attributes=lambda place: {
            "radius_km": place.radius_km,
            "fires": listed(place.view.fires),
        },
    ),
    PlaceSensorDescription(
        key="nearest_fire",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        value=_nearest_fire,
    ),
    PlaceSensorDescription(
        key="fire_danger_today",
        device_class=SensorDeviceClass.ENUM,
        options=RATINGS,
        value=lambda place: _rating(place, 0),
        attributes=lambda place: _rating_details(place, 0),
    ),
    PlaceSensorDescription(
        key="fire_danger_tomorrow",
        device_class=SensorDeviceClass.ENUM,
        options=RATINGS,
        value=lambda place: _rating(place, 1),
        attributes=lambda place: _rating_details(place, 1),
    ),
    # As published: not every value these can have is known.
    PlaceSensorDescription(
        key="heat_health_alert",
        value=lambda place: (
            day.heat.get(place.district) if (day := forecast(place, 0)) else None
        ),
    ),
    PlaceSensorDescription(
        key="thunderstorm_asthma",
        value=lambda place: (
            day.asthma.get(place.district) if (day := forecast(place, 0)) else None
        ),
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VicEmergencyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a place's sensors."""
    async_add_entities(PlaceSensor(entry, description) for description in SENSORS)


class PlaceSensor(PlaceEntity, SensorEntity):
    """A sensor about a place."""

    entity_description: PlaceSensorDescription

    @property
    def native_value(self) -> Any:
        """What the feed says now."""
        return self.entity_description.value(self.place)
