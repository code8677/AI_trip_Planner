"""Unit tests for deterministic budget calculations and optimization."""

from mcp_server.budget_tools import calculate_budget, optimize_budget


def test_calculate_budget_within_limit():
    res = calculate_budget(
        user_budget=30000,
        flight_cost=7000,
        hotel_cost=12000,
        activity_cost=2000,
        days=3,
        nights=2,
        travellers=1,
        travel_style="Balanced",
    )
    assert res["food_estimate"] == 2400.0
    assert res["local_transport_estimate"] == 2250.0
    assert res["total_estimated_cost"] == 25650.0
    assert res["remaining_budget"] == 4350.0
    assert res["within_budget"] is True


def test_calculate_budget_exceeded_flags_components():
    res = calculate_budget(
        user_budget=15000,
        flight_cost=10000,
        hotel_cost=12000,
        activity_cost=3000,
        days=3,
        nights=2,
        travellers=2,
        travel_style="Comfort",
    )
    assert res["within_budget"] is False
    assert res["remaining_budget"] < 0
    assert "Hotel" in res["expensive_components"]
    assert len(res["recommendations"]) > 0


def test_optimize_budget_caps_attempts_at_two():
    flights = [{"airline": "A", "total_price": 12000}]
    hotels = [{"name": "H", "total_price": 15000}]
    activities = [
        {"name": "Free Beach", "estimated_cost": 0},
        {"name": "Jet Ski", "estimated_cost": 2000},
        {"name": "Cruise", "estimated_cost": 3500},
        {"name": "Fort Walk", "estimated_cost": 100},
    ]
    res = optimize_budget(
        user_budget=10000,
        flights=flights,
        hotels=hotels,
        activities=activities,
        days=3,
        nights=2,
        travellers=2,
        travel_style="Luxury",
        max_attempts=2,
    )
    assert res["selected_flight"] is not None
    assert res["selected_hotel"] is not None
    assert res["budget"]["optimization_attempts"] <= 2
    assert res["budget"]["within_budget"] is False
    assert len(res["selected_activities"]) < len(activities)


def test_optimize_budget_handles_empty_results():
    res = optimize_budget(
        user_budget=25000,
        flights=[],
        hotels=[],
        activities=[],
        days=2,
        nights=1,
        travellers=1,
    )
    assert res["selected_flight"] is None
    assert res["selected_hotel"] is None
    assert res["budget"]["within_budget"] is True
