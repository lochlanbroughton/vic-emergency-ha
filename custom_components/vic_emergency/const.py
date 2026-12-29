"""Names and limits used across the integration."""

from datetime import timedelta

DOMAIN = "vic_emergency"

CONF_DISTRICT = "district"

BASE_URL = "https://www.emergency.vic.gov.au/public/"
EVENTS_URL = f"{BASE_URL}events-geojson.json"
# Only the outlines of the fire districts are used from this one.
DISTRICTS_URL = f"{BASE_URL}osom-pgr.json"
OFFICIAL_SITE = "https://www.emergency.vic.gov.au/respond/"

UPDATE_INTERVAL = timedelta(minutes=2)
# How long the last good copy stands in when the feed can't be read, or has stopped
# changing. After that nothing is known, and the entities say so.
STALE_LIMIT = timedelta(minutes=30)
TIMEOUT = 20

DEFAULT_RADIUS_KM = 20
MAX_RADIUS_KM = 200
# The most events listed in an entity's attributes.
MAX_LISTED = 25
