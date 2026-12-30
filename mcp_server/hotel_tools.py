"""Hotel tools exposed through the shared TripMate MCP server."""

from __future__ import annotations

from typing import Any

from services.amadeus_service import search_hotels_api
from utils.validators import validate_travel_dates


def compare_hotels(
    hotels: list[dict[str, Any]],
    max_total_price: float | None = None,
    preferred_type: str = "Mid-range",
    max_results: int = 3,
) -> list[dict[str, Any]]:
    """Filter hotels by optional budget cap and rank up to 3 best matches.

    Never invents missing ratings; hotels without API-supplied ratings remain None.
    """
    if not hotels:
        return []

    filtered = list(hotels)
    if max_total_price is not None and max_total_price > 0:
        within_cap = [
            h for h in filtered if float(h.get("total_price", 0.0)) <= max_total_price
        ]
        # Keep closest cheaper options if none strictly meet the cap so caller can optimize
        filtered = within_cap if within_cap else sorted(
            filtered, key=lambda h: float(h.get("total_price", 0.0))
        )

    pref = (preferred_type or "").strip().lower()

    def sort_key(hotel: dict[str, Any]) -> tuple[int, float, float]:
        type_penalty = (
            0
            if not pref or pref == "any" or str(hotel.get("hotel_type", "")).lower() == pref
            else 1
        )
        rating = hotel.get("rating")
        rating_score = -float(rating) if rating is not None else 0.0
        total_price = float(hotel.get("total_price", 0.0))
        return (type_penalty, total_price, rating_score)

    return sorted(filtered, key=sort_key)[: max(1, max_results)]


def search_hotels(
    city: str,
    check_in: str,
    check_out: str,
    guests: int = 2,
    hotel_type: str = "Mid-range",
    max_hotel_budget: float = 0.0,
) -> dict[str, Any]:
    """Search and rank up to 3 suitable hotels in the destination city.

    Args:
        city: Destination city name or IATA code (e.g. 'Goa' or 'Jaipur').
        check_in: Check-in date in YYYY-MM-DD format.
        check_out: Check-out date in YYYY-MM-DD format.
        guests: Number of guests (1-12).
        hotel_type: Preferred tier ('Budget', 'Mid-range', 'Luxury', or 'Any').
        max_hotel_budget: Optional max total hotel budget in INR (0 means no cap).
    """
    if not city.strip():
        return {
            "city": city,
            "hotels": [],
            "data_source": "ERROR",
            "error": "city is required.",
        }
    if guests < 1 or guests > 12:
        return {
            "city": city,
            "hotels": [],
            "data_source": "ERROR",
            "error": "guests must be between 1 and 12.",
        }
    try:
        validate_travel_dates(check_in, check_out, allow_past=True)
    except ValueError as exc:
        return {
            "city": city,
            "hotels": [],
            "data_source": "ERROR",
            "error": str(exc),
        }

    result = search_hotels_api(
        city=city,
        check_in=check_in,
        check_out=check_out,
        guests=guests,
        hotel_type=hotel_type,
    )
    cap = max_hotel_budget if max_hotel_budget > 0 else None
    result["hotels"] = compare_hotels(
        result.get("hotels", []),
        max_total_price=cap,
        preferred_type=hotel_type,
        max_results=3,
    )
    return result
