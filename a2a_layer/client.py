"""A2A client helpers for discovering Agent Cards and invoking remote ADK agents."""

from __future__ import annotations

import json
import re
import time
import uuid
from typing import Any

import httpx
from google.adk.agents.remote_a2a_agent import (
    AGENT_CARD_WELL_KNOWN_PATH,
    RemoteA2aAgent,
)
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from utils.config import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)


def check_agent_card(base_url: str, timeout: float = 2.0) -> dict[str, Any] | None:
    """Fetch an A2A Agent Card from /.well-known/agent-card.json if online."""
    card_url = f"{base_url.rstrip('/')}{AGENT_CARD_WELL_KNOWN_PATH}"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(card_url)
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        return None
    return None


def get_remote_agent_statuses() -> dict[str, dict[str, Any]]:
    """Probe Flight, Hotel, and Activity A2A Agent Cards and report status."""
    settings = get_settings()
    endpoints = {
        "flight_agent": settings.flight_agent_url,
        "hotel_agent": settings.hotel_agent_url,
        "activity_agent": settings.activity_agent_url,
    }
    statuses: dict[str, dict[str, Any]] = {}
    for name, url in endpoints.items():
        card = check_agent_card(url, timeout=1.5)
        statuses[name] = {
            "url": url,
            "online": card is not None,
            "card_url": f"{url}{AGENT_CARD_WELL_KNOWN_PATH}",
            "name": card.get("name", name) if card else name,
        }
    return statuses


def create_remote_a2a_agent(name: str, base_url: str, description: str) -> RemoteA2aAgent:
    """Create a Google ADK RemoteA2aAgent pointing to a remote Agent Card URL."""
    settings = get_settings()
    return RemoteA2aAgent(
        name=name,
        description=description,
        agent_card=f"{base_url.rstrip('/')}{AGENT_CARD_WELL_KNOWN_PATH}",
        timeout=float(settings.a2a_timeout_seconds),
    )


def _extract_json_block(text: str) -> dict[str, Any]:
    """Extract the first valid JSON object from an LLM response text."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    decoder = json.JSONDecoder()
    # Try direct decode first, then scan forward for the first '{' that decodes to a dict
    for start_idx in (
        [0] + [m.start() for m in re.finditer(r"\{", text)]
    ):
        candidate = cleaned if start_idx == 0 else text[start_idx:]
        candidate = candidate.lstrip()
        if not candidate.startswith("{"):
            continue
        try:
            parsed, _ = decoder.raw_decode(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    raise ValueError("Remote A2A agent did not return a valid JSON object.")


async def invoke_remote_agent_json(
    name: str,
    base_url: str,
    prompt: str,
    description: str = "",
) -> tuple[dict[str, Any], float]:
    """Invoke a remote A2A ADK agent via RemoteA2aAgent + Runner and parse JSON output."""
    start = time.perf_counter()
    remote = create_remote_a2a_agent(name=name, base_url=base_url, description=description)
    session_service = InMemorySessionService()
    app_name = "tripmate_a2a_client"
    user_id = "orchestrator"
    session_id = f"{name}-{uuid.uuid4().hex[:8]}"

    await session_service.create_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session_id,
    )
    runner = Runner(
        agent=remote,
        app_name=app_name,
        session_service=session_service,
    )
    content = types.Content(
        role="user",
        parts=[types.Part(text=prompt)],
    )

    chunks: list[str] = []
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=content,
    ):
        if event.content and event.content.parts:
            for part in event.content.parts:
                if getattr(part, "text", None):
                    chunks.append(part.text)

    elapsed = round(time.perf_counter() - start, 3)
    raw_text = "\n".join(chunks).strip()
    if not raw_text:
        raise RuntimeError(f"Remote agent '{name}' returned an empty response.")
    return _extract_json_block(raw_text), elapsed
