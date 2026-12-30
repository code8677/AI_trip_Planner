"""Hotel Agent built with Google ADK and connected to the shared MCP server."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from agents.mcp_helper import create_mcp_toolset, get_model_name

HOTEL_INSTRUCTION = """You are the Hotel Specialist Agent for TripMate AI.
Your job is to find and compare hotels using ONLY the MCP tools provided:
- search_hotels
- compare_hotels

Rules:
1. ALWAYS call search_hotels with city, check_in, check_out, guests, hotel_type, and max_hotel_budget.
2. Never invent hotel names, ratings, prices, or room availability.
3. If rating is null from the API, leave it null.
4. Preserve the exact `data_source` field ('AMADEUS_TEST' or 'DEMO').
5. Return ONLY valid JSON matching the HotelSearchResult structure (city, check_in, check_out, guests, nights, hotels, data_source, note, error) with up to 3 best options.
"""


def create_hotel_agent(include_mcp: bool = True) -> LlmAgent:
    """Construct the Hotel Specialist ADK LlmAgent."""
    tools = (
        [create_mcp_toolset(tool_filter=["search_hotels", "compare_hotels"])]
        if include_mcp
        else []
    )
    return LlmAgent(
        name="hotel_agent",
        model=get_model_name(),
        description=(
            "Searches and compares hotels for check-in/check-out dates and guest count "
            "using Amadeus API (with DEMO fallback) via the shared TripMate MCP server."
        ),
        instruction=HOTEL_INSTRUCTION,
        tools=tools,
    )


root_agent = create_hotel_agent(include_mcp=True)
