"""Made-up feeds to test with. No real people's addresses in here."""

from datetime import UTC, datetime
import json
from typing import Any

import pytest

# A Friday in January, 5pm in Melbourne.
NOW = datetime(2026, 1, 9, 6, 0, tzinfo=UTC)
PLACE = {"latitude": -37.0, "longitude": 143.0}


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration."""


def square(longitude: float, latitude: float, half: float) -> dict[str, Any]:
    """An area, `half` degrees each way."""
    w, e, s, n = (
        longitude - half,
        longitude + half,
        latitude - half,
        latitude + half,
    )
    ring = [[w, s], [e, s], [e, n], [w, n], [w, s]]
    return {"type": "Polygon", "coordinates": [ring]}


def point(longitude: float, latitude: float) -> dict[str, Any]:
    """A place."""
    return {"type": "Point", "coordinates": [longitude, latitude]}


def feature(geometry: Any, **properties: Any) -> dict[str, Any]:
    """An entry in the feed."""
    return {"type": "Feature", "geometry": geometry, "properties": properties}


def warning(
    number: int, level: str, geometry: Any, **properties: Any
) -> dict[str, Any]:
    """A warning, as VicEmergency lists it."""
    return feature(
        geometry,
        **{
            "feedType": "warning",
            "sourceFeed": "cop-cap",
            "id": str(number),
            "category1": level,
            "category2": "Fire",
            "sourceTitle": level,
            "location": "Sampletown",
            "statewide": "N",
            "updated": "2026-01-09T16:30:00+11:00",
            "cap": {"event": "Bushfire", "contact": "someone@example.com"},
            **properties,
        },
    )


def fire(number: int, geometry: Any, **properties: Any) -> dict[str, Any]:
    """A fire, as VicEmergency lists it."""
    return feature(
        geometry,
        **{
            "feedType": "incident",
            "id": number,
            "category1": "Fire",
            "category2": "Bushfire",
            "status": "Responding",
            "sourceTitle": "Sample Rd",
            **properties,
        },
    )


FORECASTS = [
    {
        # Midnight in Melbourne.
        "date": "2026-01-08T13:00:00.000Z",
        "fdr": {"West": "CATASTROPHIC", "East": "HIGH"},
        "tfb": {"West": "YES - TOTAL FIRE BAN IN FORCE", "East": "NO - MAY APPLY"},
        "heat": {"West": "Not Declared"},
        "asthma": {"West": "Minor"},
    },
    {
        "date": "2026-01-09T13:00:00.000Z",
        "fdr": {"West": "SOMETHING NEW", "East": "NO RATING"},
        "tfb": {"West": "PENDING", "East": "NO - MAY APPLY"},
        "heat": {},
        "asthma": {},
    },
]
FAR_AWAY = fire(1, point(149, -37))


def feed(*features: Any, published: datetime | None = NOW, **top: Any) -> str:
    """The feed, with something far away so that it's never empty."""
    properties = {"conditions": {"forecasts": FORECASTS}, **top}
    if published:
        properties["lastUpdated"] = published.isoformat()
    return json.dumps(
        {
            "type": "FeatureCollection",
            "properties": properties,
            "features": [FAR_AWAY, *features],
        }
    )


def districts() -> str:
    """Two fire districts, side by side."""
    return json.dumps(
        {
            "features": [
                # A ban covers several, so its outline isn't one district's.
                feature(square(145, -37, 9), id="tfb/West/x", location="West, East"),
                feature(square(143, -37, 1), id="fdr/West/x", location="West"),
                feature(square(145, -37, 1), id="fdr/East/x", location="East"),
            ]
        }
    )
