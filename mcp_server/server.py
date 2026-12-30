"""Shared TripMate MCP Server built with the official MCP Python SDK v2 (MCPServer).

Exposes flight, hotel, activity, and deterministic budget tools over stdio.
Run directly for testing:
    python -m mcp_server.server
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# Ensure project root is importable when launched as a subprocess over stdio
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from mcp.server.mcpserver import MCPServer

from mcp_server.activity_tools import search_attractions as _search_attractions
from mcp_server.activity_tools import search_nearby_places as _search_nearby_places
from mcp_server.budget_tools import calculate_budget as _calculate_budget
from mcp_server.budget_tools import optimize_budget as _optimize_budget
from mcp_server.flight_tools import compare_flights as _compare_flights
from mcp_server.flight_tools import search_flights as _search_flights
from mcp_server.hotel_tools import compare_hotels as _compare_hotels
from mcp_server.hotel_tools import search_hotels as _search_hotels

mcp = MCPServer(
    name="TripMate MCP Server",
    instructions=(
        "Shared travel planning tool server providing flights, hotels, "
        "OpenStreetMap attractions, and deterministic budget calculations."
    ),
)


@mcp.tool()
def search_flights(
    source_city: str,
    destination_city: str,
    departure_date: str,
    return_date: str = "",
    travellers: int = 1,
    time_preference: str = "Any",
) -> dict[str, Any]:
    """Search and rank up to 3 flight offers between two cities."""
    return _search_flights(
        source_city=source_city,
        destination_city=destination_city,
        departure_date=departure_date,
        return_date=return_date,
        travellers=travellers,
        time_preference=time_preference,
    )


@mcp.tool()
def compare_flights(
    offers: list[dict[str, Any]],
    time_preference: str = "Any",
    max_results: int = 3,
) -> list[dict[str, Any]]:
    """Compare and rank flight offers by time preference, stops, and total price."""
    return _compare_flights(
        offers=offers,
        time_preference=time_preference,
        max_results=max_results,
    )


@mcp.tool()
def search_hotels(
    city: str,
    check_in: str,
    check_out: str,
    guests: int = 2,
    hotel_type: str = "Mid-range",
    max_hotel_budget: float = 0.0,
) -> dict[str, Any]:
    """Search and rank up to 3 hotels in the destination city."""
    return _search_hotels(
        city=city,
        check_in=check_in,
        check_out=check_out,
        guests=guests,
        hotel_type=hotel_type,
        max_hotel_budget=max_hotel_budget,
    )


@mcp.tool()
def compare_hotels(
    hotels: list[dict[str, Any]],
    max_total_price: float = 0.0,
    preferred_type: str = "Mid-range",
    max_results: int = 3,
) -> list[dict[str, Any]]:
    """Filter and rank hotel options by budget cap, hotel type, price, and API rating."""
    cap = max_total_price if max_total_price > 0 else None
    return _compare_hotels(
        hotels=hotels,
        max_total_price=cap,
        preferred_type=preferred_type,
        max_results=max_results,
    )


@mcp.tool()
def search_attractions(
    city: str,
    interests: list[str] | None = None,
    days: int = 3,
    limit: int = 8,
) -> dict[str, Any]:
    """Search tourist attractions via OpenStreetMap (with labeled DEMO fallback)."""
    return _search_attractions(
        city=city,
        interests=interests,
        days=days,
        limit=limit,
    )


@mcp.tool()
def search_nearby_places(
    city: str,
    place_type: str = "restaurant",
    limit: int = 5,
) -> dict[str, Any]:
    """Search nearby restaurants, cafes, or markets in the destination city."""
    return _search_nearby_places(
        city=city,
        place_type=place_type,
        limit=limit,
    )


@mcp.tool()
def calculate_budget(
    user_budget: float,
    flight_cost: float,
    hotel_cost: float,
    activity_cost: float,
    days: int = 3,
    nights: int = 2,
    travellers: int = 1,
    travel_style: str = "Balanced",
    currency: str = "INR",
) -> dict[str, Any]:
    """Calculate total estimated trip cost and remaining budget deterministically."""
    return _calculate_budget(
        user_budget=user_budget,
        flight_cost=flight_cost,
        hotel_cost=hotel_cost,
        activity_cost=activity_cost,
        days=days,
        nights=nights,
        travellers=travellers,
        travel_style=travel_style,
        currency=currency,
    )


@mcp.tool()
def optimize_budget(
    user_budget: float,
    flights: list[dict[str, Any]],
    hotels: list[dict[str, Any]],
    activities: list[dict[str, Any]],
    days: int,
    nights: int,
    travellers: int,
    travel_style: str = "Balanced",
    currency: str = "INR",
    max_attempts: int = 2,
) -> dict[str, Any]:
    """Optimize trip selections deterministically within budget (max 2 passes)."""
    return _optimize_budget(
        user_budget=user_budget,
        flights=flights,
        hotels=hotels,
        activities=activities,
        days=days,
        nights=nights,
        travellers=travellers,
        travel_style=travel_style,
        currency=currency,
        max_attempts=max_attempts,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
