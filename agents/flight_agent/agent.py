"""Flight Agent built with Google ADK and connected to the shared MCP server."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from agents.mcp_helper import create_mcp_toolset, get_model_name

FLIGHT_INSTRUCTION = """You are the Flight Specialist Agent for TripMate AI.
Your job is to search and compare flight offers using ONLY the MCP tools provided:
- search_flights
- compare_flights

Rules:
1. ALWAYS call search_flights first with the exact source_city, destination_city, departure_date, return_date, travellers, and time_preference.
2. Never invent or fabricate airlines, times, prices, or availability.
3. Preserve the exact `data_source` field ('AMADEUS_TEST' or 'DEMO') returned by the tool.
4. Return ONLY valid JSON matching the FlightSearchResult structure (source, destination, departure_date, return_date, travellers, offers, data_source, note, error) with up to 3 best offers.
"""


def create_flight_agent(include_mcp: bool = True) -> LlmAgent:
    """Construct the Flight Specialist ADK LlmAgent."""
    tools = (
        [create_mcp_toolset(tool_filter=["search_flights", "compare_flights"])]
        if include_mcp
        else []
    )
    return LlmAgent(
        name="flight_agent",
        model=get_model_name(),
        description=(
            "Searches and compares flight offers between cities using Amadeus API "
            "(with clearly labeled DEMO fallback) via the shared TripMate MCP server."
        ),
        instruction=FLIGHT_INSTRUCTION,
        tools=tools,
    )


root_agent = create_flight_agent(include_mcp=True)
