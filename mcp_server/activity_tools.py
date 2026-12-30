"""Activity and nearby place tools exposed through the shared TripMate MCP server."""

from __future__ import annotations

from typing import Any

from services.location_service import search_attractions_api, search_nearby_places_api


def search_attractions(
    city: str,
    interests: list[str] | None = None,
    days: int = 3,
    limit: int = 8,
) -> dict[str, Any]:
    """Search tourist attractions in a city matched to user interests.

    Uses OpenStreetMap Nominatim + Overpass API, with labeled DEMO fallback.
    All activity costs are explicitly flagged as estimates.
    """
    if not city.strip():
        return {
            "city": city,
            "activities": [],
            "nearby_places": [],
            "data_source": "ERROR",
            "error": "city is required.",
        }
    days = max(1, min(int(days), 30))
    limit = max(1, min(int(limit), 15))
    return search_attractions_api(
        city=city,
        interests=interests or ["Sightseeing", "Food"],
        days=days,
        limit=limit,
    )


def search_nearby_places(
    city: str,
    place_type: str = "restaurant",
    limit: int = 5,
) -> dict[str, Any]:
    """Search nearby restaurants, cafes, or markets in the destination city."""
    if not city.strip():
        return {
            "city": city,
            "places": [],
            "data_source": "ERROR",
            "error": "city is required.",
        }
    limit = max(1, min(int(limit), 10))
    return search_nearby_places_api(
        city=city,
        place_type=place_type,
        limit=limit,
    )
