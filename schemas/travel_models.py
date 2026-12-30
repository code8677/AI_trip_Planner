"""Pydantic data models shared across agents, MCP tools, A2A, memory, and UI."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DataSource = Literal[
    "AMADEUS_TEST",
    "OPENSTREETMAP",
    "DEMO",
    "NONE",
    "ERROR",
]


class TravelRequest(BaseModel):
    user_id: str = "default_user"
    source_city: str
    destination_city: str
    departure_date: str
    return_date: str
    travellers: int = Field(default=2, ge=1, le=12)
    budget: float = Field(gt=0)
    currency: str = "INR"
    hotel_type: str = "Mid-range"
    travel_style: str = "Balanced"
    interests: list[str] = Field(default_factory=lambda: ["Sightseeing", "Food"])
    flight_time_preference: str = "Any"


class FlightOffer(BaseModel):
    id: str = ""
    airline: str
    flight_number: str = ""
    source: str
    destination: str
    departure: str
    arrival: str
    duration: str = ""
    stops: int = 0
    price_per_person: float
    total_price: float
    currency: str = "INR"
    data_source: DataSource = "DEMO"


class FlightSearchResult(BaseModel):
    source: str
    destination: str
    departure_date: str
    return_date: str = ""
    travellers: int = 1
    offers: list[FlightOffer] = Field(default_factory=list)
    data_source: DataSource = "DEMO"
    note: str = ""
    error: str | None = None


class HotelOffer(BaseModel):
    id: str = ""
    name: str
    city: str
    hotel_type: str = "Mid-range"
    price_per_night: float
    nights: int = 1
    total_price: float
    currency: str = "INR"
    rating: float | None = None
    address: str = ""
    amenities: list[str] = Field(default_factory=list)
    data_source: DataSource = "DEMO"


class HotelSearchResult(BaseModel):
    city: str
    check_in: str
    check_out: str
    guests: int = 1
    nights: int = 1
    hotels: list[HotelOffer] = Field(default_factory=list)
    data_source: DataSource = "DEMO"
    note: str = ""
    error: str | None = None


class ActivityItem(BaseModel):
    name: str
    category: str
    description: str
    estimated_cost: float = 0.0
    cost_is_estimate: bool = True
    currency: str = "INR"
    suggested_day: int = 1
    duration_hours: float = 2.0
    data_source: DataSource = "DEMO"


class ActivitySearchResult(BaseModel):
    city: str
    interests: list[str] = Field(default_factory=list)
    activities: list[ActivityItem] = Field(default_factory=list)
    nearby_places: list[ActivityItem] = Field(default_factory=list)
    data_source: DataSource = "DEMO"
    note: str = ""
    error: str | None = None


class BudgetBreakdown(BaseModel):
    user_budget: float
    currency: str = "INR"
    travellers: int = 1
    days: int = 1
    nights: int = 1
    flight_cost: float = 0.0
    hotel_cost: float = 0.0
    activity_cost: float = 0.0
    food_estimate: float = 0.0
    local_transport_estimate: float = 0.0
    total_estimated_cost: float = 0.0
    remaining_budget: float = 0.0
    within_budget: bool = True
    expensive_components: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    optimization_attempts: int = 0


class DayPlan(BaseModel):
    day: int
    date: str
    title: str
    items: list[str] = Field(default_factory=list)
    estimated_daily_cost: float = 0.0


class UserPreferences(BaseModel):
    user_id: str = "default_user"
    name: str = "Traveller"
    preferred_hotel_type: str = "Mid-range"
    preferred_travel_style: str = "Balanced"
    preferred_flight_time: str = "Any"
    typical_travellers: int = 2
    interests: list[str] = Field(default_factory=lambda: ["Sightseeing", "Food"])
    notes: str = ""


class PlanningMetrics(BaseModel):
    total_duration_seconds: float = 0.0
    agent_durations_seconds: dict[str, float] = Field(default_factory=dict)
    api_failures: list[str] = Field(default_factory=list)
    optimization_attempts: int = 0
    budget_satisfied: bool = True
    data_sources: dict[str, str] = Field(default_factory=dict)
    orchestration_mode: str = "adk_a2a"


class TripPlanResult(BaseModel):
    trip_id: int | None = None
    status: Literal["DRAFT", "APPROVED", "MODIFIED"] = "DRAFT"
    request: TravelRequest
    applied_preferences: list[str] = Field(default_factory=list)
    flight_result: FlightSearchResult
    hotel_result: HotelSearchResult
    activity_result: ActivitySearchResult
    selected_flight: FlightOffer | None = None
    selected_hotel: HotelOffer | None = None
    budget: BudgetBreakdown
    itinerary: list[DayPlan] = Field(default_factory=list)
    itinerary_summary: str = ""
    warnings: list[str] = Field(default_factory=list)
    metrics: PlanningMetrics = Field(default_factory=PlanningMetrics)
