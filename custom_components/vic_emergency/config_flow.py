"""Choose a place to watch, and how far around it to look."""

from typing import Any

from aiohttp import ClientError
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LOCATION,
    CONF_LONGITUDE,
    CONF_NAME,
    CONF_RADIUS,
)
from homeassistant.helpers.selector import (
    LocationSelector,
    LocationSelectorConfig,
    TextSelector,
)

from .const import (
    CONF_DISTRICT,
    DEFAULT_RADIUS_KM,
    DISTRICTS_URL,
    DOMAIN,
    MAX_RADIUS_KM,
)
from .coordinator import fetch
from .feed import find_district

LOCATION = LocationSelector(LocationSelectorConfig(radius=True, icon="mdi:home-alert"))


class VicEmergencyFlow(ConfigFlow, domain=DOMAIN):
    """One entry per place."""

    VERSION = 1

    async def _place(
        self, location: dict[str, float], errors: dict[str, str]
    ) -> dict[str, Any]:
        """What to keep about a place, with its fire district looked up.

        The whole outline of every district is downloaded and compared here, so
        VicEmergency is never told where the place is.
        """
        latitude, longitude = location[CONF_LATITUDE], location[CONF_LONGITUDE]
        radius = location.get(CONF_RADIUS, DEFAULT_RADIUS_KM * 1000) / 1000
        if not 1 <= radius <= MAX_RADIUS_KM:
            errors["base"] = "radius"
            return {}
        try:
            text = await fetch(self.hass, DISTRICTS_URL)
            district = await self.hass.async_add_executor_job(
                find_district, text, latitude, longitude
            )
        except ClientError, TimeoutError, ValueError:
            errors["base"] = "cannot_connect"
            return {}
        if district is None:
            errors["base"] = "not_in_victoria"
            return {}
        return {
            CONF_LATITUDE: latitude,
            CONF_LONGITUDE: longitude,
            CONF_RADIUS: round(radius, 1),
            CONF_DISTRICT: district,
        }

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a place."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = await self._place(user_input[CONF_LOCATION], errors)
            if not errors:
                return self.async_create_entry(title=user_input[CONF_NAME], data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_NAME): TextSelector(),
                        vol.Required(CONF_LOCATION): LOCATION,
                    }
                ),
                user_input
                or {
                    CONF_NAME: "VicEmergency",
                    CONF_LOCATION: {
                        CONF_LATITUDE: self.hass.config.latitude,
                        CONF_LONGITUDE: self.hass.config.longitude,
                        CONF_RADIUS: DEFAULT_RADIUS_KM * 1000,
                    },
                },
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Move a place, or look further around it."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = await self._place(user_input[CONF_LOCATION], errors)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_LOCATION): LOCATION}),
                user_input
                or {
                    CONF_LOCATION: {
                        CONF_LATITUDE: entry.data[CONF_LATITUDE],
                        CONF_LONGITUDE: entry.data[CONF_LONGITUDE],
                        CONF_RADIUS: entry.data[CONF_RADIUS] * 1000,
                    }
                },
            ),
            errors=errors,
        )
