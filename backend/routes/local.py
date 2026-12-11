"""Local NYC info: nearest drop-off sites, pickup schedule, address lookup."""

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request

from backend import rules_engine
from backend.config import LOCAL_PER_MINUTE
from backend.services import holidays, limits, local_data

router = APIRouter(prefix="/api/local")

MAX_ADDRESS_CHARS = 200
OUTSIDE_NYC = "BinWise only covers New York City (all five boroughs)."
SOURCE_DOWN = "NYC's open data service didn't answer. Try again in a minute."


def _check_point(lat: float, lng: float) -> None:
    if not local_data.in_nyc(lat, lng):
        raise HTTPException(400, OUTSIDE_NYC)


@router.get("/geocode")
def geocode(request: Request, q: str = Query(min_length=3, max_length=MAX_ADDRESS_CHARS)):
    limits.check_rate_limit(request, "local", LOCAL_PER_MINUTE)
    try:
        result = local_data.geocode(q)
    except Exception:
        raise HTTPException(502, SOURCE_DOWN)
    if not result:
        raise HTTPException(404, "Couldn't find that address in NYC. Try adding the borough or zip code.")
    return result


@router.get("/sites")
def sites(request: Request, type: str, lat: float, lng: float, limit: int = local_data.MAX_NEAREST):
    limits.check_rate_limit(request, "local", LOCAL_PER_MINUTE)
    if type not in local_data.SITE_TYPES:
        raise HTTPException(400, f"type must be one of: {', '.join(local_data.SITE_TYPES)}")
    _check_point(lat, lng)
    try:
        found = local_data.nearest(type, lat, lng, limit)
    except Exception:
        raise HTTPException(502, SOURCE_DOWN)
    accepts = [rules_engine.rule_card(key) for key in local_data.ACCEPTS[type]]
    return {"type": type, "sites": found, "source": local_data.source_info(type), "accepts": accepts}


@router.get("/schedule")
def schedule(request: Request, lat: float, lng: float):
    limits.check_rate_limit(request, "local", LOCAL_PER_MINUTE)
    _check_point(lat, lng)
    try:
        result = local_data.get_schedule(lat, lng)
    except Exception:
        raise HTTPException(502, SOURCE_DOWN)
    if not result:
        raise HTTPException(404, "No DSNY schedule found for that spot.")
    return result


@router.get("/calendar")
def calendar(request: Request, lat: float, lng: float, weeks: int = 4):
    """Upcoming pickup dates from DSNY's official frequencies for this spot, with DSNY holidays marked."""
    result = schedule(request, lat, lng)
    today = datetime.now(ZoneInfo("America/New_York")).date()
    return {"schedule": result, **holidays.upcoming(result, today, weeks)}
