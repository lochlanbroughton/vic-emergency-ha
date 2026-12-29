"""The integration inside Home Assistant."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.vic_emergency.const import DISTRICTS_URL, DOMAIN, EVENTS_URL
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant

from .conftest import NOW, PLACE, districts, feed, fire, point, square, warning


@pytest.fixture(autouse=True)
def _time(freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOW)


async def add(hass: HomeAssistant, title: str = "Home") -> MockConfigEntry:
    """Set up a place."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=title,
        data={**PLACE, "radius": 20.0, "district": "West"},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def later(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: float
) -> None:
    """Let time pass, with the feed fetched on the way."""
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def state(hass: HomeAssistant, entity: str) -> str:
    """The state of one of Home's entities."""
    return hass.states.get(entity.replace(".", ".home_")).state


async def test_a_quiet_day(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(EVENTS_URL, text=feed())
    entry = await add(hass)
    assert state(hass, "sensor.warning") == "no_warning"
    assert state(hass, "sensor.warning_nearby") == "no_warning"
    assert state(hass, "sensor.fires_nearby") == "0"
    assert state(hass, "sensor.nearest_fire") == "unknown"
    assert state(hass, "sensor.fire_danger_today") == "catastrophic"
    assert state(hass, "sensor.heat_health_alert") == "Not Declared"
    assert state(hass, "sensor.thunderstorm_asthma_risk") == "Minor"
    assert state(hass, "binary_sensor.weather_warning") == "off"
    assert state(hass, "binary_sensor.total_fire_ban_today") == "on"
    assert state(hass, "binary_sensor.feed") == "off"
    # Words it doesn't know are unknown, never "no ban".
    assert state(hass, "binary_sensor.total_fire_ban_tomorrow") == "unknown"
    assert state(hass, "sensor.fire_danger_tomorrow") == "unknown"
    tomorrow = hass.states.get("sensor.home_fire_danger_tomorrow")
    assert tomorrow.attributes["published"] == "SOMETHING NEW"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_a_warning_arrives_and_rises(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.get(EVENTS_URL, text=feed())
    await add(hass)
    for level, expected in (
        ("Advice", "advice"),
        ("Emergency Warning", "emergency_warning"),
    ):
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            EVENTS_URL,
            text=feed(
                warning(7, level, square(143, -37, 0.1), action="Leave Now"),
                warning(8, "Watch and Act", None),
                fire(9, point(143.1, -37)),
            ),
        )
        await later(hass, freezer, 2.1)
        assert state(hass, "sensor.warning") == expected
    here = hass.states.get("sensor.home_warning").attributes
    assert here["title"] == "Emergency Warning: Bushfire, Sampletown"
    assert here["action"] == "Leave Now"
    assert here["count"] == 1
    assert [w["id"] for w in here["without_location"]] == ["8"]
    assert state(hass, "sensor.nearest_fire") == "8.9"


async def test_a_failure_is_never_no_warnings(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.get(EVENTS_URL, text=feed(warning(7, "Advice", square(143, -37, 1))))
    await add(hass)
    aioclient_mock.clear_requests()
    aioclient_mock.get(EVENTS_URL, status=503)
    await later(hass, freezer, 3)
    # The last copy stands in, and the feed's own sensor says so.
    assert state(hass, "sensor.warning") == "advice"
    assert state(hass, "binary_sensor.feed") == "on"
    await later(hass, freezer, 30)
    assert state(hass, "sensor.warning") == "unavailable"
    assert state(hass, "binary_sensor.total_fire_ban_today") == "unavailable"
    assert state(hass, "binary_sensor.feed") == "on"

    aioclient_mock.clear_requests()
    aioclient_mock.get(EVENTS_URL, text=feed(published=NOW + timedelta(minutes=33)))
    await later(hass, freezer, 3)
    assert state(hass, "sensor.warning") == "no_warning"
    assert state(hass, "binary_sensor.feed") == "off"


async def test_a_feed_that_stops_changing(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.get(EVENTS_URL, text=feed())
    await add(hass)
    await later(hass, freezer, 20)
    assert state(hass, "sensor.warning") == "no_warning"
    await later(hass, freezer, 11)
    assert state(hass, "sensor.warning") == "unavailable"


async def test_the_day_changes_at_midnight_in_melbourne(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.get(EVENTS_URL, text=feed(published=None))
    freezer.move_to("2026-01-09T12:58:00Z")
    await add(hass)
    assert state(hass, "binary_sensor.total_fire_ban_today") == "on"
    await later(hass, freezer, 3)
    assert state(hass, "binary_sensor.total_fire_ban_today") == "unknown"


async def test_waits_for_the_feed_at_startup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(EVENTS_URL, exc=TimeoutError)
    entry = await add(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_places_share_the_feed(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.get(EVENTS_URL, text=feed())
    first = await add(hass)
    second = await add(hass, "Beach")
    aioclient_mock.mock_calls.clear()
    await later(hass, freezer, 2.1)
    assert len(aioclient_mock.mock_calls) == 1
    # Nothing is fetched once no place is left.
    await hass.config_entries.async_unload(first.entry_id)
    await hass.config_entries.async_unload(second.entry_id)
    await later(hass, freezer, 5)
    assert len(aioclient_mock.mock_calls) == 1


async def test_adding_and_moving_a_place(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(EVENTS_URL, text=feed())
    aioclient_mock.get(DISTRICTS_URL, status=500)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    async def answer(latitude: float, longitude: float, metres: float, **more: str):
        location = {"latitude": latitude, "longitude": longitude, "radius": metres}
        return await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"location": location, **more}
        )

    result = await answer(-37, 143, 15000, name="Home")
    assert result["errors"] == {"base": "cannot_connect"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(EVENTS_URL, text=feed())
    aioclient_mock.get(DISTRICTS_URL, text=districts())
    result = await answer(-34, 143, 15000, name="Home")
    assert result["errors"] == {"base": "not_in_victoria"}
    result = await answer(-37, 143, 100, name="Home")
    assert result["errors"] == {"base": "radius"}
    result = await answer(-37, 143, 15000, name="Home")
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.data == {**PLACE, "radius": 15.0, "district": "West"}
    # Where the place is never leaves Home Assistant.
    assert {str(call[1]) for call in aioclient_mock.mock_calls} == {
        EVENTS_URL,
        DISTRICTS_URL,
    }

    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await answer(-37, 145, 30000)
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["district"] == "East"
    assert state(hass, "sensor.fire_danger_today") == "high"
