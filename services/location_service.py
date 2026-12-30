"""OpenStreetMap Nominatim + Overpass location service with DEMO fallback.

Respects Nominatim usage policy by setting a descriptive User-Agent header and
throttling requests to at most ~1 request per second.
OpenStreetMap does not supply ticket prices; all activity costs are labeled estimates.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

import httpx

from utils.config import DATA_DIR, get_settings
from utils.logger import get_logger

logger = get_logger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

_LAST_NOMINATIM_CALL = 0.0
_LOCK = threading.Lock()


def _respect_rate_limit(min_interval: float = 1.05) -> None:
    global _LAST_NOMINATIM_CALL
    with _LOCK:
        elapsed = time.time() - _LAST_NOMINATIM_CALL
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        _LAST_NOMINATIM_CALL = time.time()


def _load_demo_activities(
    city: str,
    interests: list[str],
    days: int,
    note: str,
) -> dict[str, Any]:
    with (DATA_DIR / "demo_activities.json").open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    city_key = city.strip().lower()
    raw_items = data.get("cities", {}).get(city_key) or data.get(
        "default_templates", []
    )

    interest_set = {i.strip().lower() for i in interests if i.strip()}
    ranked = sorted(
        raw_items,
        key=lambda item: (
            0 if item.get("category", "").lower() in interest_set else 1,
            item.get("estimated_cost", 0),
        ),
    )

    # Cap at ~2-3 activities per day so schedules stay realistic
    max_items = min(len(ranked), max(2, days * 2))
    activities: list[dict[str, Any]] = []
    for idx, item in enumerate(ranked[:max_items]):
        suggested_day = (idx % max(1, days)) + 1
        activities.append(
            {
                "name": item["name"],
                "category": item.get("category", "Sightseeing"),
                "description": item.get("description", ""),
                "estimated_cost": float(item.get("estimated_cost", 0.0)),
                "cost_is_estimate": True,
                "currency": "INR",
                "suggested_day": suggested_day,
                "duration_hours": float(item.get("duration_hours", 2.0)),
                "data_source": "DEMO",
            }
        )

    nearby = [
        {
            "name": f"Popular Local Cafe in {city.title()} (DEMO)",
            "category": "Food",
            "description": "Casual neighbourhood dining spot (illustrative demo entry).",
            "estimated_cost": 450.0,
            "cost_is_estimate": True,
            "currency": "INR",
            "suggested_day": 1,
            "duration_hours": 1.0,
            "data_source": "DEMO",
        },
        {
            "name": f"{city.title()} Transit & Local Market Square (DEMO)",
            "category": "Shopping",
            "description": "Convenient nearby shopping lane and transit hub (demo entry).",
            "estimated_cost": 300.0,
            "cost_is_estimate": True,
            "currency": "INR",
            "suggested_day": min(2, max(1, days)),
            "duration_hours": 1.5,
            "data_source": "DEMO",
        },
    ]

    return {
        "city": city.title(),
        "interests": interests,
        "activities": activities,
        "nearby_places": nearby,
        "data_source": "DEMO",
        "note": note,
        "error": None,
    }


def _estimate_category_cost(category: str) -> float:
    """Return a transparent rough INR estimate since OSM has no ticket pricing."""
    estimates = {
        "Sightseeing": 150.0,
        "Culture": 250.0,
        "Adventure": 600.0,
        "Food": 500.0,
        "Relaxation": 0.0,
        "Shopping": 350.0,
    }
    return estimates.get(category, 150.0)


def _classify_osm_element(tags: dict[str, str]) -> str:
    tourism = tags.get("tourism", "")
    amenity = tags.get("amenity", "")
    leisure = tags.get("leisure", "")
    historic = tags.get("historic", "")
    shop = tags.get("shop", "")

    if amenity in {"restaurant", "cafe", "fast_food"}:
        return "Food"
    if tourism in {"museum", "gallery", "artwork"} or historic:
        return "Culture"
    if leisure in {"beach_resort", "park", "garden", "spa"} or "beach" in tags.get(
        "natural", ""
    ):
        return "Relaxation"
    if leisure in {"water_park", "sports_centre"} or tourism in {"theme_park", "zoo"}:
        return "Adventure"
    if shop:
        return "Shopping"
    return "Sightseeing"


def geocode_city(city: str) -> tuple[float, float] | None:
    """Resolve a city name to (latitude, longitude) using OpenStreetMap Nominatim."""
    settings = get_settings()
    _respect_rate_limit()
    try:
        with httpx.Client(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": settings.osm_user_agent},
        ) as client:
            resp = client.get(
                NOMINATIM_URL,
                params={"q": city, "format": "json", "limit": 1},
            )
            resp.raise_for_status()
            results = resp.json()
        if not results:
            return None
        return float(results[0]["lat"]), float(results[0]["lon"])
    except Exception as exc:
        logger.warning("Nominatim geocoding failed for '%s': %s", city, exc)
        return None


def search_attractions_api(
    city: str,
    interests: list[str] | None = None,
    days: int = 3,
    limit: int = 8,
) -> dict[str, Any]:
    """Fetch tourist attractions via OpenStreetMap Nominatim + Overpass API."""
    settings = get_settings()
    interests = interests or ["Sightseeing", "Food"]

    coords = geocode_city(city)
    if coords is None:
        if settings.demo_mode:
            return _load_demo_activities(
                city,
                interests,
                days,
                "DEMO data shown because OpenStreetMap Nominatim could not be reached.",
            )
        return {
            "city": city.title(),
            "interests": interests,
            "activities": [],
            "nearby_places": [],
            "data_source": "ERROR",
            "note": "",
            "error": f"Could not geocode city '{city}' via OpenStreetMap.",
        }

    lat, lon = coords
    query = f"""
    [out:json][timeout:12];
    (
      node["tourism"~"attraction|museum|viewpoint|gallery|zoo|theme_park"](around:10000,{lat},{lon});
      node["historic"~"monument|fort|castle|memorial|ruins"](around:10000,{lat},{lon});
      node["leisure"~"park|garden"](around:8000,{lat},{lon});
    );
    out body {max(15, limit * 2)};
    """
    try:
        with httpx.Client(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": settings.osm_user_agent},
        ) as client:
            resp = client.post(OVERPASS_URL, data={"data": query})
            resp.raise_for_status()
            elements = resp.json().get("elements", [])

        seen: set[str] = set()
        raw_activities: list[dict[str, Any]] = []
        for elem in elements:
            tags = elem.get("tags", {})
            name = tags.get("name")
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            category = _classify_osm_element(tags)
            desc = (
                tags.get("description")
                or f"{category} spot sourced from OpenStreetMap (c) OSM contributors."
            )
            raw_activities.append(
                {
                    "name": name,
                    "category": category,
                    "description": desc[:180],
                    "estimated_cost": _estimate_category_cost(category),
                    "cost_is_estimate": True,
                    "currency": "INR",
                    "duration_hours": 2.0,
                    "data_source": "OPENSTREETMAP",
                }
            )

        if not raw_activities:
            if settings.demo_mode:
                return _load_demo_activities(
                    city,
                    interests,
                    days,
                    "DEMO data shown because Overpass API returned no named attractions.",
                )
            return {
                "city": city.title(),
                "interests": interests,
                "activities": [],
                "nearby_places": [],
                "data_source": "OPENSTREETMAP",
                "note": "No named attractions found on OpenStreetMap.",
                "error": None,
            }

        interest_set = {i.strip().lower() for i in interests}
        raw_activities.sort(
            key=lambda a: (0 if a["category"].lower() in interest_set else 1)
        )
        max_items = min(limit, max(2, days * 2), len(raw_activities))
        activities = []
        for idx, item in enumerate(raw_activities[:max_items]):
            item["suggested_day"] = (idx % max(1, days)) + 1
            activities.append(item)

        nearby = search_nearby_places_api(city, place_type="restaurant", limit=4)
        return {
            "city": city.title(),
            "interests": interests,
            "activities": activities,
            "nearby_places": nearby.get("places", []),
            "data_source": "OPENSTREETMAP",
            "note": (
                "Places sourced from OpenStreetMap (c) OpenStreetMap contributors. "
                "Ticket/activity prices are rough estimates because OSM does not supply pricing."
            ),
            "error": None,
        }
    except Exception as exc:
        logger.warning("Overpass attractions lookup failed for '%s': %s", city, exc)
        if settings.demo_mode:
            return _load_demo_activities(
                city,
                interests,
                days,
                f"DEMO fallback used because OpenStreetMap Overpass failed: {type(exc).__name__}.",
            )
        return {
            "city": city.title(),
            "interests": interests,
            "activities": [],
            "nearby_places": [],
            "data_source": "ERROR",
            "note": "",
            "error": f"Overpass API request failed: {exc}",
        }


def search_nearby_places_api(
    city: str,
    place_type: str = "restaurant",
    limit: int = 5,
) -> dict[str, Any]:
    """Search nearby restaurants/cafes/markets via Overpass API with DEMO fallback."""
    settings = get_settings()
    coords = geocode_city(city)
    if coords is None:
        if settings.demo_mode:
            return {
                "city": city.title(),
                "place_type": place_type,
                "places": [
                    {
                        "name": f"Local {place_type.title()} Hub in {city.title()} (DEMO)",
                        "category": "Food"
                        if place_type in {"restaurant", "cafe"}
                        else "Shopping",
                        "description": "Illustrative nearby recommendation (DEMO mode).",
                        "estimated_cost": 450.0,
                        "cost_is_estimate": True,
                        "currency": "INR",
                        "suggested_day": 1,
                        "duration_hours": 1.5,
                        "data_source": "DEMO",
                    }
                ],
                "data_source": "DEMO",
                "note": "DEMO fallback because OpenStreetMap Nominatim was unreachable.",
            }
        return {
            "city": city.title(),
            "place_type": place_type,
            "places": [],
            "data_source": "ERROR",
            "note": "Could not geocode city for nearby search.",
        }

    lat, lon = coords
    amenity = place_type.strip().lower()
    if amenity not in {"restaurant", "cafe", "marketplace", "bar", "fast_food"}:
        amenity = "restaurant"

    query = f"""
    [out:json][timeout:10];
    node["amenity"="{amenity}"](around:5000,{lat},{lon});
    out body {max(8, limit * 2)};
    """
    try:
        with httpx.Client(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": settings.osm_user_agent},
        ) as client:
            resp = client.post(OVERPASS_URL, data={"data": query})
            resp.raise_for_status()
            elements = resp.json().get("elements", [])

        places: list[dict[str, Any]] = []
        seen: set[str] = set()
        for elem in elements:
            tags = elem.get("tags", {})
            name = tags.get("name")
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            cuisine = tags.get("cuisine", "")
            desc = (
                f"Local {amenity}" + (f" ({cuisine})" if cuisine else "")
                + " from OpenStreetMap."
            )
            places.append(
                {
                    "name": name,
                    "category": "Food" if amenity != "marketplace" else "Shopping",
                    "description": desc,
                    "estimated_cost": 500.0 if amenity != "marketplace" else 350.0,
                    "cost_is_estimate": True,
                    "currency": "INR",
                    "suggested_day": 1,
                    "duration_hours": 1.5,
                    "data_source": "OPENSTREETMAP",
                }
            )
            if len(places) >= limit:
                break

        return {
            "city": city.title(),
            "place_type": amenity,
            "places": places,
            "data_source": "OPENSTREETMAP",
            "note": "Sourced from OpenStreetMap (c) OSM contributors. Costs are estimates.",
        }
    except Exception as exc:
        logger.warning("Overpass nearby search failed: %s", exc)
        if settings.demo_mode:
            return {
                "city": city.title(),
                "place_type": amenity,
                "places": [
                    {
                        "name": f"Local {amenity.title()} Spot in {city.title()} (DEMO)",
                        "category": "Food" if amenity != "marketplace" else "Shopping",
                        "description": "Illustrative nearby recommendation (DEMO mode).",
                        "estimated_cost": 450.0,
                        "cost_is_estimate": True,
                        "currency": "INR",
                        "suggested_day": 1,
                        "duration_hours": 1.5,
                        "data_source": "DEMO",
                    }
                ],
                "data_source": "DEMO",
                "note": f"DEMO fallback after Overpass failure: {type(exc).__name__}.",
            }
        return {
            "city": city.title(),
            "place_type": amenity,
            "places": [],
            "data_source": "ERROR",
            "note": str(exc),
        }
