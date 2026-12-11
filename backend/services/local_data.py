"""NYC drop-off sites and DSNY pickup schedules, from official NYC open data.

Sources (all public, no key):
- Food scrap drop-off sites ........ NYC Open Data  if26-z6xq
- Electronics drop-off sites ....... NYC Open Data  wshr-5vic
- DSNY Special Waste drop-off sites  NYC Open Data  242c-ru4i
- Textile / clothing drop-off ...... DSNY ArcGIS   DSNY_TEXTILES_DROPOFF_LOCATIONS
- Pickup schedule by location ...... DSNY ArcGIS   DSNY_Frequencies_OFFICIAL
- Address → coordinates ............ NYC Planning Labs GeoSearch

Results are cached in memory; if a source is temporarily down we keep serving the last good copy.
"""

import logging
import math
import threading
import time

import httpx

log = logging.getLogger("binwise.local")

SOCRATA = "https://data.cityofnewyork.us/resource/"
ARCGIS = "https://services.arcgis.com/uKN48PkxmWiqJM9q/ArcGIS/rest/services/"
GEOSEARCH_URL = "https://geosearch.planninglabs.nyc/v2/search"
SOCRATA_META = "https://data.cityofnewyork.us/api/views/{}.json"

SITES_TTL_SECONDS = 12 * 60 * 60
SCHEDULE_TTL_SECONDS = 7 * 24 * 60 * 60
HTTP_TIMEOUT_SECONDS = 15
HTTP_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 0.6
SOCRATA_LIMIT = 5000
ARCGIS_PAGE_SIZE = 2000
ARCGIS_MAX_PAGES = 10
MAX_NEAREST = 25
EARTH_RADIUS_MILES = 3958.8
SCHEDULE_CACHE_MAX = 5000
COORD_ROUND = 4  # ~11 m: nearby lookups share a cache entry

# NYC bounding box (rough) to reject far-away coordinates
NYC_LAT_RANGE = (40.45, 40.95)
NYC_LNG_RANGE = (-74.30, -73.65)

SITE_TYPES = ("food_scraps", "electronics", "textiles", "special_waste")

# Where each list comes from (shown with every result) and how to read its last-update date.
SOURCES = {
    "food_scraps": {"name": "NYC Open Data: Food Scrap Drop-Off Locations", "url": "https://data.cityofnewyork.us/d/if26-z6xq",
                    "meta": SOCRATA_META.format("if26-z6xq")},
    "electronics": {"name": "NYC Open Data: Electronics Drop Off Locations", "url": "https://data.cityofnewyork.us/d/wshr-5vic",
                    "meta": SOCRATA_META.format("wshr-5vic")},
    "special_waste": {"name": "NYC Open Data: DSNY Special Waste Drop-off Sites", "url": "https://data.cityofnewyork.us/d/242c-ru4i",
                      "meta": SOCRATA_META.format("242c-ru4i")},
    "textiles": {"name": "DSNY: Textile Drop-Off Locations (ArcGIS)", "url": ARCGIS + "DSNY_TEXTILES_DROPOFF_LOCATIONS/FeatureServer/0",
                 "meta": ARCGIS + "DSNY_TEXTILES_DROPOFF_LOCATIONS/FeatureServer/0"},
}
# What each kind of site takes, as verified BinWise rules (rule keys in backend/data/nyc_rules.json).
ACCEPTS = {
    "food_scraps": ["food_scraps"],
    "electronics": ["electronics"],
    "textiles": ["textiles"],
    "special_waste": ["battery_rechargeable", "car_battery", "paint", "hazardous"],
}

_lock = threading.Lock()
_sites_cache: dict[str, tuple[float, list]] = {}
_schedule_cache: dict[str, tuple[float, dict]] = {}
_meta_cache: dict[str, tuple[float, str]] = {}


def _clean(value) -> str:
    return " ".join(str(value or "").split())


def _float(value) -> float | None:
    try:
        f = float(value)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def in_nyc(lat: float, lng: float) -> bool:
    return NYC_LAT_RANGE[0] <= lat <= NYC_LAT_RANGE[1] and NYC_LNG_RANGE[0] <= lng <= NYC_LNG_RANGE[1]


# ---------- fetchers (each returns normalized site dicts) ----------
def _get_json(url: str, params: dict | None = None):
    """GET JSON with a couple of quick retries: NYC Open Data often answers 503 on the first try."""
    last_error = None
    with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS, follow_redirects=True) as client:
        for attempt in range(HTTP_ATTEMPTS):
            try:
                r = client.get(url, params=params)
                r.raise_for_status()
                return r.json()
            except (httpx.HTTPError, ValueError) as e:
                last_error = e
                time.sleep(RETRY_DELAY_SECONDS * (attempt + 1))
    raise last_error


def _site(kind: str, name, address, lat, lng, hours="", notes="", website="") -> dict | None:
    lat, lng = _float(lat), _float(lng)
    if lat is None or lng is None or not in_nyc(lat, lng):
        return None
    return {"type": kind, "name": _clean(name) or "Drop-off site", "address": _clean(address),
            "lat": lat, "lng": lng, "hours": _clean(hours), "notes": _clean(notes), "website": _clean(website)}


def _fetch_food_scraps() -> list:
    rows = _get_json(SOCRATA + "if26-z6xq.json", {"$limit": SOCRATA_LIMIT})
    return [s for r in rows if (s := _site(
        "food_scraps", r.get("food_scrap_drop_off_site"), r.get("location"), r.get("latitude"), r.get("longitude"),
        hours=" · ".join(x for x in (_clean(r.get("open_months")), _clean(r.get("operation_day_hours"))) if x),
        notes=r.get("notes"), website=r.get("hosted_by")))]


def _fetch_electronics() -> list:
    rows = _get_json(SOCRATA + "wshr-5vic.json", {"$limit": SOCRATA_LIMIT})
    return [s for r in rows if (s := _site(
        "electronics", r.get("dropoff_sitename"), " ".join(filter(None, [r.get("address"), r.get("borough"), r.get("zipcode")])),
        r.get("latitude"), r.get("longitude")))]


def _fetch_special_waste() -> list:
    rows = _get_json(SOCRATA + "242c-ru4i.json", {"$limit": SOCRATA_LIMIT})
    out = []
    for r in rows:
        coords = (r.get("point") or {}).get("coordinates") or [None, None]
        site = _site("special_waste", r.get("name"), " ".join(filter(None, [r.get("address"), r.get("city"), r.get("zip")])),
                     coords[1], coords[0],
                     notes="Paint, batteries, electronics, motor oil, fluorescent bulbs and more. Check hours on nyc.gov first.")
        if site:
            out.append(site)
    return out


def _fetch_textiles() -> list:
    out = []
    for page in range(ARCGIS_MAX_PAGES):
        data = _get_json(ARCGIS + "DSNY_TEXTILES_DROPOFF_LOCATIONS/FeatureServer/0/query", {
            "where": "1=1", "outFields": "Vendor_Nam,Address,Items_Acce,Operations,Website,Latitude,Longitude",
            "resultOffset": page * ARCGIS_PAGE_SIZE, "resultRecordCount": ARCGIS_PAGE_SIZE, "f": "json",
        })
        features = data.get("features") or []
        for f in features:
            a = f.get("attributes") or {}
            site = _site("textiles", a.get("Vendor_Nam"), a.get("Address"), a.get("Latitude"), a.get("Longitude"),
                         hours=a.get("Operations"), notes=a.get("Items_Acce"), website=a.get("Website"))
            if site:
                out.append(site)
        if len(features) < ARCGIS_PAGE_SIZE:
            break
    return out


FETCHERS = {
    "food_scraps": _fetch_food_scraps,
    "electronics": _fetch_electronics,
    "textiles": _fetch_textiles,
    "special_waste": _fetch_special_waste,
}


def get_sites(kind: str) -> list:
    now = time.time()
    with _lock:
        cached = _sites_cache.get(kind)
    if cached and now - cached[0] < SITES_TTL_SECONDS:
        return cached[1]
    try:
        sites = FETCHERS[kind]()
        with _lock:
            _sites_cache[kind] = (now, sites)
        return sites
    except Exception:
        log.exception("Fetching %s sites failed", kind)
        if cached:
            return cached[1]  # stale but useful
        raise


def _updated_date(kind: str) -> str:
    """The dataset's own last-update date (YYYY-MM-DD), or "" if the source doesn't say."""
    url = SOURCES[kind]["meta"]
    if "arcgis" in url:
        data = _get_json(url, {"f": "json"})
        ms = ((data.get("editingInfo") or {}).get("lastEditDate")
              or (data.get("editingInfo") or {}).get("dataLastEditDate"))
        seconds = ms / 1000 if isinstance(ms, (int, float)) else None
    else:
        data = _get_json(url)
        seconds = data.get("rowsUpdatedAt") if isinstance(data.get("rowsUpdatedAt"), (int, float)) else None
    return time.strftime("%Y-%m-%d", time.gmtime(seconds)) if seconds else ""


def source_info(kind: str) -> dict:
    """Name, link and last-update date of a site list. Never fails: an unknown date is just ""."""
    now = time.time()
    with _lock:
        cached = _meta_cache.get(kind)
    if cached and now - cached[0] < SITES_TTL_SECONDS:
        updated = cached[1]
    else:
        try:
            updated = _updated_date(kind)
        except Exception:
            log.warning("No update date for %s", kind)
            updated = cached[1] if cached else ""
        with _lock:
            _meta_cache[kind] = (now, updated)
    return {"name": SOURCES[kind]["name"], "url": SOURCES[kind]["url"], "updated": updated}


def miles_between(lat1, lng1, lat2, lng2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def nearest(kind: str, lat: float, lng: float, limit: int = MAX_NEAREST) -> list:
    sites = get_sites(kind)
    ranked = sorted(({**s, "miles": round(miles_between(lat, lng, s["lat"], s["lng"]), 2)} for s in sites),
                    key=lambda s: s["miles"])
    return ranked[: max(1, min(limit, MAX_NEAREST))]


# ---------- pickup schedule ----------
def get_schedule(lat: float, lng: float) -> dict | None:
    key = f"{round(lat, COORD_ROUND)},{round(lng, COORD_ROUND)}"
    now = time.time()
    with _lock:
        cached = _schedule_cache.get(key)
    if cached and now - cached[0] < SCHEDULE_TTL_SECONDS:
        return cached[1]
    data = _get_json(ARCGIS + "DSNY_Frequencies_OFFICIAL/FeatureServer/0/query", {
        "geometry": f"{lng},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects", "returnGeometry": "false", "f": "json",
        "outFields": "DISTRICT,SECTION,FREQ_REFUSE,FREQ_RECYCLING,FREQ_ORGANICS,FREQ_BULK",
    })
    features = data.get("features") or []
    if not features:
        result = None
    else:
        a = features[0].get("attributes") or {}
        result = {
            "district": _clean(a.get("DISTRICT")), "section": _clean(a.get("SECTION")),
            "trash": _clean(a.get("FREQ_REFUSE")), "recycling": _clean(a.get("FREQ_RECYCLING")),
            "compost": _clean(a.get("FREQ_ORGANICS")), "bulk": _clean(a.get("FREQ_BULK")),
        }
    with _lock:
        if len(_schedule_cache) > SCHEDULE_CACHE_MAX:
            _schedule_cache.clear()
        _meta_cache.clear()
        _schedule_cache[key] = (now, result)
    return result


# ---------- geocoding ----------
def geocode(text: str) -> dict | None:
    data = _get_json(GEOSEARCH_URL, {"text": text, "size": 1})
    features = data.get("features") or []
    if not features:
        return None
    lng, lat = features[0]["geometry"]["coordinates"][:2]
    if not in_nyc(lat, lng):
        return None
    return {"label": features[0]["properties"].get("label", text), "lat": lat, "lng": lng}


def reset_for_tests() -> None:
    with _lock:
        _sites_cache.clear()
        _schedule_cache.clear()
        _meta_cache.clear()
