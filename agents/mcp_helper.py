"""Shared helper for creating ADK McpToolset instances and selecting Gemini or Groq model."""

from __future__ import annotations

import sys
from typing import Any

from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from utils.config import MCP_SERVER_SCRIPT, get_settings


def create_mcp_toolset(tool_filter: list[str], timeout: float = 25.0) -> McpToolset:
    """Create a scoped McpToolset connecting to the single shared MCP server over stdio."""
    return McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=[str(MCP_SERVER_SCRIPT)],
            ),
            timeout=timeout,
        ),
        tool_filter=tool_filter,
    )


def get_model_name() -> Any:
    """Return the active ADK model: Gemini string if configured, else Groq via LiteLlm."""
    settings = get_settings()
    if settings.has_gemini_key:
        return settings.gemini_model
    if settings.has_groq_key:
        from google.adk.models.lite_llm import LiteLlm

        model_id = settings.groq_model
        if not model_id.startswith("groq/"):
            model_id = f"groq/{model_id}"
        return LiteLlm(model=model_id)
    # Default placeholder model name when no key is set (used only to construct agent cards)
    return settings.gemini_model
