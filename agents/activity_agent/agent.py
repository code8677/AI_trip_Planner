"""Activity Agent built with Google ADK and connected to the shared MCP server."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from agents.mcp_helper import create_mcp_toolset, get_model_name

ACTIVITY_INSTRUCTION = """You are the Activity & Sightseeing Specialist Agent for TripMate AI.
Your job is to recommend tourist attractions and nearby places using ONLY the MCP tools provided:
- search_attractions
- search_nearby_places

Rules:
1. ALWAYS call search_attractions with the destination city, user interests, and number of days.
2. Keep schedules balanced — avoid overcrowding any single day (2-3 activities per day max).
3. Clearly note that OpenStreetMap does not provide ticket prices; all costs are estimates (`cost_is_estimate: true`).
4. Preserve the exact `data_source` field ('OPENSTREETMAP' or 'DEMO').
5. Return ONLY valid JSON matching the ActivitySearchResult structure (city, interests, activities, nearby_places, data_source, note, error).
"""


def create_activity_agent(include_mcp: bool = True) -> LlmAgent:
    """Construct the Activity Specialist ADK LlmAgent."""
    tools = (
        [create_mcp_toolset(tool_filter=["search_attractions", "search_nearby_places"])]
        if include_mcp
        else []
    )
    return LlmAgent(
        name="activity_agent",
        model=get_model_name(),
        description=(
            "Finds tourist attractions, restaurants, and day-wise activities based on user "
            "interests using OpenStreetMap (with DEMO fallback) via the TripMate MCP server."
        ),
        instruction=ACTIVITY_INSTRUCTION,
        tools=tools,
    )


root_agent = create_activity_agent(include_mcp=True)
