"""Read the VicEmergency feed.

The format isn't documented (what's known is from the live feed on December 29, 2026), so
this is tolerant on purpose. Property names match in any case, and nothing is dropped
quietly: an entry that can't be read is counted, and a warning that has no readable
place is still reported. No Home Assistant code in here.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from html import unescape
import json
import re
from typing import Any
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from .const import OFFICIAL_SITE
from .geo import Shapes, Where, locate, read_geometry

MELBOURNE = ZoneInfo("Australia/Melbourne")


class Level(StrEnum):
    """How serious a warning is, least serious first."""

    COMMUNITY_INFORMATION = "community_information"
    ADVICE = "advice"
    WATCH_AND_ACT = "watch_and_act"
    # A warning of a level not seen before. Ranked high, so that it gets noticed.
    UNRECOGNISED = "unrecognised"
    EMERGENCY_WARNING = "emergency_warning"
    EVACUATION = "evacuation"


RANK = {level: rank for rank, level in enumerate(Level)}

LEVELS = {
    "emergency warning": Level.EMERGENCY_WARNING,
    "watch and act": Level.WATCH_AND_ACT,
    "watch & act": Level.WATCH_AND_ACT,
    "advice": Level.ADVICE,
    "evacuate now": Level.EVACUATION,
    "evacuate immediately": Level.EVACUATION,
    "recommendation to evacuate": Level.EVACUATION,
    "prepare to evacuate": Level.EVACUATION,
    "community update": Level.COMMUNITY_INFORMATION,
    "community information": Level.COMMUNITY_INFORMATION,
}

# Fire bans and ratings are also listed as if they were incidents.
CONDITIONS = {"total fire ban", "fire danger rating"}
FINISHED = {"complete", "safe", "patrolled"}


@dataclass(frozen=True)
class Event:
    """A warning or an incident."""

    id: str
    title: str
    url: str
    is_warning: bool
    # From the Bureau of Meteorology, which doesn't use VicEmergency's levels.
    is_weather: bool
    is_active_fire: bool
    level: Level | None
    action: str | None
    location: str | None
    status: str | None
    size: str | None
    updated: str | None
    statewide: bool
    shapes: Shapes | None


@dataclass(frozen=True)
class Forecast:
    """One day's conditions, each by fire district, as published."""

    day: date
    fire_danger: dict[str, str]
    fire_ban: dict[str, str]
    heat: dict[str, str]
    asthma: dict[str, str]


@dataclass(frozen=True)
class Feed:
    """The whole feed."""

    events: list[Event]
    unreadable: int
    published: datetime | None
    forecasts: list[Forecast]

    def forecast(self, day: date) -> Forecast | None:
        """The conditions for a day, or None if the feed doesn't have it."""
        return next((f for f in self.forecasts if f.day == day), None)


@dataclass(frozen=True)
class Placed:
    """An event, and where a place is compared with it. None if that can't be told."""

    event: Event
    where: Where | None


@dataclass(frozen=True)
class View:
    """What the feed says about one place. The most serious or nearest come first."""

    # Warnings whose area covers the place, and those within the distance (the
    # first are in the second too).
    here: list[Placed] = field(default_factory=list)
    nearby: list[Placed] = field(default_factory=list)
    # Warnings that may or may not cover the place.
    unplaced: list[Placed] = field(default_factory=list)
    weather: list[Placed] = field(default_factory=list)
    fires: list[Placed] = field(default_factory=list)


def clean(value: str) -> str:
    """Tidy text: no HTML entities, control characters or doubled spaces."""
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", unescape(value))
    return re.sub(r"\s+", " ", text).strip()


def _text(properties: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = properties.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        if isinstance(value, str) and (text := clean(value)):
            return text
    return None


def _level(text: str | None) -> Level | None:
    return LEVELS.get(re.sub(r"[\s_-]+", " ", text.lower()).strip()) if text else None


def _time(text: Any) -> datetime | None:
    """A time that says its zone. Guessing one could make old news look fresh."""
    if not isinstance(text, str):
        return None
    try:
        # Some have more decimals than Python reads.
        time = datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", text.strip()))
    except ValueError:
        return None
    return time if time.tzinfo else None


def _official_url(text: str | None) -> str:
    """Pass on links to Victorian Government and Bureau of Meteorology sites only."""
    if not text:
        return OFFICIAL_SITE
    try:
        url = urlsplit(urljoin(OFFICIAL_SITE, text))
        host = url.hostname or ""
    except ValueError:
        return OFFICIAL_SITE
    if url.scheme in ("http", "https") and host.endswith(
        (".vic.gov.au", ".bom.gov.au")
    ):
        return url._replace(scheme="https").geturl()
    return OFFICIAL_SITE


def _event(feature: Any) -> Event:
    if not isinstance(feature, dict) or not isinstance(
        raw := feature.get("properties"), dict
    ):
        raise ValueError("not a feature")
    p = {str(key).lower(): value for key, value in raw.items()}
    feed_type = (_text(p, "feedtype") or "").lower()
    category = _text(p, "category1")
    subcategory = _text(p, "category2")
    location = _text(p, "location")
    # State Emergency Service jobs arrive with the literal title "Undefined".
    title = next(
        (
            t
            for key in ("sourcetitle", "name")
            if (t := _text(p, key)) and t.lower() != "undefined"
        ),
        None,
    )
    if not (feed_type or category or title or location):
        raise ValueError("nothing recognisable")

    status = _text(p, "status")
    action = _text(p, "action")
    cap = p.get("cap") if isinstance(p.get("cap"), dict) else None
    level = _level(category)
    # The Bureau's warnings arrive as incidents.
    is_weather = level is None and (
        (category or "").lower() == "met" or (status or "").lower() == "warning"
    )
    # Anything that looks like a warning is one, even under a new type.
    is_warning = (
        "warning" in feed_type or level is not None or is_weather or cap is not None
    )
    if not is_warning or is_weather:
        level = None
    elif _level(action) is Level.EVACUATION:
        # A warning can keep its usual level while its action says to evacuate.
        level = Level.EVACUATION
    elif level is None:
        level = Level.UNRECOGNISED

    # A warning's own title is often only its level, so say what and where too.
    if title is None or (is_warning and _level(title)):
        hazard = cap.get("event") if cap else None
        what = clean(hazard) if isinstance(hazard, str) else subcategory or category
        title = ": ".join(filter(None, (title, what))) or "Event"
        if location:
            title = f"{title}, {location}"

    event_id = _text(p, "id", "sourceid") or _text(feature, "id") or title
    link = _text(p, "url", "link")
    if _text(p, "sourcefeed") == "cop-cap" and event_id.isdigit():
        url = f"{OFFICIAL_SITE}#!/warning/{event_id}/moreinfo"
    elif not is_warning and not link and re.fullmatch(r"[\w:.-]+", event_id):
        url = f"{OFFICIAL_SITE}#!/incident/{event_id}"
    else:
        url = _official_url(link)

    updated = next(
        (
            t
            for key in ("updated", "lastupdated", "created")
            if (t := _time(p.get(key)))
        ),
        None,
    )
    return Event(
        id=event_id,
        title=title,
        url=url,
        is_warning=is_warning,
        is_weather=is_weather,
        is_active_fire=not is_warning
        and (category or "").lower() == "fire"
        and (subcategory or "").lower() not in CONDITIONS
        and (status or "").lower() not in FINISHED,
        level=level,
        action=action,
        location=location,
        status=status,
        size=_text(p, "sizefmt", "size"),
        updated=updated.isoformat() if updated else None,
        statewide=(_text(p, "statewide") or "").lower() in ("y", "yes", "true")
        or p.get("statewide") is True,
        shapes=read_geometry(feature.get("geometry")),
    )


def _by_district(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        key: text
        for key, item in value.items()
        if isinstance(item, str) and (text := clean(item))
    }


def _forecasts(value: Any) -> list[Forecast]:
    days = value.get("forecasts") if isinstance(value, dict) else None
    return [
        Forecast(
            day=start.astimezone(MELBOURNE).date(),
            fire_danger=_by_district(day.get("fdr")),
            fire_ban=_by_district(day.get("tfb")),
            heat=_by_district(day.get("heat")),
            asthma=_by_district(day.get("asthma")),
        )
        for day in (days if isinstance(days, list) else [])
        if isinstance(day, dict) and (start := _time(day.get("date")))
    ]


def _features(text: str) -> tuple[dict[str, Any], list[Any]]:
    document = json.loads(text)
    if not isinstance(document, dict) or not isinstance(
        features := document.get("features"), list
    ):
        raise ValueError("this isn't the VicEmergency feed")
    return document, features


def parse_feed(text: str) -> Feed:
    """Read the feed. Raises ValueError if it isn't the feed at all."""
    document, features = _features(text)
    events: list[Event] = []
    unreadable = 0
    for feature in features:
        try:
            events.append(_event(feature))
        except ValueError:
            unreadable += 1
    if not events:
        # Even on a quiet day it lists something, so this is more likely a fault.
        raise ValueError("the feed has no readable entries")
    top = document.get("properties")
    top = top if isinstance(top, dict) else {}
    return Feed(
        events=events,
        unreadable=unreadable,
        published=_time(top.get("lastUpdated")),
        forecasts=_forecasts(top.get("conditions")),
    )


def find_district(text: str, latitude: float, longitude: float) -> str | None:
    """The fire district a place is in, or None if it's in none of them."""
    _, features = _features(text)
    districts: dict[str, Shapes] = {}
    for feature in features:
        p = feature.get("properties") if isinstance(feature, dict) else None
        # Ratings have one district each. Fire bans can cover several.
        if not isinstance(p, dict) or not str(p.get("id")).startswith("fdr/"):
            continue
        shapes = read_geometry(feature.get("geometry"))
        if isinstance(p.get("location"), str) and shapes and shapes.polygons:
            districts.setdefault(p["location"], Shapes(polygons=shapes.polygons))
    if not districts:
        raise ValueError("the feed has no fire districts")
    where = {name: locate(s, latitude, longitude) for name, s in districts.items()}
    nearest = min(where, key=lambda name: (not where[name].inside, where[name].km))
    # The outlines are rough, so a place on the coast can be just outside.
    return nearest if where[nearest].inside or where[nearest].km <= 3 else None


def look_from(feed: Feed, latitude: float, longitude: float, radius_km: float) -> View:
    """What the feed says about a place."""
    view = View()
    for event in feed.events:
        if not event.is_warning and not event.is_active_fire:
            continue
        where = locate(event.shapes, latitude, longitude) if event.shapes else None
        placed = Placed(event, where)
        covers = event.statewide or (where is not None and where.inside)
        near = covers or (where is not None and where.km <= radius_km)
        if event.is_active_fire:
            if near:
                view.fires.append(placed)
        elif where is None and not event.statewide:
            view.unplaced.append(placed)
        elif event.is_weather:
            if covers:
                view.weather.append(placed)
        else:
            if covers:
                view.here.append(placed)
            if near:
                view.nearby.append(placed)

    def order(placed: Placed) -> tuple[int, float]:
        level = placed.event.level
        return (
            -RANK[level] if level else 0,
            placed.where.km if placed.where else 0,
        )

    for group in (view.here, view.nearby, view.unplaced, view.weather, view.fires):
        group.sort(key=order)
    return view
