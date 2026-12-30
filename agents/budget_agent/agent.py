"""Budget Agent (in-process ADK sub-agent) using deterministic Python MCP tools."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from agents.mcp_helper import create_mcp_toolset, get_model_name

BUDGET_INSTRUCTION = """You are the Budget Optimization Agent for TripMate AI.
NEVER perform financial arithmetic yourself. ALWAYS delegate calculations to the MCP tools:
- calculate_budget
- optimize_budget

Rules:
1. Call calculate_budget or optimize_budget with the exact numbers returned by Flight, Hotel, and Activity agents.
2. Limit optimization loops to a maximum of 2 attempts.
3. Never silently drop essential requirements (flights or hotel).
4. Highlight expensive components and explain concrete cheaper alternatives clearly.
5. Return structured JSON matching the budget breakdown and optimization recommendations.
"""


def create_budget_agent(include_mcp: bool = True) -> LlmAgent:
    """Construct the in-process Budget Specialist ADK LlmAgent."""
    tools = (
        [create_mcp_toolset(tool_filter=["calculate_budget", "optimize_budget"])]
        if include_mcp
        else []
    )
    return LlmAgent(
        name="budget_agent",
        model=get_model_name(),
        description=(
            "Calculates trip budgets deterministically and suggests cheaper alternatives "
            "when total estimated cost exceeds the user's budget."
        ),
        instruction=BUDGET_INSTRUCTION,
        tools=tools,
    )


root_agent = create_budget_agent(include_mcp=True)
