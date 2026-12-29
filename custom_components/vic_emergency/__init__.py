"""Warnings, fires and fire danger from VicEmergency, for places in Victoria.

Unofficial, and an extra: keep the VicEmergency app on your phone.
"""

from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_RADIUS, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_DISTRICT
from .coordinator import FEED, FeedCoordinator, Place, VicEmergencyConfigEntry

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant, entry: VicEmergencyConfigEntry
) -> bool:
    """Start watching a place."""
    if (coordinator := hass.data.get(FEED)) is None:
        coordinator = hass.data[FEED] = FeedCoordinator(hass)
    await coordinator.async_refresh()
    if not coordinator.last_update_success:
        raise ConfigEntryNotReady(str(coordinator.last_exception))

    entry.runtime_data = Place(
        coordinator,
        latitude=entry.data[CONF_LATITUDE],
        longitude=entry.data[CONF_LONGITUDE],
        radius_km=entry.data[CONF_RADIUS],
        district=entry.data[CONF_DISTRICT],
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: VicEmergencyConfigEntry
) -> bool:
    """Stop watching it. The feed is only fetched while something is."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
