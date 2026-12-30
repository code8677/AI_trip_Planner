"""Short-term conversational and active trip state memory."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ShortTermTripState:
    """Holds the active trip planning session state in memory."""

    session_id: str = "default_session"
    destination: str = ""
    source: str = ""
    departure_date: str = ""
    return_date: str = ""
    budget: float = 0.0
    travellers: int = 1
    selected_flight: dict[str, Any] | None = None
    selected_hotel: dict[str, Any] | None = None
    selected_activities: list[dict[str, Any]] = field(default_factory=list)
    itinerary_status: str = "IDLE"
    history: list[dict[str, str]] = field(default_factory=list)

    def update_from_request(self, request_data: dict[str, Any]) -> None:
        self.source = str(request_data.get("source_city", ""))
        self.destination = str(request_data.get("destination_city", ""))
        self.departure_date = str(request_data.get("departure_date", ""))
        self.return_date = str(request_data.get("return_date", ""))
        self.budget = float(request_data.get("budget", 0.0))
        self.travellers = int(request_data.get("travellers", 1))
        self.itinerary_status = "PLANNING"

    def record_event(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})
        if len(self.history) > 30:
            self.history = self.history[-30:]

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "source": self.source,
            "destination": self.destination,
            "departure_date": self.departure_date,
            "return_date": self.return_date,
            "budget": self.budget,
            "travellers": self.travellers,
            "selected_flight": self.selected_flight,
            "selected_hotel": self.selected_hotel,
            "selected_activities": self.selected_activities,
            "itinerary_status": self.itinerary_status,
            "history": list(self.history),
        }
