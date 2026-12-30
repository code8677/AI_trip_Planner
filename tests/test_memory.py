"""Unit tests for SQLite long-term memory and short-term state."""

from datetime import date, timedelta

from memory.long_term_memory import (
    delete_trip,
    get_user_preferences,
    list_trips,
    save_trip,
    save_user_preferences,
    summarize_preferences_for_agent,
)
from memory.short_term_memory import ShortTermTripState
from schemas.travel_models import (
    ActivitySearchResult,
    BudgetBreakdown,
    FlightSearchResult,
    HotelSearchResult,
    TravelRequest,
    TripPlanResult,
    UserPreferences,
)


def test_preferences_roundtrip(tmp_path):
    db = tmp_path / "test.db"
    prefs = UserPreferences(
        user_id="alice",
        name="Alice",
        preferred_hotel_type="Budget",
        preferred_travel_style="Budget",
        preferred_flight_time="Morning",
        typical_travellers=2,
        interests=["Adventure", "Food"],
        notes="Window seat preferred",
    )
    save_user_preferences(prefs, db_path=db)
    loaded = get_user_preferences("alice", db_path=db)
    assert loaded is not None
    assert loaded.name == "Alice"
    assert loaded.preferred_hotel_type == "Budget"
    assert loaded.preferred_flight_time == "Morning"
    assert "Adventure" in loaded.interests
    hints = summarize_preferences_for_agent(loaded)
    assert any("Morning" in h for h in hints)


def test_save_list_delete_trip(tmp_path):
    db = tmp_path / "trips.db"
    dep = (date.today() + timedelta(days=20)).isoformat()
    ret = (date.today() + timedelta(days=22)).isoformat()
    req = TravelRequest(
        user_id="bob",
        source_city="Delhi",
        destination_city="Jaipur",
        departure_date=dep,
        return_date=ret,
        travellers=2,
        budget=25000,
    )
    plan = TripPlanResult(
        status="APPROVED",
        request=req,
        flight_result=FlightSearchResult(
            source="Delhi", destination="Jaipur", departure_date=dep
        ),
        hotel_result=HotelSearchResult(
            city="Jaipur", check_in=dep, check_out=ret
        ),
        activity_result=ActivitySearchResult(city="Jaipur"),
        budget=BudgetBreakdown(
            user_budget=25000, total_estimated_cost=21000, remaining_budget=4000
        ),
    )
    trip_id = save_trip(plan, db_path=db)
    trips = list_trips(user_id="bob", db_path=db)
    assert len(trips) == 1
    assert trips[0]["trip_id"] == trip_id
    assert trips[0]["status"] == "APPROVED"
    assert delete_trip(trip_id, db_path=db) is True
    assert list_trips(user_id="bob", db_path=db) == []


def test_short_term_state():
    st_state = ShortTermTripState()
    st_state.update_from_request(
        {
            "source_city": "Delhi",
            "destination_city": "Goa",
            "departure_date": "2027-01-10",
            "return_date": "2027-01-13",
            "budget": 30000,
            "travellers": 2,
        }
    )
    st_state.record_event("user", "Plan Goa trip")
    snap = st_state.to_dict()
    assert snap["destination"] == "Goa"
    assert snap["itinerary_status"] == "PLANNING"
    assert len(snap["history"]) == 1
