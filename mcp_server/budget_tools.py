"""Deterministic budget calculation and optimization tools (no LLM arithmetic)."""

from __future__ import annotations

from typing import Any

# Daily per-person baseline estimates in INR by travel style
_DAILY_FOOD_PER_PERSON: dict[str, float] = {
    "Budget": 500.0,
    "Balanced": 800.0,
    "Comfort": 1100.0,
    "Luxury": 1800.0,
}

_DAILY_TRANSPORT_PER_GROUP: dict[str, float] = {
    "Budget": 450.0,
    "Balanced": 750.0,
    "Comfort": 1200.0,
    "Luxury": 2200.0,
}


def calculate_budget(
    user_budget: float,
    flight_cost: float,
    hotel_cost: float,
    activity_cost: float,
    days: int = 3,
    nights: int = 2,
    travellers: int = 1,
    travel_style: str = "Balanced",
    currency: str = "INR",
    optimization_attempts: int = 0,
) -> dict[str, Any]:
    """Deterministically calculate the total estimated trip cost and remaining budget.

    Args:
        user_budget: Total trip budget provided by the user.
        flight_cost: Total selected flight cost for all travellers.
        hotel_cost: Total selected hotel cost for the entire stay.
        activity_cost: Total estimated activity cost for all travellers.
        days: Total number of itinerary days.
        nights: Total number of hotel nights.
        travellers: Number of travellers.
        travel_style: 'Budget', 'Balanced', 'Comfort', or 'Luxury'.
        currency: Currency code (default 'INR').
        optimization_attempts: Number of budget optimization passes run so far.
    """
    if user_budget <= 0:
        raise ValueError("user_budget must be greater than zero.")
    safe_days = max(1, int(days))
    safe_nights = max(1, int(nights))
    safe_pax = max(1, int(travellers))

    flight_val = max(0.0, float(flight_cost))
    hotel_val = max(0.0, float(hotel_cost))
    activity_val = max(0.0, float(activity_cost))

    style_key = travel_style if travel_style in _DAILY_FOOD_PER_PERSON else "Balanced"
    food_est = round(_DAILY_FOOD_PER_PERSON[style_key] * safe_pax * safe_days, 2)
    transport_est = round(_DAILY_TRANSPORT_PER_GROUP[style_key] * safe_days, 2)

    total = round(flight_val + hotel_val + activity_val + food_est + transport_est, 2)
    remaining = round(float(user_budget) - total, 2)
    within_budget = remaining >= 0

    components = {
        "Flights": flight_val,
        "Hotel": hotel_val,
        "Activities": activity_val,
        "Food Estimate": food_est,
        "Local Transport": transport_est,
    }
    expensive_components = [
        name
        for name, amount in sorted(components.items(), key=lambda kv: kv[1], reverse=True)
        if total > 0 and (amount / total) >= 0.30
    ]

    recommendations: list[str] = []
    if not within_budget:
        shortfall = abs(remaining)
        recommendations.append(
            f"Estimated total exceeds your budget by {currency} {shortfall:,.0f}."
        )
        if hotel_val > 0 and "Hotel" in expensive_components:
            recommendations.append(
                "Switch to a lower-priced/Budget hotel option to save the most."
            )
        if flight_val > 0 and "Flights" in expensive_components:
            recommendations.append(
                "Choose a cheaper flight offer (e.g., off-peak or 1-stop flight)."
            )
        if activity_val > 0:
            recommendations.append(
                "Prioritize free sightseeing/beaches/parks over paid excursions."
            )
        if style_key != "Budget":
            recommendations.append(
                "Switch food & local transport style to 'Budget' estimates."
            )

    return {
        "user_budget": round(float(user_budget), 2),
        "currency": currency,
        "travellers": safe_pax,
        "days": safe_days,
        "nights": safe_nights,
        "flight_cost": round(flight_val, 2),
        "hotel_cost": round(hotel_val, 2),
        "activity_cost": round(activity_val, 2),
        "food_estimate": food_est,
        "local_transport_estimate": transport_est,
        "total_estimated_cost": total,
        "remaining_budget": remaining,
        "within_budget": within_budget,
        "expensive_components": expensive_components,
        "recommendations": recommendations,
        "optimization_attempts": optimization_attempts,
    }


def optimize_budget(
    user_budget: float,
    flights: list[dict[str, Any]],
    hotels: list[dict[str, Any]],
    activities: list[dict[str, Any]],
    days: int,
    nights: int,
    travellers: int,
    travel_style: str = "Balanced",
    currency: str = "INR",
    max_attempts: int = 2,
) -> dict[str, Any]:
    """Iteratively select cheaper flights, hotels, or optional paid activities to fit budget.

    Never silently drops essential trip requirements (flight/hotel remain selected).
    Caps optimization loops at `max_attempts` (default 2).
    """
    sorted_flights = sorted(flights, key=lambda f: float(f.get("total_price", 0.0)))
    sorted_hotels = sorted(hotels, key=lambda h: float(h.get("total_price", 0.0)))

    selected_flight = sorted_flights[0] if sorted_flights else None
    selected_hotel = sorted_hotels[0] if sorted_hotels else None
    selected_activities = list(activities)

    def _activity_total(acts: list[dict[str, Any]]) -> float:
        return round(
            sum(float(a.get("estimated_cost", 0.0)) for a in acts) * max(1, travellers),
            2,
        )

    current_style = travel_style
    notes: list[str] = []
    attempts = 0

    breakdown = calculate_budget(
        user_budget=user_budget,
        flight_cost=float(selected_flight.get("total_price", 0.0)) if selected_flight else 0.0,
        hotel_cost=float(selected_hotel.get("total_price", 0.0)) if selected_hotel else 0.0,
        activity_cost=_activity_total(selected_activities),
        days=days,
        nights=nights,
        travellers=travellers,
        travel_style=current_style,
        currency=currency,
        optimization_attempts=0,
    )

    while not breakdown["within_budget"] and attempts < max_attempts:
        attempts += 1
        changed = False

        if attempts == 1:
            # Attempt 1: pick lowest-cost flight/hotel (already sorted) and trim optional paid activities
            if len(selected_activities) > max(2, days):
                by_cost = sorted(
                    selected_activities,
                    key=lambda a: float(a.get("estimated_cost", 0.0)),
                    reverse=True,
                )
                trimmed = by_cost[0]
                if float(trimmed.get("estimated_cost", 0.0)) > 0:
                    selected_activities = [
                        a for a in selected_activities if a is not trimmed
                    ]
                    notes.append(
                        f"Optimization pass 1: Replaced paid activity '{trimmed.get('name')}' "
                        "to reduce estimated spend while keeping core sightseeing."
                    )
                    changed = True

            # Also step food/transport down toward Budget if still over
            if current_style != "Budget":
                current_style = "Budget"
                notes.append(
                    "Optimization pass 1: Adjusted food & local transport estimates to 'Budget' tier."
                )
                changed = True

        elif attempts == 2:
            # Attempt 2: keep free activities and at most the cheapest paid activity
            free_acts = [
                a for a in selected_activities if float(a.get("estimated_cost", 0.0)) == 0
            ]
            paid_acts = sorted(
                [a for a in selected_activities if float(a.get("estimated_cost", 0.0)) > 0],
                key=lambda a: float(a.get("estimated_cost", 0.0)),
            )
            candidate = free_acts + paid_acts[:1]
            if len(candidate) < len(selected_activities):
                selected_activities = candidate
                notes.append(
                    "Optimization pass 2: Kept free attractions plus the lowest-cost paid activity."
                )
                changed = True

        breakdown = calculate_budget(
            user_budget=user_budget,
            flight_cost=float(selected_flight.get("total_price", 0.0)) if selected_flight else 0.0,
            hotel_cost=float(selected_hotel.get("total_price", 0.0)) if selected_hotel else 0.0,
            activity_cost=_activity_total(selected_activities),
            days=days,
            nights=nights,
            travellers=travellers,
            travel_style=current_style,
            currency=currency,
            optimization_attempts=attempts,
        )
        if not changed:
            break

    if not breakdown["within_budget"]:
        notes.append(
            "Budget is still exceeded after maximum optimization attempts. "
            "Consider increasing the budget, reducing nights, or switching to train/bus travel."
        )

    breakdown["recommendations"] = notes + breakdown["recommendations"]
    return {
        "selected_flight": selected_flight,
        "selected_hotel": selected_hotel,
        "selected_activities": selected_activities,
        "effective_travel_style": current_style,
        "budget": breakdown,
        "optimization_notes": notes,
    }
