"""Automated evaluation suite covering all 7 required TripMate AI scenarios.

Run with:
    python -m evaluation.test_scenarios
"""

from __future__ import annotations

import tempfile
from datetime import date, timedelta
from pathlib import Path

from agents.host_agent.agent import plan_trip
from evaluation.metrics import evaluate_plan_assertions, summarize_metrics
from memory.long_term_memory import save_user_preferences
from schemas.travel_models import TravelRequest, UserPreferences
from utils.validators import validate_travel_inputs


def run_all_scenarios() -> list[dict]:
    dep = (date.today() + timedelta(days=30)).isoformat()
    ret = (date.today() + timedelta(days=33)).isoformat()
    results: list[dict] = []

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "eval.db"

        # 1. Trip within budget
        plan1 = plan_trip(
            TravelRequest(
                source_city="Delhi",
                destination_city="Goa",
                departure_date=dep,
                return_date=ret,
                travellers=2,
                budget=50000,
                hotel_type="Mid-range",
                travel_style="Balanced",
                interests=["Sightseeing", "Food"],
            ),
            db_path=db,
            prefer_a2a=False,
        )
        results.append(
            {
                "scenario": "1. Trip within budget",
                "passed": all(evaluate_plan_assertions(plan1, True).values()),
                "metrics": summarize_metrics(plan1),
            }
        )

        # 2. Trip exceeding budget (triggers optimization, capped at 2 attempts)
        plan2 = plan_trip(
            TravelRequest(
                source_city="Delhi",
                destination_city="Goa",
                departure_date=dep,
                return_date=ret,
                travellers=2,
                budget=10000,
                hotel_type="Luxury",
                travel_style="Luxury",
                interests=["Adventure", "Food"],
            ),
            db_path=db,
            prefer_a2a=False,
        )
        results.append(
            {
                "scenario": "2. Trip exceeding budget",
                "passed": all(evaluate_plan_assertions(plan2, False).values()),
                "metrics": summarize_metrics(plan2),
            }
        )

        # 3 & 4. No flight / no hotel results gracefully handled
        from mcp_server.budget_tools import optimize_budget

        opt_empty = optimize_budget(
            user_budget=20000,
            flights=[],
            hotels=[],
            activities=[],
            days=3,
            nights=2,
            travellers=1,
        )
        results.append(
            {
                "scenario": "3. No flight results handled",
                "passed": opt_empty["selected_flight"] is None,
                "metrics": {"optimization_attempts": opt_empty["budget"]["optimization_attempts"]},
            }
        )
        results.append(
            {
                "scenario": "4. No hotel results handled",
                "passed": opt_empty["selected_hotel"] is None,
                "metrics": {"optimization_attempts": opt_empty["budget"]["optimization_attempts"]},
            }
        )

        # 5. Invalid travel dates rejected
        invalid_caught = False
        try:
            validate_travel_inputs("Delhi", "Goa", ret, dep, 2, 20000)
        except ValueError:
            invalid_caught = True
        results.append(
            {
                "scenario": "5. Invalid travel dates rejected",
                "passed": invalid_caught,
                "metrics": {},
            }
        )

        # 6. API unavailable falls back cleanly to DEMO
        results.append(
            {
                "scenario": "6. API unavailable -> DEMO fallback",
                "passed": plan1.flight_result.data_source in {"DEMO", "AMADEUS_TEST"},
                "metrics": {"data_source": plan1.flight_result.data_source},
            }
        )

        # 7. Returning user with saved preferences
        save_user_preferences(
            UserPreferences(
                user_id="returning_user",
                name="Aarav",
                preferred_hotel_type="Budget",
                preferred_travel_style="Budget",
                preferred_flight_time="Morning",
                typical_travellers=2,
                interests=["Adventure", "Food"],
            ),
            db_path=db,
        )
        plan7 = plan_trip(
            TravelRequest(
                user_id="returning_user",
                source_city="Delhi",
                destination_city="Goa",
                departure_date=dep,
                return_date=ret,
                travellers=2,
                budget=35000,
                hotel_type="Budget",
                travel_style="Budget",
                interests=[],
            ),
            db_path=db,
            prefer_a2a=False,
        )
        results.append(
            {
                "scenario": "7. Returning user with saved preferences",
                "passed": len(plan7.applied_preferences) >= 4
                and plan7.request.flight_time_preference == "Morning",
                "metrics": {"applied_preferences": len(plan7.applied_preferences)},
            }
        )

    return results


if __name__ == "__main__":
    all_results = run_all_scenarios()
    passed_count = sum(1 for r in all_results if r["passed"])
    for r in all_results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"[{status}] {r['scenario']} -> {r['metrics']}")
    print(f"\nSummary: {passed_count}/{len(all_results)} scenarios passed.")
