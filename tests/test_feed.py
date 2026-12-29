"""Reading the feed."""

import pytest

from custom_components.vic_emergency.feed import (
    Level,
    find_district,
    look_from,
    parse_feed,
)
from custom_components.vic_emergency.geo import locate, read_geometry

from .conftest import districts, feature, feed, fire, point, square, warning


def one(entry):
    """How one entry reads."""
    return parse_feed(feed(entry)).events[1]


def view(*entries, radius=20):
    """What a place sees."""
    return look_from(parse_feed(feed(*entries)), -37.0, 143.0, radius)


def ids(placed):
    """Which events these are."""
    return [p.event.id for p in placed]


def test_distance_is_to_the_nearest_edge():
    area = read_geometry(square(145, -37, 0.1))
    assert locate(area, -37, 145).inside
    out = locate(area, -37.2, 145)
    assert not out.inside
    assert out.km == pytest.approx(11.12, abs=0.05)


def test_a_hole_is_outside():
    ring = square(145, -37, 0.5)["coordinates"][0]
    hole = square(145, -37, 0.1)["coordinates"][0]
    where = locate(
        read_geometry({"type": "Polygon", "coordinates": [ring, hole]}), -37, 145
    )
    assert not where.inside
    assert where.km > 5


def test_reads_collections_and_tiny_rings():
    shapes = read_geometry(
        {
            "type": "GeometryCollection",
            "geometries": [
                point(140, -36),
                {
                    "type": "MultiPolygon",
                    "coordinates": [square(145, -37, 0.1)["coordinates"]],
                },
                {"type": "Polygon", "coordinates": [[[149, -37], [149, -37]]]},
            ],
        }
    )
    assert locate(shapes, -37, 145).inside
    assert locate(shapes, -36, 140).km == 0
    assert locate(shapes, -37, 149).km == 0


@pytest.mark.parametrize(
    "geometry",
    [
        None,
        {"type": "GeometryCollection", "geometries": []},
        {
            "type": "GeometryCollection",
            "geometries": [point(145, -37), {"type": "Polygon", "coordinates": "?"}],
        },
        {"type": "Polygon", "coordinates": [[[145, -37], [145, "x"], [146, -37]]]},
    ],
)
def test_a_partly_readable_area_is_unreadable(geometry):
    assert read_geometry(geometry) is None


@pytest.mark.parametrize(
    ("published", "level"),
    [
        ("Emergency Warning", Level.EMERGENCY_WARNING),
        ("WATCH AND ACT", Level.WATCH_AND_ACT),
        ("Watch & Act", Level.WATCH_AND_ACT),
        ("Advice", Level.ADVICE),
        ("Community Update", Level.COMMUNITY_INFORMATION),
        ("Evacuate Now", Level.EVACUATION),
        ("Something New", Level.UNRECOGNISED),
    ],
)
def test_levels(published, level):
    assert one(warning(1, published, point(143, -37))).level is level


def test_an_action_to_evacuate_counts_over_the_level():
    event = one(warning(1, "Watch and Act", point(143, -37), action="Evacuate Now"))
    assert event.level is Level.EVACUATION


def test_a_warning_says_what_and_where():
    event = one(warning(44302, "Advice", point(143, -37)))
    assert event.title == "Advice: Bushfire, Sampletown"
    assert event.url.endswith("/respond/#!/warning/44302/moreinfo")
    assert "example.com" not in repr(event)


def test_anything_like_a_warning_is_one():
    assert one(fire(1, None, feedType="new", category1="Watch and Act")).is_warning
    assert one(fire(1, None, feedType="new", cap={"event": "Flood"})).is_warning
    assert not one(fire(1, None)).is_warning


def test_weather_warnings_are_kept_apart():
    weather = fire(
        "IDV1/a",
        square(143, -37, 1),
        category1="Met",
        status="Warning",
        sourceTitle="Severe Weather Warning",
        url="http://www.bom.gov.au/products/IDV1.shtml",
    )
    seen = view(weather)
    assert ids(seen.weather) == ["IDV1/a"]
    assert not seen.here
    assert seen.weather[0].event.url == "https://www.bom.gov.au/products/IDV1.shtml"


def test_only_official_links():
    event = one(warning(1, "Advice", None, sourceFeed="x", url="https://evil.com/a"))
    assert event.url == "https://www.emergency.vic.gov.au/respond/"


def test_here_and_nearby():
    seen = view(
        warning(1, "Advice", square(143, -37, 0.1)),
        warning(2, "Emergency Warning", square(143.2, -37, 0.1)),
        warning(3, "Watch and Act", square(144, -37, 0.1)),
        warning(4, "Community Update", None, statewide="Y"),
        warning(5, "Watch and Act", None),
    )
    assert ids(seen.here) == ["1", "4"]
    assert ids(seen.nearby) == ["2", "1", "4"]
    assert ids(seen.unplaced) == ["5"]


def test_only_fires_that_are_still_going():
    seen = view(
        fire(2, point(143.1, -37)),
        fire(3, point(143.05, -37), status="Under Control"),
        fire(4, point(143, -37), status="Safe"),
        fire(5, point(143, -37), category2="Total Fire Ban"),
        fire(6, point(143, -37), category1="Tree Down"),
        fire(7, point(144, -37)),
    )
    assert ids(seen.fires) == ["3", "2"]


def test_counts_what_it_cant_read():
    read = parse_feed(feed("?", feature(None), warning(1, "Advice", None)))
    assert read.unreadable == 2
    assert len(read.events) == 2


@pytest.mark.parametrize("text", ["", "<html>", "[]", "{}", '{"features": []}'])
def test_refuses_something_else(text):
    with pytest.raises(ValueError):
        parse_feed(text)


def test_districts():
    assert find_district(districts(), -37, 143) == "West"
    assert find_district(districts(), -37, 145) == "East"
    assert find_district(districts(), -38.01, 143) == "West"
    assert find_district(districts(), -34, 143) is None
    with pytest.raises(ValueError):
        find_district('{"features": []}', -37, 143)
