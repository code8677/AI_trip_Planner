"""Flight tools exposed through the shared TripMate MCP server."""

from __future__ import annotations

from typing import Any

from services.amadeus_service import search_flights_api
from utils.validators import validate_travel_dates


def _parse_hour(time_str: str) -> int:
    try:
        return int(str(time_str).split(":")[0])
    except (ValueError, IndexError):
        return 12


def _matches_time_preference(departure: str, preference: str) -> bool:
    pref = (preference or "Any").strip().lower()
    if pref in {"", "any"}:
        return True
    hour = _parse_hour(departure)
    if pref == "morning":
        return 5 <= hour < 12
    if pref == "afternoon":
        return 12 <= hour < 17
    if pref == "evening":
        return 17 <= hour <= 23
    return True


def compare_flights(
    offers: list[dict[str, Any]],
    time_preference: str = "Any",
    max_results: int = 3,
) -> list[dict[str, Any]]:
    """Rank flight offers by time preference, stops, and total price.

    Returns up to `max_results` best offers without altering prices or data sources.
    """
    if not offers:
        return []

    def sort_key(offer: dict[str, Any]) -> tuple[int, int, float, int]:
        pref_penalty = (
            0 if _matches_time_preference(str(offer.get("departure", "")), time_preference) else 1
        )
        stops = int(offer.get("stops", 0))
        total_price = float(offer.get("total_price", 0.0))
        dep_hour = _parse_hour(str(offer.get("departure", "")))
        return (pref_penalty, stops, total_price, dep_hour)

    ranked = sorted(offers, key=sort_key)
    return ranked[: max(1, max_results)]


def search_flights(
    source_city: str,
    destination_city: str,
    departure_date: str,
    return_date: str = "",
    travellers: int = 1,
    time_preference: str = "Any",
) -> dict[str, Any]:
    """Search and rank up to 3 flight offers between source and destination.

    Args:
        source_city: Departure city name or IATA code (e.g. 'Delhi' or 'DEL').
        destination_city: Arrival city name or IATA code (e.g. 'Goa' or 'GOI').
        departure_date: Departure date in YYYY-MM-DD format.
        return_date: Optional return date in YYYY-MM-DD format.
        travellers: Number of adult travellers (1-12).
        time_preference: Preferred departure window ('Any', 'Morning', 'Afternoon', 'Evening').
    """
    if not source_city.strip() or not destination_city.strip():
        return {
            "source": source_city,
            "destination": destination_city,
            "offers": [],
            "data_source": "ERROR",
            "error": "Both source_city and destination_city are required.",
        }
    if travellers < 1 or travellers > 12:
        return {
            "source": source_city,
            "destination": destination_city,
            "offers": [],
            "data_source": "ERROR",
            "error": "travellers must be between 1 and 12.",
        }
    if return_date:
        try:
            validate_travel_dates(departure_date, return_date, allow_past=True)
        except ValueError as exc:
            return {
                "source": source_city,
                "destination": destination_city,
                "offers": [],
                "data_source": "ERROR",
                "error": str(exc),
            }

    result = search_flights_api(
        source_city=source_city,
        destination_city=destination_city,
        departure_date=departure_date,
        return_date=return_date,
        travellers=travellers,
    )
    result["offers"] = compare_flights(
        result.get("offers", []),
        time_preference=time_preference,
        max_results=3,
    )
    return result
