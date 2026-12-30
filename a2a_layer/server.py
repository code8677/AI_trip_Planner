"""A2A server launcher exposing Flight, Hotel, and Activity ADK agents via `to_a2a`.

Run all three remote A2A agents as independent isolated processes:
    python -m a2a_layer.server

Or run a single agent:
    python -m a2a_layer.server --agent flight
    python -m a2a_layer.server --agent hotel
    python -m a2a_layer.server --agent activity
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from urllib.parse import urlparse

import uvicorn
from google.adk.a2a.utils.agent_to_a2a import to_a2a

from agents.activity_agent.agent import create_activity_agent
from agents.flight_agent.agent import create_flight_agent
from agents.hotel_agent.agent import create_hotel_agent
from utils.config import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)


def _parse_host_port(url: str, default_port: int) -> tuple[str, int]:
    parsed = urlparse(url)
    return parsed.hostname or "127.0.0.1", parsed.port or default_port


def build_a2a_app(agent_name: str):
    """Build the Starlette ASGI app exposing the specified ADK agent over A2A."""
    settings = get_settings()
    if agent_name == "flight":
        host, port = _parse_host_port(settings.flight_agent_url, 8001)
        return to_a2a(create_flight_agent(), host=host, port=port), host, port
    if agent_name == "hotel":
        host, port = _parse_host_port(settings.hotel_agent_url, 8002)
        return to_a2a(create_hotel_agent(), host=host, port=port), host, port
    if agent_name == "activity":
        host, port = _parse_host_port(settings.activity_agent_url, 8003)
        return to_a2a(create_activity_agent(), host=host, port=port), host, port
    raise ValueError(f"Unknown agent '{agent_name}'. Expected flight, hotel, or activity.")


def _serve_all_processes() -> None:
    """Launch Flight, Hotel, and Activity A2A agents in separate OS processes."""
    procs: list[subprocess.Popen] = []
    try:
        for name in ("flight", "hotel", "activity"):
            proc = subprocess.Popen(
                [sys.executable, "-m", "a2a_layer.server", "--agent", name]
            )
            procs.append(proc)
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        logger.info("Shutting down A2A agent servers...")
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


def main() -> None:
    parser = argparse.ArgumentParser(description="TripMate AI A2A Agent Server")
    parser.add_argument(
        "--agent",
        choices=["all", "flight", "hotel", "activity"],
        default="all",
        help="Which specialist agent server to start.",
    )
    args = parser.parse_args()

    if args.agent == "all":
        _serve_all_processes()
    else:
        app, host, port = build_a2a_app(args.agent)
        logger.info("Starting %s A2A agent at http://%s:%d", args.agent, host, port)
        uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
